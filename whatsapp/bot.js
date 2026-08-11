'use strict';

require('dotenv').config({ path: require('path').join(__dirname, '.env') });
const { Client, LocalAuth, MessageMedia } = require('whatsapp-web.js');
const qrcode = require('qrcode-terminal');
const QRCode = require('qrcode');

const fs = require('fs');
const path = require('path');
const db = require('./database');
const { log } = require('./logger');

// ─── CONFIG ─────────────────────────────────────────────────────────────────
const ADMIN_NUMBER  = process.env.ADMIN_NUMBER;
const TELEGRAM_BOT_TOKEN = process.env.TELEGRAM_BOT_TOKEN;
const CHROME_PATH   = process.env.CHROME_PATH || '/usr/bin/chromium';
const BOT_NAME      = 'Ellizz Nails 🌸';
const PHOTO_DIR     = path.join(__dirname, '..', 'web', 'static', 'images');
const INSTAGRAM_URL = process.env.INSTAGRAM_URL || 'https://instagram.com/nails.ellizzbeauty';

const SERVICES = [
  { id: '1', name: 'Манікюр (моделі)', emoji: '🔥', price: 'від 15€ 🔥' },
  { id: '2', name: 'Нарощування нігтів', emoji: '✨', price: 'за домовленністю' },
];

const WEEKDAY_SLOTS = ['16:00-18:00', '18:00-20:00'];
const WEEKEND_SLOTS = ['14:00-16:00', '16:00-18:00', '18:00-20:00'];

function getSlotsForDate(dateStr) {
  const d = new Date(dateStr);
  return (d.getDay() === 0 || d.getDay() === 6) ? WEEKEND_SLOTS : WEEKDAY_SLOTS;
}

// ─── HELPERS ────────────────────────────────────────────────────────────────
function today()     { return new Date().toISOString().slice(0, 10); }
function tomorrow()  { const d = new Date(); d.setDate(d.getDate()+1); return d.toISOString().slice(0, 10); }
function nowIso()    { return new Date().toISOString(); }

const MONTHS_UK = ['січня','лютого','березня','квітня','травня','червня',
                   'липня','серпня','вересня','жовтня','листопада','грудня'];
const WEEKDAYS_UK = ['Нд','Пн','Вт','Ср','Чт','Пт','Сб'];

function fmtDateUk(ds) {
  const [y,m,d] = ds.split('-').map(Number);
  return `${d} ${MONTHS_UK[m-1]} ${y}`;
}
function fmtDateShort(ds) {
  const d = new Date(ds);
  return `${WEEKDAYS_UK[d.getDay()]}, ${fmtDateUk(ds)}`;
}

function fmtPhone(num) {
  const d = num.replace(/\D/g, '');
  if (d.length === 9) return `+34 ${d.slice(0,3)} ${d.slice(3,6)} ${d.slice(6)}`;
  if (d.length === 11 && d.startsWith('34')) return `+34 ${d.slice(2,5)} ${d.slice(5,8)} ${d.slice(8)}`;
  if (d.startsWith('34')) return `+${d.slice(0,2)} ${d.slice(2,5)} ${d.slice(5,8)} ${d.slice(8,11)}`;
  return `+${d.slice(0,2)} ${d.slice(2,5)} ${d.slice(5,8)} ${d.slice(8,11)}`;
}

function cleanWid(wid)   { return wid.replace(/@(c\.us|lid)$/, ''); }
function isAdmin(msg)    { return ADMIN_NUMBER && cleanWid(msg.from) === ADMIN_NUMBER; }
function phoneFromId(id) {
  const num = cleanWid(id);
  return num.startsWith('+') ? num : '+' + num;
}
function whatsappId(v)   {
  if (!v) return null;
  if (v.includes('@c.us') || v.includes('@lid')) return v;
  const num = v.replace(/\D/g, '');
  return num + '@c.us';
}

async function tryGetPhone(msg) {
  return null; // WhatsApp LID не віддає реальний номер — завжди питаємо
}

function getPhotoList() {
  try {
    if (!fs.existsSync(PHOTO_DIR)) return [];
    return fs.readdirSync(PHOTO_DIR)
      .filter(f => /\.(jpg|jpeg|png|webp)$/i.test(f))
      .sort();
  } catch { return []; }
}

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

