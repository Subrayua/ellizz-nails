'use strict';

/**
 * Ellizz.Nails — WhatsApp Bot
 * Використовує ту саму SQLite БД що і Telegram бот та Flask сайт.
 */

require('dotenv').config({
  path: require('path').join(__dirname, '.env')
});
const { Client, LocalAuth } = require('whatsapp-web.js');
const qrcode   = require('qrcode-terminal');
const db       = require('./database');
const { log }  = require('./logger');

// ─── CONFIG ─────────────────────────────────────────────────────────────────
const ADMIN_NUMBER = process.env.ADMIN_NUMBER; // формат: 380XXXXXXXXX@c.us
const TELEGRAM_BOT_TOKEN = process.env.TELEGRAM_BOT_TOKEN;
const CHROME_PATH = process.env.CHROME_PATH || '/usr/bin/chromium';
const BOT_NAME     = 'Ellizz.Nails 🌸';

// Послуги (для меню)
const SERVICES = {
  '1': {
    name: 'Манікюр',
    comment: '[Манікюр]'
  },
  '2': {
    name: 'Нарощування нігтів',
    comment: '[Нарощування нігтів]'
  }
};
// Часові слоти (має збігатись з Flask та Telegram ботом)
const WEEKDAY_SLOTS = [
  '16:00-18:00',
  '18:00-20:00'
];

const WEEKEND_SLOTS = [
  '14:00-16:00',
  '16:00-18:00',
  '18:00-20:00'
];

function getSlotsForDate(dateStr) {
  const d = new Date(dateStr);

  if (d.getDay() === 0 || d.getDay() === 6) {
    return WEEKEND_SLOTS;
  }

  return WEEKDAY_SLOTS;
}
// ─── STATE (діалог по номеру) ────────────────────────────────────────────────
// { phoneId: { step, data: {}, ts } }
const sessions = new Map();

function getSession(id) {
  if (!sessions.has(id)) sessions.set(id, { step: 'idle', data: {}, ts: Date.now() });
  return sessions.get(id);
}
function clearSession(id) { sessions.delete(id); }

// Очищення старих сесій (> 30 хв без активності)
setInterval(() => {
  const threshold = Date.now() - 30 * 60 * 1000;
  for (const [id, s] of sessions) {
    if (s.ts < threshold) sessions.delete(id);
  }
}, 5 * 60 * 1000);

// ─── HELPERS ─────────────────────────────────────────────────────────────────
function today() {
  return new Date().toISOString().slice(0, 10); // YYYY-MM-DD
}
function tomorrow() {
  const d = new Date(); d.setDate(d.getDate() + 1);
  return d.toISOString().slice(0, 10);
}
function nowIso() {
  return new Date().toISOString();
}
function fmtDateUk(ds) {
  const months = ['січня','лютого','березня','квітня','травня','червня',
                  'липня','серпня','вересня','жовтня','листопада','грудня'];
  const [y, m, d] = ds.split('-').map(Number);
  return `${d} ${months[m-1]} ${y}`;
}
function isAdmin(msg) {
  return ADMIN_NUMBER && msg.from === ADMIN_NUMBER;
}
function phoneFromId(id) {
  // "380XXXXXXXXX@c.us" → "+380XXXXXXXXX"
  return '+' + id.replace('@c.us', '');
}

function whatsappId(value) {
  if (!value) return null;
  return value.includes('@c.us') ? value : value.replace(/\D/g, '') + '@c.us';
}

async function notifyMasterTelegram(text, bookingId = null) {
  if (!TELEGRAM_BOT_TOKEN) return;
  const chatId = await db.getSetting('admin_chat_id');
  if (!chatId) return;
  try {
    await fetch(`https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/sendMessage`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        chat_id: chatId,
        text,
        parse_mode: 'HTML',
        reply_markup: bookingId ? {
          inline_keyboard: [[
            { text: '✅ Підтвердити', callback_data: `admin:confirm:${bookingId}` },
            { text: '❌ Скасувати', callback_data: `admin:cancel:${bookingId}` },
          ]],
        } : undefined,
      }),
    });
  } catch (e) {
    log('WARN', `Telegram notification failed: ${e.message}`);
  }
}

