# Ellizz.Nails 🌸

> Багатоканальна система онлайн-запису на манікюр у Parlі, Madrid.
> Три канали зв'язку — **вебсайт**, **Telegram-бот** і **WhatsApp-бот** — працюють через єдину базу даних.

---

## ✨ Можливості

### Загальні
- **Бронювання через 3 канали**: веб, Telegram, WhatsApp — усі дані в одній БД
- **Двомовність**: іспанська (ES) та українська (UA) — вибір мови зберігається
- **Розумний розклад**: будні (16:00–20:00) та вихідні (14:00–20:00)
- **7-денне вікно запису**: доступні найближчі дати
- **Захист від дублів**: SQLite унікальні індекси не дають записатись двічі на один слот
- **Адмін-панель у Telegram**: підтвердження/скасування записів, блокування днів, звіти
- **Сповіщення майстра**: новий запис з будь-якого каналу → Telegram із кнопками
- **Сповіщення клієнта**: WhatsApp-повідомлення про підтвердження
- **Нагадування за 24 години**: автоматична перевірка щогодини

### 🌐 Вебсайт
- Сучасний дизайн: пастельна палітра, glassmorphism, плавні анімації
- **5-крокова форма запису**: календар → час → послуга → контакти → підтвердження
- **Кастомний Select** замість нативного `<select>` — однаковий вигляд на всіх браузерах
- **Адаптивність**: мобільне меню (hamburger), сенсорний режим, breakpoints
- **Карта**: інтерактивна Google Maps вставка з адресою
- **Rate limiting**: 5 запитів/хв на бронювання, 10/хв на загальні endpoint'и

### 🤖 Telegram-бот
- Інтерактивне меню з кнопками
- **Тимчасове резервування** слота на 2 хвилини під час заповнення даних
- **Кнопки дат** з назвами днів тижня двома мовами
- **Підтвердження через контакт Telegram** (або вручну)
- **Команди адміна**: `/master`, `/pending`, `/blockday`, `/freeslot`, `/cancel`
- **Запобігання спаму**: 5-секундна затримка між повідомленнями