async function getFreeSlots(dateStr) {
  const takenRows = await db.getTakenSlots(dateStr);
  const taken = new Set(takenRows.map(r => r.time_slot));
  return getSlotsForDate(dateStr).filter(s => !taken.has(s));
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
    log('WARN', `Telegram notify failed: ${e.message}`);
  }
}

// ─── SESSION ────────────────────────────────────────────────────────────────
const sessions = new Map();
function getSession(id) {
  if (!sessions.has(id)) sessions.set(id, { step: 'idle', data: {}, ts: Date.now() });
  return sessions.get(id);
}
function clearSession(id) { sessions.delete(id); }
setInterval(() => {
  const threshold = Date.now() - 30 * 60 * 1000;
  for (const [id, s] of sessions) if (s.ts < threshold) sessions.delete(id);
}, 5 * 60 * 1000);

// ─── TEXTS ──────────────────────────────────────────────────────────────────
const T = {
  welcome: `💅 *Ellizz Nails* \\| Ліза\n\nДівчатка, привіт 🌸\n\nЯ професійно навчаюсь манікюру та шукаю моделей для відпрацювання нових технік.\n\n✨ *Чому варто записатись?*\n▫️ Сертифікована майстриня\n▫️ Сучасні матеріали та дизайни\n▫️ Тепла атмосфера ☕️\n\n💖 *Оплата — тільки за матеріал*\n\n📍 Parla, Calle Carolina Coronado 15`,

  prices: `💵 *Прайс*\n\n🔥 Манікюр (моделі) — *від 15€*\n✨ Покриття гель-лаком — за домовленністю\n✨ Нарощування — за домовленністю\n🎨 Дизайн — за домовленністю`,

  info: `ℹ️ *Про бот*\n\nПоказує тільки вільні слоти. Після заявки майстер підтверджує запис.\n\n📍 Parla, Calle Carolina Coronado 15`,

  instagram: `📸 *Instagram*\n\nПідписуйся, щоб бачити нові роботи 👇`,

  chooseService: `💅 *Оберіть послугу*`,

  noSlots: `🌙 На жаль, на цей день немає вільних місць.`,

  namePrompt: `✨ Введіть ваше *ім'я*:`,
  phonePrompt: `📞 Введіть ваш *номер телефону* (наприклад 642101112):`,
  badPhone: `❌ Введіть номер (тільки цифри, наприклад 642101112).`,
  commentPrompt: `💬 Напишіть коментар або поставте *-*:`,
  badName: `❌ Введіть хоча б 2 символи.`,
  slotTaken: `😔 Цей час щойно зайняли. Напишіть *Привіт* щоб обрати інший.`,

  confirmTitle: `🪄 *Підтвердження*`,
  bookingPending: `🌸 *Вітаю!* 💅\n\nВаша заявка оформлена та очікує на підтвердження майстра ✨\n\n📅 {date}\n🕓 {time}\n\nЯк тільки майстер перевірить — я одразу напишу вам. Гарного дня! 💜`,
  bookingConfirmed: `✅ *Майстер підтвердив ваш запис!* 🎉\n\n📅 {date}\n🕓 {time}\n\nДо зустрічі в Ellizz Nails 💅\n\n📍 Parla, Calle Carolina Coronado 15`,
  bookingRejected: `💔 *На жаль, майстер скасував цю заявку.*\n\nСпробуйте обрати інший час — напишіть *Привіт* 😊`,
  reminder: `⏰ *Нагадування* 💅\n\n📅 {date}\n🕓 {time}\n\nЧекаю вас!`,

  canceled: `❌ Запис скасовано. Напишіть *Привіт* коли будете готові 😊`,
  thanks: `💜 Дякую! Я передала ваше питання майстру.\n\nНапишіть *Привіт* щоб повернутись до меню.`,
};

function fmtConfirm(sess) {
  return `${T.confirmTitle}\n━━━━━━━━━━━━━━\n👤 Ім'я: ${sess.data.name}\n📞 Телефон: ${fmtPhone(sess.data.phone)}\n💅 Послуга: ${sess.data.service}\n📅 Дата: ${fmtDateUk(sess.data.date)}\n🕓 Час: ${sess.data.timeSlot}${sess.data.comment ? `\n💬 ${sess.data.comment}` : ''}\n\n1️⃣  ✅ Підтвердити\n2️⃣  ❌ Скасувати\n\n_Напишіть 1 або 2_ 👇`;
}