// Наступні 14 доступних дат (не неділя, не заблокована)
async function getAvailableDates() {
  const blocked = await db.getBlockedDates();
  const blockedSet = new Set(blocked.map(r => r.date));
  const dates = [];
  const d = new Date();
  while (dates.length < 7) {
    const ds = d.toISOString().slice(0, 10);
    if (d.getDay() !== 0 && !blockedSet.has(ds)) dates.push(ds);
    d.setDate(d.getDate() + 1);
  }
  return dates;
}

// Вільні слоти на дату
async function getFreeSlots(dateStr) {

  const takenRows = await db.getTakenSlots(dateStr);

  const taken = new Set(
    takenRows.map(r => r.time_slot)
  );

  const slots = getSlotsForDate(dateStr);

  return slots.filter(slot => !taken.has(slot));
}

// ─── MESSAGES ────────────────────────────────────────────────────────────────
const MSG = {
 welcome: `Вітаю в *${BOT_NAME}* 💅

Манікюр у Parla 🇪🇸

*1* — Записатись
*2* — Ціна
*3* — Поставити запитання

*0* — Почати спочатку`,

  services: `*Послуга*

💅 Манікюр — 15€

Для запису натисніть *1*`,

  askMaster: `Звичайно! Напишіть ваше питання і я відповім найближчим часом. 💜`,

chooseService: `Оберіть послугу:

*1* — Манікюр (від 25€)
*2* — Нарощування нігтів (від 40€)`,

  canceled: `Запис скасовано. Напишіть *Привіт* коли будете готові. 😊`,

  noSlots: `На жаль, на цей день вже немає вільних місць. Оберіть інший день.`,
};

// ─── CLIENT (optimizado: menos RAM/CPU) ──────────────────────────────────────
const client = new Client({
  authStrategy: new LocalAuth({ dataPath: './sessions' }),
  puppeteer: {
    headless: 'new',
    executablePath: CHROME_PATH,
    args: [
      '--no-sandbox',
      '--disable-setuid-sandbox',
      '--disable-gpu',
      '--disable-dev-shm-usage',
      '--disable-extensions',
      '--disable-background-networking',
      '--disable-sync',
      '--disable-translate',
      '--disable-default-apps',
      '--mute-audio',
      '--no-first-run',
      '--disable-background-timer-throttling',
      '--disable-renderer-backgrounding',
      '--disable-field-trial-config',
      '--disable-breakpad',
      '--disable-component-extensions-with-background-pages',
      '--disable-features=TranslateUI,BlinkLayoutNG,CalculateNativeWinOcclusion,InterestFeedContentSuggestions',
      '--disable-ipc-flooding-protection',
      '--disable-partial-raster',
      '--disable-print-preview',
      '--disable-speech-api',
      '--disable-features=ChromeWhatsNewUI',
      '--hide-scrollbars',
      '--ignore-certificate-errors-spki-list',
      '--no-default-browser-check',
      '--no-pings',
      '--password-store=basic',
      '--use-mock-keychain',
      '--enable-features=NetworkService,NetworkServiceInProcess',
    ],
  },
});

client.on('qr', qr => {
  log('INFO', 'QR-код отримано. Скануйте через WhatsApp.');
  qrcode.generate(qr, { small: true });
});

client.on('authenticated', () => log('INFO', 'WhatsApp авторизовано ✅'));
client.on('auth_failure', msg => log('ERROR', `Авторизація провалена: ${msg}`));
client.on('disconnected', reason => log('WARN', `Клієнт відключений: ${reason}`));

client.on('ready', () => {
  log('INFO', `${BOT_NAME} запущено і готовий до роботи 🚀`);
  if (ADMIN_NUMBER) {
    client.sendMessage(ADMIN_NUMBER, `✅ *${BOT_NAME}* запущено!\n\nКоманди: /agenda /mañana /bloquear YYYY-MM-DD /desbloquear YYYY-MM-DD`);
  }
});