### 💬 WhatsApp-бот
- **Стейт-машина**: покроковий діалог (послуга → дата → час → ім'я → телефон)
- **Гаряча перевірка слота**: повторна перевірка перед фінальним підтвердженням
- **Автоматичне чищення**: витікання сесій через 30 хв бездіяльності
- **Адмін-команди**: `/agenda` (сьогодні), `/mañana` (завтра), `/bloquear`, `/desbloquear`
- **Опитування `outbound_notifications`** кожні 15 секунд для відправки підтверджень

---

## 🏗 Архітектура

```
                   ┌──────────────────┐
                   │    Клієнт (Web)   │
                   └────────┬─────────┘
                            │
                            ▼
              ┌─────────────────────────┐
              │   nginx (reverse proxy) │
              │   port 80 → 301 HTTPS   │
              │   port 443 → :5000      │
              └─────────────┬───────────┘
                            │
                            ▼
              ┌─────────────────────────┐
              │   Flask Web App         │
              │   /api/book             │
              │   /api/slots/<date>     │
              │   /api/available-dates  │
              │   /api/health           │
              └─────────────┬───────────┘
                            │
      ┌─────────────────────┼─────────────────────┐
      │                     │                      │
      ▼                     ▼                      ▼
┌─────────────┐   ┌───────────────┐   ┌──────────────────┐
│ Telegram Bot │   │  SQLite DB    │   │  WhatsApp Bot    │
│ (python-tele│   │ bookings.db   │   │ (Node.js +       │
│  gram-bot)   │   │               │   │  whatsapp-web.js)│
└──────┬──────┘   └───────────────┘   └────────┬─────────┘
       │                                        │
       └──────────────┬─────────────────────────┘
                      │
                      ▼
        ┌──────────────────────────┐
        │  Telegram Admin          │
        │  (notifications + inline │
        │   confirm/cancel buttons)│
        └──────────────────────────┘
```

### Схема даних

**`bookings`** — основна таблиця:
| Поле | Тип | Опис |
|------|-----|------|
| `id` | INTEGER PK | ID запису |
| `user_id` | INTEGER | ID клієнта |
| `name` | TEXT | Ім'я |
| `phone` | TEXT | Телефон |
| `date` | TEXT (YYYY-MM-DD) | Дата |
| `time_slot` | TEXT | Час (напр. `16:00-18:00`) |
| `service` | TEXT | Послуга |
| `status` | TEXT | `PENDING` / `BOOKED` / `CANCELED` / `RESERVED` |
| `source` | TEXT | `website` / `telegram` / `whatsapp` |

Інші таблиці: `blocked_days`, `blacklist`, `user_settings`, `app_settings`, `outbound_notifications`, `bot_logs`.

---

## 🧰 Стек технологій

| Компонент | Мова | Фреймворк | База даних |
|-----------|------|-----------|------------|
| **Вебсайт** | Python 3 | Flask + gunicorn | SQLite |
| **Telegram-бот** | Python 3 | python-telegram-bot 21.x | SQLite |
| **WhatsApp-бот** | Node.js 18+ | whatsapp-web.js 1.23 | SQLite |
| **Сервер** | Ubuntu | nginx + Let's Encrypt (certbot) | DuckDNS |

**Основні залежності:**
- Python: `Flask>=3.1`, `flask-cors>=5`, `gunicorn>=23`, `python-telegram-bot>=21`
- Node.js: `whatsapp-web.js`, `sqlite3`, `qrcode-terminal`, `dotenv`

---

## 📁 Структура проекту

```
ellizz-nails/
├── web/                      # Вебсайт + API
│   ├── app.py                # Flask додаток (endpoint'и, БД, rate limiting)
│   ├── requirements.txt
│   ├── .env.example
│   └── static/
│       └── index.html        # SPA фронтенд (HTML + CSS + JS)
│
├── bot/                      # Telegram-бот
│   ├── bot.py                # Точка входу
│   ├── config.py             # Конфігурація з .env
│   ├── database.py           # Ініціалізація БД та схема
│   ├── locales.py            # Локалізація (ES/UA)
│   ├── handlers/
│   │   ├── start.py          # /start, меню, мова
│   │   ├── booking.py        # Бронювання (діалог)
│   │   └── admin.py          # Адмін-команди
│   ├── services/
│   │   ├── booking_service.py    # Логіка бронювання
│   │   └── notification_service.py  # Сповіщення
│   └── keyboards/
│       └── menus.py          # Клавіатури
│
├── whatsapp/                 # WhatsApp-бот
│   ├── bot.js                # Головний файл (стейт-машина)
│   ├── database.js           # Робота з SQLite
│   ├── logger.js             # Логування
│   ├── package.json
│   └── start.bat             # Запуск на Windows
│
├── data/
│   └── bookings.db           # Спільна база даних (SQLite)
│
├── env/                      # Файли з секретами (не в git)
│   ├── telegram.env
│   ├── web.env
│   └── whatsapp.env
│
├── .env.example              # Шаблон змінних середовища
├── .gitignore
└── README.md
```

---

## 🚀 Швидкий старт

### Передумови
- Python 3.10+
- Node.js 18+ (для WhatsApp)
- SQLite 3

### 1. Клонувати репозиторій

```bash
git clone https://github.com/Subrayua/ellizz-nails.git
cd ellizz-nails
```

### 2. Налаштувати змінні середовища

```bash
cp .env.example .env
# Відредагуйте .env — вставте свої токени
```

### 3. Запустити вебсайт

```bash
cd web
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
DB_PATH=../data/bookings.db python app.py
# Відкрити http://localhost:5000
```

### 4. Запустити Telegram-бота

```bash
cd bot
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python bot.py
```

### 5. Запустити WhatsApp-бота

```bash
cd whatsapp
npm install
node bot.js
# Відскануйте QR-код у терміналі
```

---

## 🔧 Змінні середовища

| Змінна | Де використовується | Опис |
|--------|---------------------|------|
| `TELEGRAM_BOT_TOKEN` | bot, web, whatsapp | Токен Telegram-бота (від [@BotFather](https://t.me/botfather)) |
| `ADMIN_USERNAME` | bot | Telegram username майстра |
| `ADMIN_CHAT_ID` | bot, web | Chat ID для сповіщень (можна отримати через `/adminid`) |
| `ADMIN_NUMBER` | whatsapp | WhatsApp ID майстра (формат `XXXXXXXXXXX@c.us`) |
| `INSTAGRAM_URL` | bot | Посилання на Instagram |
| `TIMEZONE` | всі | Часовий пояс (за замовчуванням `Europe/Madrid`) |
| `DB_PATH` | всі | Шлях до SQLite БД |
| `PORT` | web | Порт Flask (за замовчуванням `5000`) |
| `CHROME_PATH` | whatsapp | Шлях до Chromium (для whatsapp-web.js) |

---

## 🌐 Деплой на сервері

Вебсайт розгорнуто на **Ubuntu** з **nginx** як reverse proxy:

```
ellizz-nails.duckdns.org:443 (HTTPS)
         ↓
nginx (reverse proxy)
         ↓
localhost:5000 (Flask / gunicorn)
```

**SSL-сертифікат** від Let's Encrypt, автоматичне оновлення через certbot.

```bash
# Перевірити статус
curl https://ellizz-nails.duckdns.org/api/health

# Перевірити SSL
echo | openssl s_client -connect ellizz-nails.duckdns.org:443 2>/dev/null | openssl x509 -noout -enddate
```

---

## 📜 API Endpoints (Web)

| Метод | Шлях | Опис |
|-------|------|------|
| `GET` | `/api/health` | Перевірка стану |
| `GET` | `/api/available-dates` | Наступні 7 днів зі статусом |
| `GET` | `/api/slots/<YYYY-MM-DD>` | Слоти на дату |
| `POST` | `/api/book` | Створити запис (JSON body) |

**Приклад POST /api/book:**
```json
{
  "name": "Анна",
  "phone": "+34612345678",
  "date": "2026-06-08",
  "time_slot": "16:00-18:00",
  "service": "Manicura",
  "comment": "Без покриття"
}
```

---

## 🤝 Як зробити свій внесок

1. Fork репозиторію
2. Створіть гілку: `git checkout -b feature/your-feature`
3. Зробіть зміни та закомітьте: `git commit -am 'Add feature'`
4. Запуште: `git push origin feature/your-feature`
5. Відкрийте Pull Request

---

## 📄 Ліцензія

MIT License — вільно використовуйте, модифікуйте та поширюйте.

---

## 💬 Контакти

- **Instagram**: [@nails.ellizzbeauty](https://instagram.com/nails.ellizzbeauty)
- **Telegram**: [@ellizzabez](https://t.me/ellizzabez)
- **Адреса**: Calle Carolina Coronado, 15, Parla, Madrid