function fmtBookingSummary(date, time) {
  return T.bookingPending.replace('{date}', fmtDateUk(date)).replace('{time}', time);
}

// ─── BUILDERS ───────────────────────────────────────────────────────────────
function mainMenuList() {
  return `${T.welcome}\n\n` +
    `━━━━ *Меню* ━━━━\n\n` +
    `1️⃣  📅 Записатись\n` +
    `2️⃣  💵 Ціни\n` +
    `3️⃣  🖼️ Роботи\n` +
    `4️⃣  📸 Instagram\n` +
    `5️⃣  ℹ️ Інфо\n\n` +
    `_Напишіть номер_ 👇`;
}

function mainMenuShort() {
  return `━━━━ *Меню* ━━━━\n\n` +
    `1️⃣  📅 Записатись\n` +
    `2️⃣  💵 Ціни\n` +
    `3️⃣  🖼️ Роботи\n` +
    `4️⃣  📸 Instagram\n` +
    `5️⃣  ℹ️ Інфо\n\n` +
    `_Напишіть номер_ 👇`;
}

function serviceList() {
  const lines = SERVICES.map((s, i) =>
    `${i + 1}️⃣  ${s.emoji} ${s.name} — ${s.price}`
  ).join('\n');
  return `${T.chooseService}\n\n${lines}\n\n_Напишіть номер_ 👇`;
}

function dateList(dates) {
  const lines = dates.map((d, i) =>
    `${i + 1}️⃣  ${fmtDateShort(d)}`
  ).join('\n');
  return `📅 *Оберіть дату*\n\n${lines}\n\n_Напишіть номер_ 👇`;
}

function slotList(dateStr, slots) {
  const lines = slots.map((s, i) =>
    `${i + 1}️⃣  🕓 ${s}`
  ).join('\n');
  return `📅 *${fmtDateUk(dateStr)}*\n\n${lines}\n\n_Напишіть номер_ 👇`;
}

function confirmButtons() {
  return `🪄 *Підтвердження*\n\n1️⃣  ✅ Підтвердити\n2️⃣  ❌ Скасувати\n\n_Напишіть 1 або 2_ 👇`;
}

function adminBookingButtons(bookingId) {
  return `🌸 *Нова заявка з WhatsApp* #${bookingId}\n\n` +
    `Щоб прийняти: \`/confirm ${bookingId}\`\n` +
    `Щоб відхилити: \`/cancel ${bookingId}\``;
}

// ─── CLIENT ─────────────────────────────────────────────────────────────────
const client = new Client({
  authStrategy: new LocalAuth({ dataPath: './sessions' }),
  puppeteer: {
    headless: true,
    executablePath: CHROME_PATH,
    args: [
      '--no-sandbox', '--disable-setuid-sandbox',
      '--disable-dev-shm-usage',
    ],
  },
});

client.on('qr', qr => {
  log('INFO', 'QR-код отримано. Скануйте через WhatsApp.');
  qrcode.generate(qr, { small: true });
  QRCode.toFile('/tmp/qr.png', qr, { type: 'png', width: 400 }, err => {
    if (err) log('ERROR', 'QR PNG помилка: ' + err.message);
    else log('INFO', 'QR PNG збережено в /tmp/qr.png');
  });
});

client.on('authenticated', () => log('INFO', 'WhatsApp авторизовано ✅'));
client.on('auth_failure', msg => log('ERROR', `Авторизація провалена: ${msg}`));

client.on('ready', () => {
  log('INFO', `${BOT_NAME} запущено 🚀`);
  if (ADMIN_NUMBER) {
    client.sendMessage(ADMIN_NUMBER, `✅ *${BOT_NAME}* запущено!\n\n/agenda — розклад\n/mañana — завтра\n/pending — очікують\n/confirm <ID>\n/cancel <ID>\n/bloquear YYYY-MM-DD\n/desbloquear YYYY-MM-DD`);
  }
});