// ─── MAIN MESSAGE HANDLER ─────────────────────────────────────────────────────
client.on('message', async msg => {
  if (msg.isGroupMsg) return; // тільки особисті

  const id   = msg.from;
  const text = msg.body.trim();
  const low  = text.toLowerCase();

  // ── ADMIN COMMANDS ────────────────────────────────────────────────────────
  if (isAdmin(msg)) {
    if (text.startsWith('/agenda')) {
      return handleAgenda(msg, today());
    }
    if (text.startsWith('/mañana') || text.startsWith('/manana')) {
      return handleAgenda(msg, tomorrow());
    }
    if (text.startsWith('/bloquear ')) {
      const date = text.split(' ')[1]?.trim();
      return handleBlock(msg, date, true);
    }
    if (text.startsWith('/desbloquear ')) {
      const date = text.split(' ')[1]?.trim();
      return handleBlock(msg, date, false);
    }
    if (text.startsWith('/')) {
      return msg.reply(`❓ Невідома команда.\n\n*Доступні команди:*\n/agenda\n/mañana\n/bloquear YYYY-MM-DD\n/desbloquear YYYY-MM-DD`);
    }
  }

  // ── GLOBAL SHORTCUTS ─────────────────────────────────────────────────────
  if (['0', 'скасувати', 'стоп', 'cancel', 'start', '/start'].includes(low)) {
    clearSession(id);
    return msg.reply(MSG.welcome);
  }

  if (['привіт', 'hi', 'hello', 'вітаю', 'добрий день', 'хелло', 'hey', '👋'].includes(low) || low.startsWith('привіт')) {
    clearSession(id);
    return msg.reply(MSG.welcome);
  }

  const sess = getSession(id);
  sess.ts = Date.now();

  // ── STATE MACHINE ─────────────────────────────────────────────────────────
  switch (sess.step) {

    // ── Головне меню ──────────────────────────────────────────────────────
    case 'idle': {
      if (text === '1') {
        sess.step = 'choose_service';
        return msg.reply(MSG.chooseService);
      }
      if (text === '2') {
        return msg.reply(MSG.services);
      }
      if (text === '3') {
        sess.step = 'ask_master';
        return msg.reply(MSG.askMaster);
      }
      return msg.reply(MSG.welcome);
    }

    // ── Питання майстру ───────────────────────────────────────────────────
    case 'ask_master': {
      if (ADMIN_NUMBER) {
        await client.sendMessage(ADMIN_NUMBER,
          `💬 *Запитання від клієнта:*\n${phoneFromId(id)}\n\n${text}`
        );
      }
      clearSession(id);
      return msg.reply(`Дякую! Я передала ваше питання майстру. Відповідь надійде найближчим часом. 💜\n\nНапишіть *Привіт* щоб повернутись до меню.`);
    }

    // ── Вибір послуги ─────────────────────────────────────────────────────
    case 'choose_service': {
      const svc = SERVICES[text];
      if (!svc) {
        return msg.reply(`Будь ласка, оберіть цифру від 1 до ${Object.keys(SERVICES).length}:\n\n${MSG.chooseService}`);
      }
      sess.data.service = svc.name;
      sess.data.serviceComment = svc.comment;

      const dates = await getAvailableDates();
      sess.data.availableDates = dates;
      sess.step = 'choose_date';

      const list = dates.map((d, i) => `*${i+1}* — ${fmtDateUk(d)}`).join('\n');
      return msg.reply(`✅ Послуга: *${svc.name}*\n\nОберіть зручну дату:\n\n${list}\n\nВведіть номер дати (або *0* щоб скасувати).`);
    }

    // ── Вибір дати ────────────────────────────────────────────────────────
    case 'choose_date': {
      const idx = parseInt(text) - 1;
      const dates = sess.data.availableDates || [];
      if (isNaN(idx) || idx < 0 || idx >= dates.length) {
        return msg.reply(`Введіть число від 1 до ${dates.length}.`);
      }
      sess.data.date = dates[idx];

      const freeSlots = await getFreeSlots(sess.data.date);
      if (!freeSlots.length) {
        return msg.reply(MSG.noSlots + `\n\nОберіть іншу дату (1–${dates.length})`);
      }
      sess.data.freeSlots = freeSlots;
      sess.step = 'choose_time';

      const list = freeSlots.map((t, i) => `*${i+1}* — ${t}`).join('\n');
      return msg.reply(`📅 Дата: *${fmtDateUk(sess.data.date)}*\n\nВільний час:\n\n${list}\n\nВведіть номер часу.`);
    }

    // ── Вибір часу ────────────────────────────────────────────────────────
    case 'choose_time': {
      const idx = parseInt(text) - 1;
      const slots = sess.data.freeSlots || [];
      if (isNaN(idx) || idx < 0 || idx >= slots.length) {
        return msg.reply(`Введіть число від 1 до ${slots.length}.`);
      }
      sess.data.timeSlot = slots[idx];
      sess.step = 'enter_name';
      return msg.reply(`⏰ Час: *${sess.data.timeSlot}*\n\nВведіть ваше *ім'я*:`);
    }

    // ── Ім'я ──────────────────────────────────────────────────────────────
    case 'enter_name': {
      if (text.length < 2) return msg.reply(`Будь ласка, введіть коректне ім'я.`);
      sess.data.name = text;
      sess.step = 'enter_phone';
      return msg.reply(`Введіть ваш *номер телефону* для підтвердження:\n(наприклад: +380991234567)`);
    }

    // ── Телефон ───────────────────────────────────────────────────────────
    case 'enter_phone': {
      const phone = text.replace(/\s/g, '');
      if (!/^\+?\d{9,15}$/.test(phone)) {
        return msg.reply(`Введіть коректний номер телефону (наприклад +380991234567).`);
      }
      sess.data.phone = phone;
      sess.step = 'confirm';

      return msg.reply(
        `📋 *Підтвердіть запис:*\n\n` +
        `👤 Ім'я: ${sess.data.name}\n` +
        `📞 Телефон: ${sess.data.phone}\n` +
        `💅 Послуга: ${sess.data.service}\n` +
        `📅 Дата: ${fmtDateUk(sess.data.date)}\n` +
        `⏰ Час: ${sess.data.timeSlot}\n\n` +
        `Надіслати *ТАК* для підтвердження або *0* для скасування.`
      );
    }

    // ── Підтвердження ─────────────────────────────────────────────────────
    case 'confirm': {
      if (!['так', 'yes', 'да', '✅', 'підтверджую'].includes(low)) {
        return msg.reply(`Напишіть *ТАК* для підтвердження або *0* для скасування.`);
      }

      // Подвійна перевірка слота
      const stillFree = await getFreeSlots(sess.data.date);
      if (!stillFree.includes(sess.data.timeSlot)) {
        clearSession(id);
        return msg.reply(`😔 На жаль, цей час вже зайнятий. Напишіть *Привіт* щоб обрати інший.`);
      }

      const now = nowIso();
      const bookingId = await db.createBooking({
        user_id:   0,
        username:  'whatsapp',
        name:      sess.data.name,
        phone:     sess.data.phone,
        date:      sess.data.date,
        time_slot: sess.data.timeSlot,
        comment:   sess.data.serviceComment || null,
        created_at: now,
        updated_at: now,
        language:  'uk',
        source:     'whatsapp',
        source_user_id: id,
        service:    sess.data.service,
        status:    'PENDING',
      });

      log('BOOKING', `Новий запис #${bookingId} | ${sess.data.name} | ${sess.data.date} ${sess.data.timeSlot} | ${sess.data.service}`);

      // Повідомлення адміну
      if (ADMIN_NUMBER) {
        await client.sendMessage(ADMIN_NUMBER,
          `🌸 *Новий запис з WhatsApp!*\n\n` +
          `👤 Ім'я: ${sess.data.name}\n` +
          `📞 Телефон: ${sess.data.phone}\n` +
          `💅 Послуга: ${sess.data.service}\n` +
          `📅 Дата: ${fmtDateUk(sess.data.date)}\n` +
          `⏰ Час: ${sess.data.timeSlot}\n\n` +
          `ID бронювання: #${bookingId}`
        );
      }

      await notifyMasterTelegram(
        `💬 <b>НОВА ЗАЯВКА З WHATSAPP</b>\n` +
        `━━━━━━━━━━━━━━\n` +
        `👤 Ім’я: ${sess.data.name}\n` +
        `📞 Телефон: ${sess.data.phone}\n` +
        `💅 Послуга: ${sess.data.service}\n` +
        `📅 Дата: ${fmtDateUk(sess.data.date)}\n` +
        `🕓 Час: ${sess.data.timeSlot}\n` +
        `ID: ${bookingId}\n\n` +
        `Підтвердьте запис кнопкою нижче або відкрийте /liza.`,
        bookingId
      );

      clearSession(id);
      return msg.reply(
        `✅ *Запис прийнято!*\n\n` +
        `${sess.data.service}\n` +
        `${fmtDateUk(sess.data.date)} о ${sess.data.timeSlot}\n\n` +
        `Я підтверджу ваш запис найближчим часом. До зустрічі! 💜\n\n` +
        `_Нагадування надійде за 24 години до запису._`
      );
    }

    default: {
      clearSession(id);
      return msg.reply(MSG.welcome);
    }
  }
});

