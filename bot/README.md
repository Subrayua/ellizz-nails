# Nails Bot

Telegram bot for a manicure studio, built with `python-telegram-bot` and SQLite.

## Features

- Language choice on `/start`: Ukrainian and Spanish
- Styled salon menu with manicure-themed messages
- Booking for the next 7 days only
- Date buttons include weekday labels: `Пн`, `Вт`, `Mié`, `Jue`, etc.
- Different slots for weekdays and weekends
- Busy slots are hidden from clients
- Temporary reservation for 2 minutes while the client enters details
- Phone is requested via Telegram contact sharing, not typed manually
- Client can refuse to share a phone number; the booking keeps Telegram username/id
- Client requests become `PENDING` until the master confirms them
- Master has a separate menu with `/master` or `/admin`
- Protection from double booking via SQLite unique indexes
- One active booking per client
- Admin notifications with confirm/cancel buttons
- Client receives a confirmation message only after master approval
- Admin commands for bookings, cancellation, blocked days, and freeing slots
- 24-hour reminders
- 5-second anti-spam cooldown
- Logs in `bot.log`

## Run

```powershell
cd C:\Users\Roman\Documents\nails_bot
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe bot.py
```

## Environment

Create or edit `.env`:

```env
TELEGRAM_BOT_TOKEN=YOUR_TOKEN
ADMIN_USERNAME=rommaua
ADMIN_CHAT_ID=
INSTAGRAM_URL=https://instagram.com/rommaua
TIMEZONE=Europe/Madrid
```

For automatic admin notifications, open the bot from `@rommaua`, send:

```text
/adminid
```

Then copy the returned `chat_id` into `ADMIN_CHAT_ID`.

## Admin Commands

```text
/bookings
/pending
/master
/admin
/cancel ID
/blockday YYYY-MM-DD reason
/freeslot YYYY-MM-DD HH:MM-HH:MM
/adminid
```

Examples:

```text
/cancel 12
/blockday 2026-05-27 day off
/freeslot 2026-05-27 16:00-18:00
```

## Booking Flow

```text
Client selects date and time
→ slot is RESERVED for 2 minutes
→ client enters name
→ Telegram asks to share phone number
→ client can share contact or choose “without phone”
→ client adds optional comment
→ request becomes PENDING
→ master confirms or cancels in /master
→ if confirmed, client receives the final confirmation
```

## Project Structure

```text
nails_bot/
  bot.py
  config.py
  database.py
  locales.py
  handlers/
    start.py
    booking.py
    admin.py
  services/
    booking_service.py
    notification_service.py
  keyboards/
    menus.py
  database/
    bookings.db
```