// ─── NEW BOOKING NOTIFICATION HANDLER ──────────────────────────────────────
async function notifyAdminAboutBooking(msg, sess, bookingId) {
  if (!ADMIN_NUMBER) return;
  const adminMsg =
    `🌸 *Новий запис з WhatsApp* #${bookingId}\n` +
    `👤 ${sess.data.name}  📞 ${fmtPhone(sess.data.phone)}\n` +
    `💅 ${sess.data.service}  📅 ${fmtDateUk(sess.data.date)}  🕓 ${sess.data.timeSlot}\n` +
    `📥 ${sourceLabel('whatsapp')}`;
  await client.sendMessage(ADMIN_NUMBER, adminMsg);
  await client.sendMessage(ADMIN_NUMBER, adminBookingButtons(bookingId));
}

// ─── MAIN MESSAGE HANDLER ──────────────────────────────────────────────────
client.on('message', async msg => {
  if (msg.isGroupMsg) return;

  const id   = msg.from;
  const text = msg.body.trim();
  const low  = text.toLowerCase();

  // ── ADMIN COMMANDS ──────────────────────────────────────────────────────
  if (isAdmin(msg)) {
    if (text.startsWith('/agenda'))           return handleAgenda(msg, today());
    if (text.startsWith('/mañana') || text.startsWith('/manana'))
                                              return handleAgenda(msg, tomorrow());
    if (text.startsWith('/bloquear '))        return handleBlock(msg, text.split(' ')[1]?.trim(), true);
    if (text.startsWith('/desbloquear '))     return handleBlock(msg, text.split(' ')[1]?.trim(), false);
    if (text.startsWith('/pending'))          return handlePending(msg);
    if (text.startsWith('/confirm ')) {
      const idNum = parseInt(text.split(' ')[1]);
      if (idNum) return handleAdminAction(msg, 'confirm', idNum);
    }
    if (text.startsWith('/cancel ')) {
      const idNum = parseInt(text.split(' ')[1]);
      if (idNum) return handleAdminAction(msg, 'cancel', idNum);
    }
    if (text.startsWith('/')) {
      return msg.reply(`❓ Невідома команда.\n\n*Доступні:*\n/agenda — сьогодні\n/mañana — завтра\n/pending — очікують\n/confirm <ID>\n/cancel <ID>\n/bloquear YYYY-MM-DD\n/desbloquear YYYY-MM-DD`);
    }
  }

  // ── GLOBAL SHORTCUTS ────────────────────────────────────────────────────
  if (['0', 'скасувати', 'стоп', 'cancel', 'start', '/start'].includes(low)) {
    clearSession(id);
    return msg.reply(mainMenuList());
  }

  if (['привіт', 'hi', 'hello', 'вітаю', 'добрий день', 'хелло', 'hey', '👋'].includes(low) || low.startsWith('привіт')) {
    clearSession(id);
    return msg.reply(mainMenuList());
  }

  const sess = getSession(id);
  sess.ts = Date.now();

  // ── MAIN MENU SELECTIONS ────────────────────────────────────────────────
  if (sess.step === 'idle' || sess.step === 'main_menu') {
    if (low === '1' || text === '1') {
      clearSession(id);
      const s = getSession(id);
      s.step = 'choose_service';
      s.ts = Date.now();
      return msg.reply(serviceList());
    }
    if (low === '2' || text === '2') {
      await msg.reply(T.prices);
      return msg.reply(mainMenuShort());
    }
    if (low === '3' || text === '3') {
      const photos = getPhotoList();
      if (photos.length === 0) {
        await msg.reply('🖼️ Фото поки немає. Завітайте пізніше!');
      } else {
        await msg.reply('✨ *Мої роботи* 💅\n\nЗачекайте, завантажую фотографії…');
        for (const file of photos) {
          try {
            const media = MessageMedia.fromFilePath(path.join(PHOTO_DIR, file));
            await client.sendMessage(id, media, { caption: '✨ Ellizz Nails' });
          } catch (e) {
            log('WARN', `Photo send error ${file}: ${e.message}`);
          }
        }
      }
      return msg.reply(mainMenuShort());
    }
    if (low === '4' || text === '4') {
      await msg.reply(T.instagram);
      await msg.reply(`📸 Instagram: ${INSTAGRAM_URL}`);
      return msg.reply(mainMenuShort());
    }
    if (low === '5' || text === '5') {
      await msg.reply(T.info);
      return msg.reply(mainMenuShort());
    }
  }

  // ── STATE MACHINE ───────────────────────────────────────────────────────
  switch (sess.step) {

    case 'idle':
    case 'main_menu': {
      return msg.reply(mainMenuShort());
    }

    case 'choose_service': {
      const svc = SERVICES.find(s => s.id === text || s.name.toLowerCase() === low);
      if (!svc) return msg.reply(serviceList());
      sess.data.service = svc.name;
      sess.data.servicePrice = svc.price;
      const dates = await getAvailableDates();
      sess.data.availableDates = dates;
      sess.step = 'choose_date';
      await msg.reply(`✅ Обрано: *${svc.emoji} ${svc.name}* — ${svc.price}`);
      await msg.reply(dateList(dates));
      return;
    }

    case 'choose_date': {
      const dates = sess.data.availableDates || [];
      const idx = parseInt(text) - 1;
      if (!isNaN(idx) && idx >= 0 && idx < dates.length) {
        const dateStr = dates[idx];
        const freeSlots = await getFreeSlots(dateStr);
        if (!freeSlots.length) {
          await msg.reply(T.noSlots);
          return msg.reply(dateList(dates));
        }
        sess.data.date = dateStr;
        sess.data.freeSlots = freeSlots;
        sess.step = 'choose_time';
        return msg.reply(slotList(dateStr, freeSlots));
      }
      return msg.reply(dateList(dates));
    }

    case 'choose_time': {
      const slots = sess.data.freeSlots || [];
      const idx = parseInt(text) - 1;
      if (!isNaN(idx) && idx >= 0 && idx < slots.length) {
        const slot = slots[idx];
        const stillFree = await getFreeSlots(sess.data.date);
        if (!stillFree.includes(slot)) {
          await msg.reply(T.slotTaken);
          return msg.reply(slotList(sess.data.date, await getFreeSlots(sess.data.date)));
        }
        sess.data.timeSlot = slot;
        sess.step = 'enter_name';
        return msg.reply(T.namePrompt);
      }
      return msg.reply(slotList(sess.data.date, slots));
    }

    case 'enter_name': {
      if (text.length < 2) return msg.reply(T.badName);
      sess.data.name = text;
      const p = await tryGetPhone(msg);
      if (p) {
        sess.data.phone = p;
        sess.step = 'enter_comment';
        return msg.reply(T.commentPrompt);
      }
      sess.step = 'enter_phone';
      return msg.reply(T.phonePrompt);
    }

    case 'enter_phone': {
      const digits = text.replace(/[\s-]/g, '').replace(/\D/g, '');
      if (digits.length < 9) return msg.reply(T.badPhone);
      sess.data.phone = digits.startsWith('34') ? '+' + digits : '+34' + digits;
      sess.step = 'enter_comment';
      return msg.reply(T.commentPrompt);
    }

    case 'enter_comment': {
      sess.data.comment = (text === '-' || text === '') ? '' : text;
      sess.step = 'confirm';
      return msg.reply(fmtConfirm(sess));
    }

    case 'confirm': {
      if (text === '1') {
        const stillFree = await getFreeSlots(sess.data.date);
        if (!stillFree.includes(sess.data.timeSlot)) {
          clearSession(id);
          return msg.reply(T.slotTaken);
        }
        const now = nowIso();
        const clientId = await db.findOrCreateClient(sess.data.phone, sess.data.name, 'uk', 'whatsapp');
        const bookingId = await db.createBooking({
          user_id:   0,
          username:  'whatsapp',
          name:      sess.data.name,
          phone:     sess.data.phone,
          date:      sess.data.date,
          time_slot: sess.data.timeSlot,
          comment:   sess.data.comment || null,
          created_at: now,
          updated_at: now,
          language:  'uk',
          source:     'whatsapp',
          source_user_id: id,
          service:    sess.data.service,
          status:    'PENDING',
          client_id:  clientId,
        });
        log('BOOKING', `Новий #${bookingId} | ${sess.data.name} | ${sess.data.date} ${sess.data.timeSlot}`);
        await msg.reply(fmtBookingSummary(sess.data.date, sess.data.timeSlot));
        await notifyAdminAboutBooking(msg, sess, bookingId);
        await notifyMasterTelegram(
          `💬 <b>НОВА ЗАЯВКА З WHATSAPP</b>\n` +
          `👤 ${sess.data.name}  📞 ${fmtPhone(sess.data.phone)}\n` +
          `💅 ${sess.data.service}\n📅 ${fmtDateUk(sess.data.date)}  🕓 ${sess.data.timeSlot}\n` +
          `📥 ${sourceLabel('whatsapp')}\nID: ${bookingId}`,
          bookingId
        );
        clearSession(id);
        return;
      }
      if (text === '2') {
        clearSession(id);
        return msg.reply(T.canceled);
      }
      return msg.reply(`Напишіть *1* для підтвердження або *2* для скасування.`);
    }

    default: {
      clearSession(id);
      return msg.reply(mainMenuList());
    }
  }
});