// ─── ADMIN HANDLERS ───────────────────────────────────────────────────────────
async function handleAgenda(msg, dateStr) {
  const bookings = await db.getBookingsForDate(dateStr);
  if (!bookings.length) {
    return msg.reply(`📅 *${fmtDateUk(dateStr)}*\n\nЗаписів немає.`);
  }
  const lines = bookings.map(b =>
    `⏰ *${b.time_slot}* — ${b.name} | ${b.phone || '—'}\n   ${b.comment || b.status}`
  ).join('\n\n');
  return msg.reply(`📅 *Записи на ${fmtDateUk(dateStr)}:*\n\n${lines}`);
}

async function handleBlock(msg, dateStr, block) {
  if (!dateStr || !/^\d{4}-\d{2}-\d{2}$/.test(dateStr)) {
    return msg.reply(`❌ Невірний формат дати. Використовуйте: YYYY-MM-DD`);
  }
  if (block) {
    await db.blockDay(dateStr, 'Заблоковано через WhatsApp');
    log('ADMIN', `Заблоковано день: ${dateStr}`);
    return msg.reply(`🔒 День *${fmtDateUk(dateStr)}* заблоковано.`);
  } else {
    await db.unblockDay(dateStr);
    log('ADMIN', `Розблоковано день: ${dateStr}`);
    return msg.reply(`🔓 День *${fmtDateUk(dateStr)}* розблоковано.`);
  }
}

// Delivery queue for confirmations created in Telegram after website/WhatsApp bookings.
// Revisa cada 30s en lugar de 15s para reducir CPU.
setInterval(async () => {
  try {
    const notifications = await db.getPendingOutboundNotifications();
    for (const item of notifications) {
      const recipient = whatsappId(item.recipient);
      if (!recipient) {
        await db.markOutboundNotification(item.id, 'Missing WhatsApp recipient');
        continue;
      }
      try {
        const message = item.message.replace(/<[^>]+>/g, '');
        await client.sendMessage(recipient, message);
        await db.markOutboundNotification(item.id);
        log('INFO', `Outbound notification #${item.id} sent to ${recipient}`);
      } catch (e) {
        log('WARN', `Outbound notification #${item.id} failed: ${e.message}`);
      }
    }
  } catch (e) {
    log('WARN', `Outbound queue failed: ${e.message}`);
  }
}, 15 * 1000);

// ─── START ────────────────────────────────────────────────────────────────────
log('INFO', `Запуск ${BOT_NAME}…`);

client.initialize()
  .then(() => {
    log('INFO', 'Client initialized');
  })
  .catch(err => {
    log('ERROR', `Client init failed: ${err.message}`);
  });
