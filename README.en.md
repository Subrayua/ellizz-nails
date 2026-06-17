# Ellizz.Booking 🌸

**Multi-channel booking system for small businesses**

Three client channels (website, Telegram, WhatsApp) — one shared database. Clients book, admin confirms, all notifications in real time.

> *This isn't just a nail salon. It's a ready-made architecture for any business that needs appointments: barbershop, dentistry, coworking, restaurant, online consultations.*

---

## Architecture

```
Client ──→ 🌐 Website ──→┐
Client ──→ 🤖 Telegram ──→┤  SQLite  ──→ 📱 Telegram Admin
Client ──→ 💬 WhatsApp ──→┘  (WAL)        (confirmation)
```

All three channels read and write to the same database. The admin manages everything through Telegram — sees requests from all sources, confirms or cancels with a single tap.

---

## How it works

### Booking lifecycle

```
FREE → RESERVED (2 min) → PENDING → BOOKED
                              └→ CANCELED
```

1. Client picks date, time, service via any channel
2. Slot is temporarily reserved for 2 minutes
3. Client enters name and phone
4. Request is sent to admin with confirm/cancel buttons
5. Admin confirms → client gets notified
6. Automatic reminder 24 hours before

Double-booking is impossible: a unique SQLite index prevents conflicts at the database level.

### Channels

**🌐 Website** — single-page application with a step-by-step form, calendar, Google Maps, two languages (EN/ES/UK). Admin receives notifications via Telegram Bot API with inline buttons.

**🤖 Telegram** — dialog with buttons: pick date → time → service. Supports contact sharing. Conversation handler with 6 states.

**💬 WhatsApp** — numbered menu: `1 — book, 2 — prices, 3 — portfolio...`. A full finite state machine with 30-minute session memory.

---

## Tech stack

| Component | Technology |
|-----------|-----------|
| Website | Flask (Python 3.14) + SPA (vanilla HTML/CSS/JS) |
| Telegram bot | python-telegram-bot 21.x |
| WhatsApp bot | whatsapp-web.js + Puppeteer |
| Database | SQLite (WAL, single file) |
| Server | nginx + gunicorn + Let's Encrypt |

---

## Features

- **Conflict-free**: unique `uniq_active_slot` index prevents double-booking
- **Reservation timeout**: incomplete bookings auto-cancel after 2 minutes
- **Blackout days**: admin blocks a day — all pending requests for that date are auto-canceled
- **Blacklist**: blocked users cannot book
- **Rate limits**: 5s between actions in Telegram, 5 req/min on the API
- **Reminders**: 24 hours before the appointment via both bots
- **CRM**: client profiles with visit stats, notes, tags
- **Multi-language**: Ukrainian, Spanish, English (website)
- **Portfolio**: admin uploads photos via Telegram → published on website and both bots

---

## Universalization

This architecture isn't tied to manicure. Swap the service names, time slots, and greeting texts — and you get a ready-made system for:

| Business | Example |
|----------|---------|
| 🪑 Barbershop | Haircuts, shaving, styling |
| 🦷 Dentistry | Cleaning, treatment, whitening |
| 💻 Coworking | Desk & meeting room booking |
| 🍽️ Restaurant | Table reservations |
| 🧘 Yoga studio | Class bookings |
| 📞 Online consultations | Lawyers, psychologists, tutors |
| 🚗 Auto repair | Service appointments |

What to change:
- `config.py`: slots, working days, booking window
- `locales.py`: service names, welcome texts, language strings
- One line in the DB or `.env`: `SERVICES`

---

## Deployment

```bash
git clone https://github.com/Subrayua/ellizz-nails
cd ellizz-nails

# Python (bot + web)
python3 -m venv venv-bot
venv-bot/bin/pip install -r bot/requirements.txt
python3 -m venv venv-web
venv-web/bin/pip install -r web/requirements.txt

# Node.js (WhatsApp)
cd whatsapp && npm install

# Configure .env files (bot, web, whatsapp)
# Then run:
systemctl start ellizz-bot           # Telegram bot
cd whatsapp && node bot.js           # WhatsApp bot
venv-web/bin/gunicorn -w 2 -b 127.0.0.1:5000 app:app  # Web
```

**Environment variables:**

| Variable | For | Description |
|----------|-----|-------------|
| `TELEGRAM_BOT_TOKEN` | bot, web, whatsapp | Token from BotFather |
| `ADMIN_USERNAME` | bot | Admin's Telegram username |
| `ADMIN_NUMBER` | whatsapp | Admin's WhatsApp number |
| `ADMIN_CHAT_ID` | bot, web | Chat ID (auto-detected) |
| `DB_PATH` | all | Path to SQLite file |
| `CHROME_PATH` | whatsapp | Path to Chrome for Puppeteer |

---

## Project structure

```
├── bot/          # Telegram bot (Python)
│   ├── bot.py          # Entry point
│   ├── handlers/       # start.py, booking.py, admin.py
│   ├── services/       # booking_service, notification_service, photo_service
│   └── keyboards/      # Inline and reply keyboards
├── web/          # Website + API (Flask)
│   ├── app.py          # API endpoints + static files
│   └── static/         # index.html + images
├── whatsapp/     # WhatsApp bot (Node.js)
│   └── bot.js          # State machine + admin commands
└── data/         # SQLite database (single file)
```

---

## About

Built for a real nail salon in Parla, Madrid. All logic is battle-tested on live clients: the bot takes requests daily, the admin confirms via Telegram, clients receive WhatsApp notifications.

**License:** MIT