// ─── ADMIN HANDLERS ─────────────────────────────────────────────────────────
const SOURCE_LABELS = { telegram: '📱 Telegram', website: '🌐 Веб-сайт', whatsapp: '💬 WhatsApp' };
function sourceLabel(s) { return SOURCE_LABELS[s] || s; }

async function handleAgenda(msg, dateStr) {
  const bookings = await db.getBookingsForDate(dateStr);
  if (!bookings.length) return msg.reply(`📅 *${fmtDateUk(dateStr)}*\n\nНемає записів.`);
  const lines = bookings.map(b => {
    const extra = [];
    if (b.service) extra.push(b.service);
    if (b.source) extra.push(sourceLabel(b.source));
    const extraStr = extra.length ? ` (${extra.join(', ')})` : '';
    return `🕓 *${b.time_slot}* — ${b.name}${extraStr}\n   📞 ${b.phone ? fmtPhone(b.phone) : '—'}${b.comment ? '\n   💬 ' + b.comment : ''}`;
  }).join('\n\n');
  return msg.reply(`📅 *${fmtDateUk(dateStr)}*\n\n${lines}`);
}

async function handleBlock(msg, dateStr, block) {
  if (!dateStr || !/^\d{4}-\d{2}-\d{2}$/.test(dateStr))
    return msg.reply(`❌ Формат: YYYY-MM-DD`);
  if (block) {
    await db.blockDay(dateStr, 'Заблоковано через WhatsApp');
    log('ADMIN', `Заблоковано день: ${dateStr}`);
    return msg.reply(`🔒 ${fmtDateUk(dateStr)} — заблоковано.`);
  } else {
    await db.unblockDay(dateStr);
    log('ADMIN', `Розблоковано день: ${dateStr}`);
    return msg.reply(`🔓 ${fmtDateUk(dateStr)} — розблоковано.`);
  }
}

async function handlePending(msg) {
  const bookings = await db.query(
    `SELECT id, name, phone, date, time_slot, service, comment, source FROM bookings WHERE status = 'PENDING' ORDER BY created_at ASC`
  );
  if (!bookings.length) return msg.reply('🕊️ Немає заявок на очікуванні.');
  for (const b of bookings) {
    const text =
      `🕊️ *#${b.id}*  ${b.name}${b.phone ? '  📞 ' + fmtPhone(b.phone) : ''}\n` +
      `💅 ${b.service || '—'}  📅 ${fmtDateUk(b.date)}  🕓 ${b.time_slot}\n` +
      `📥 ${sourceLabel(b.source || 'whatsapp')}` +
      (b.comment ? `\n💬 ${b.comment}` : '');
    await msg.reply(text);
    if (isAdmin(msg)) {
      await msg.reply(adminBookingButtons(b.id));
    }
  }
}

async function handleAdminAction(msg, action, bookingId) {
  if (!isAdmin(msg)) return;
  if (action === 'confirm') {
    await db.run(`UPDATE bookings SET status = 'BOOKED', updated_at = ? WHERE id = ?`, [nowIso(), bookingId]);
    log('ADMIN', `Підтверджено #${bookingId}`);
    await msg.reply(`✅ Запис #${bookingId} підтверджено.`);
    const b = (await db.query(`SELECT * FROM bookings WHERE id = ?`, [bookingId]))[0];
    if (b && b.source_user_id && b.source_user_id !== ADMIN_NUMBER) {
      try {
        await client.sendMessage(b.source_user_id,
          T.bookingConfirmed.replace('{date}', fmtDateUk(b.date)).replace('{time}', b.time_slot));
      } catch (e) { log('WARN', `Notify client #${bookingId} failed: ${e.message}`); }
    }
  } else {
    await db.run(`UPDATE bookings SET status = 'CANCELED', updated_at = ? WHERE id = ?`, [nowIso(), bookingId]);
    log('ADMIN', `Скасовано #${bookingId}`);
    await msg.reply(`❌ Запис #${bookingId} скасовано.`);
    const b = (await db.query(`SELECT * FROM bookings WHERE id = ?`, [bookingId]))[0];
    if (b && b.source_user_id && b.source_user_id !== ADMIN_NUMBER) {
      try { await client.sendMessage(b.source_user_id, T.bookingRejected); }
      catch (e) { log('WARN', `Notify client #${bookingId} failed: ${e.message}`); }
    }
  }
}

// ─── OUTBOUND NOTIFICATION QUEUE ───────────────────────────────────────────
// Відправка підтверджень/нагадувань з Telegram та сайту клієнтам через WhatsApp
setInterval(async () => {
  try {
    const notifications = await db.getPendingOutboundNotifications();
    for (const item of notifications) {
      const recipient = whatsappId(item.recipient);
      if (!recipient) {
        await db.markOutboundNotification(item.id, 'Bad recipient');
        continue;
      }
      try {
        const raw = item.message;
        if (raw.startsWith('IMG:')) {
          const imgPath = raw.slice(4).trim();
          if (fs.existsSync(imgPath)) {
            const media = MessageMedia.fromFilePath(imgPath);
            await client.sendMessage(recipient, media, { caption: '📸 GarAuto — скріншот сайту' });
          } else {
            await client.sendMessage(recipient, `❌ Файл не знайдено: ${imgPath}`);
          }
        } else {
          const message = raw.replace(/<[^>]+>/g, '');
          await client.sendMessage(recipient, message);
        }
        await db.markOutboundNotification(item.id);
        log('INFO', `Outbound #${item.id} sent to ${recipient}`);
      } catch (e) {
        log('WARN', `Outbound #${item.id} failed: ${e.message}`);
        await db.markOutboundNotification(item.id, e.message);
      }
    }
  } catch (e) {
    log('WARN', `Outbound queue error: ${e.message}`);
  }
}, 15 * 1000);

// ─── REMINDER CHECK ────────────────────────────────────────────────────────
setInterval(async () => {
  try {
    const bookings = await db.getBookingsNeedingReminder();
    for (const b of bookings) {
      const msgText = T.reminder
        .replace('{date}', fmtDateUk(b.date))
        .replace('{time}', b.time_slot);
      if (b.source_user_id && b.source_user_id !== ADMIN_NUMBER) {
        try {
          await client.sendMessage(b.source_user_id, msgText);
          await db.markReminded(b.id);
          log('INFO', `Reminder sent to #${b.id}`);
        } catch (e) {
          log('WARN', `Reminder #${b.id} failed: ${e.message}`);
        }
      }
    }
  } catch (e) {
    log('WARN', `Reminder check error: ${e.message}`);
  }
}, 60 * 60 * 1000); // щогодини

// ─── START ──────────────────────────────────────────────────────────────────
function startBot() {
  log('INFO', `Запуск ${BOT_NAME}…`);
  client.initialize()
    .then(() => log('INFO', 'Client initialized'))
    .catch(err => log('ERROR', `Client init failed: ${err.message}`));
}

client.on('disconnected', reason => {
  log('WARN', `Клієнт відключений: ${reason}. Перезапуск через 5с…`);
  setTimeout(() => {
    log('INFO', 'Спроба перезапуску…');
    startBot();
  }, 5000);
});

process.on('uncaughtException', err => {
  log('ERROR', `Uncaught: ${err.message}`);
  setTimeout(() => {
    log('INFO', 'Перезапуск після помилки…');
    startBot();
  }, 5000);
});

startBot();
