import logging
import os
import time
from datetime import date, timedelta

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto, Update
from telegram.ext import ContextTypes

from config import ADMIN_USERNAME
from database import set_setting, get_client_by_phone, get_client_by_id, get_client_bookings, get_all_clients, migrate_bookings_to_clients
from keyboards.menus import admin_booking_actions, admin_menu, confirmed_booking_actions
from services.booking_service import (
    approve_booking,
    block_day,
    cancel_booking,
    complete_booking,
    format_date_ua,
    free_slot,
    get_booking,
    list_blocked_days,
    list_bookings,
    list_bookings_for_date,
    list_bookings_for_week,
    list_pending_bookings,
    list_week_schedule,
    today,
)
from services.notification_service import notify_client_approved, notify_client_rejected

_SOURCE_LABELS = {
    "telegram": "📱 Telegram",
    "website": "🌐 Веб-сайт",
    "whatsapp": "💬 WhatsApp",
}


def _source_label(source: str) -> str:
    return _SOURCE_LABELS.get(source, source)


def _is_admin(update: Update) -> bool:
    user = update.effective_user
    return bool(user and user.username and user.username.lower() == ADMIN_USERNAME)


async def _deny(update: Update) -> None:
    target = update.message or update.callback_query.message
    await target.reply_text("🔐 Ця зона тільки для майстра.")


def _booking_card(row: dict, title: str = "Запис") -> str:
    username = row.get("username") or "без username"
    phone = row.get("phone") or "—"
    comment = row.get("comment") or "—"
    status = row.get("status") or "—"
    source = row.get("source") or "telegram"
    service = row.get("service") or "—"
    if source == "telegram":
        contact = f"@{username}"
    elif source == "whatsapp":
        contact = phone
    else:
        contact = phone
    return (
        f"{title}\n"
        "━━━━━━━━━━━━━━\n"
        f"#{row['id']} | {status}\n"
        f"📅 {format_date_ua(row['date'])}\n"
        f"🕓 {row['time_slot']}\n"
        f"👤 {row.get('name') or '—'}\n"
        f"📞 {phone}\n"
        f"💅 {service}\n"
        f"📥 {_source_label(source)}\n"
        f"💌 {contact}\n"
        f"💬 {comment}"
    )


def _remember_admin_chat(update: Update) -> None:
    if update.effective_chat:
        set_setting("admin_chat_id", str(update.effective_chat.id))


async def master_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update):
        await _deny(update)
        return

    _remember_admin_chat(update)
    pending_count = len(list_pending_bookings(limit=100))
    today_count = len(list_bookings_for_date(today().isoformat()))
    schedule = list_week_schedule()
    week_count = sum(len(bookings) for bookings in schedule.values())
    await update.message.reply_text(
        "💅 <b>Кабінет майстра</b>\n"
        "━━━━━━━━━━━━━━\n"
        f"🕊️ Очікують підтвердження: <b>{pending_count}</b>\n"
        f"📅 Сьогодні: <b>{today_count}</b>\n"
        f"🗓️ На тижні: <b>{week_count}</b>\n\n"
        "Оберіть потрібний розділ нижче.",
        reply_markup=admin_menu(),
        parse_mode="HTML",
    )


async def _send_booking_list(update: Update, title: str, rows: list[dict]) -> None:
    if not rows:
        await update.message.reply_text(f"{title}\n\nЗаписів немає.", reply_markup=admin_menu())
        return

    lines = [title]
    for row in rows:
        lines.append(_booking_card(row))
    await update.message.reply_text("\n\n".join(lines), reply_markup=admin_menu())


async def today_bookings(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update):
        await _deny(update)
        return
    _remember_admin_chat(update)
    await _send_booking_list(update, "📅 Записи на сьогодні", list_bookings_for_date(today().isoformat()))


async def tomorrow_bookings(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update):
        await _deny(update)
        return
    _remember_admin_chat(update)
    day = today() + timedelta(days=1)
    await _send_booking_list(update, "🌙 Записи на завтра", list_bookings_for_date(day.isoformat()))


async def week_schedule(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update):
        await _deny(update)
        return
    _remember_admin_chat(update)
    schedule = list_week_schedule()
    if not schedule:
        await update.message.reply_text("📅 Розклад на цей тиждень порожній.", reply_markup=admin_menu())
        return
    total = sum(len(bookings) for bookings in schedule.values())
    lines = ["📅 <b>Розклад на тиждень</b>\n"]
    for day_iso in sorted(schedule):
        d = date.fromisoformat(day_iso)
        day_name = format_date_ua(day_iso).split(",")[0] if "," in format_date_ua(day_iso) else format_date_ua(day_iso)
        lines.append(f"📆 {format_date_ua(day_iso)}")
        for b in schedule[day_iso]:
            name = b.get("name") or "—"
            phone = b.get("phone") or "—"
            service = b.get("service") or "—"
            done = " ✅" if b.get("completed_at") else ""
            lines.append(f"  {b['time_slot']} — {name} {phone} 💅 {service}{done}")
        lines.append("")
    lines.append(f"━━━━━━━━━━━━━━\n✅ Всього: {total} записів")
    await update.message.reply_text("\n".join(lines), reply_markup=admin_menu(), parse_mode="HTML")


async def blocked_days(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update):
        await _deny(update)
        return
    _remember_admin_chat(update)
    rows = list_blocked_days()
    if not rows:
        await update.message.reply_text("🚫 Заблокованих майбутніх днів немає.", reply_markup=admin_menu())
        return
    lines = ["🚫 Заблоковані дні"]
    for row in rows:
        lines.append(f"• {row['date']} — {row.get('reason') or 'без коментаря'}")
    await update.message.reply_text("\n".join(lines), reply_markup=admin_menu())


async def slot_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update):
        await _deny(update)
        return
    _remember_admin_chat(update)
    await update.message.reply_text(
        "🛠️ Керування слотами\n"
        "━━━━━━━━━━━━━━\n"
        "Заблокувати день:\n"
        "/blockday 2026-06-10 вихідний\n\n"
        "Звільнити слот або скасувати запис:\n"
        "/freeslot 2026-06-10 16:00-18:00\n\n"
        "Скасувати заявку за ID:\n"
        "/cancel 12",
        reply_markup=admin_menu(),
    )


async def pending(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update):
        await _deny(update)
        return

    _remember_admin_chat(update)
    rows = list_pending_bookings(limit=30)
    if not rows:
        await update.message.reply_text("🕊️ Заявок на підтвердження немає.", reply_markup=admin_menu())
        return

    await update.message.reply_text("🕊️ <b>Заявки на підтвердження</b>", parse_mode="HTML")
    for row in rows:
        await update.message.reply_text(
            _booking_card(row, "🕊️ Очікує підтвердження"),
            reply_markup=admin_booking_actions(row["id"]),
        )


async def bookings(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update):
        await _deny(update)
        return

    _remember_admin_chat(update)
    rows = list_bookings(limit=30)
    if not rows:
        await update.message.reply_text("📋 Підтверджених записів немає.", reply_markup=admin_menu())
        return

    for row in rows:
        await update.message.reply_text(
            _booking_card(row, "✅ Підтверджено"),
            reply_markup=confirmed_booking_actions(row["id"]),
        )


async def handle_booking_action(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update):
        await update.callback_query.answer("Немає доступу", show_alert=True)
        return

    query = update.callback_query
    try:
        await query.answer()
        _remember_admin_chat(update)
        _, action, raw_booking_id = query.data.split(":")
        booking_id = int(raw_booking_id)

        if action == "confirm":
            booking = approve_booking(booking_id)
            if not booking:
                await query.edit_message_text("Заявку не знайдено або її вже оброблено.")
                return

            await query.edit_message_text(_booking_card(booking, "✅ Підтверджено майстром"))
            await notify_client_approved(context, booking)
            return

        if action == "complete":
            booking = complete_booking(booking_id)
            if not booking:
                await query.edit_message_text("Запис не знайдено або вже завершено.")
                return

            await query.edit_message_text(_booking_card(booking, "🔖 Завершено"))
            return

        booking = get_booking(booking_id)
        if not booking or not cancel_booking(booking_id):
            await query.edit_message_text("Заявку не знайдено або її вже оброблено.")
            return

        await query.edit_message_text(_booking_card({**booking, "status": "CANCELED"}, "❌ Скасовано майстром"))
        await notify_client_rejected(context, booking)
    except Exception:
        logging.exception("Error in handle_booking_action")
        try:
            await query.edit_message_text("❌ Сталася помилка. Спробуйте ще раз.")
        except Exception:
            pass


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update):
        await _deny(update)
        return

    _remember_admin_chat(update)
    if not context.args:
        await update.message.reply_text("Формат: /cancel ID\nНаприклад: /cancel 12")
        return

    try:
        booking_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("ID має бути числом.")
        return

    booking = get_booking(booking_id)
    if booking and cancel_booking(booking_id):
        await update.message.reply_text(f"✅ Запис #{booking_id} скасовано.", reply_markup=admin_menu())
        if booking.get("status") == "PENDING":
            await notify_client_rejected(context, booking)
    else:
        await update.message.reply_text("Запис не знайдено або він вже скасований.")


async def blockday(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update):
        await _deny(update)
        return

    _remember_admin_chat(update)
    if not context.args:
        await update.message.reply_text("Формат: /blockday YYYY-MM-DD причина\nНаприклад: /blockday 2026-05-27 вихідний")
        return

    day_iso = context.args[0]
    reason = " ".join(context.args[1:])
    try:
        block_day(day_iso, reason)
    except ValueError:
        await update.message.reply_text("Дата має бути у форматі YYYY-MM-DD.")
        return

    await update.message.reply_text(f"✅ День {day_iso} заблоковано.", reply_markup=admin_menu())


async def freeslot(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update):
        await _deny(update)
        return

    _remember_admin_chat(update)
    if len(context.args) < 2:
        await update.message.reply_text("Формат: /freeslot YYYY-MM-DD HH:MM-HH:MM\nНаприклад: /freeslot 2026-05-27 16:00-18:00")
        return

    day_iso = context.args[0]
    time_slot = context.args[1]
    count = free_slot(day_iso, time_slot)
    if count:
        await update.message.reply_text(f"✅ Слот {day_iso} {time_slot} звільнено.", reply_markup=admin_menu())
    else:
        await update.message.reply_text("Активного запису на цей слот не знайдено.")


async def adminid(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update):
        await _deny(update)
        return
    _remember_admin_chat(update)
    await update.message.reply_text(f"Ваш chat_id: {update.effective_chat.id}\nДодайте його в .env як ADMIN_CHAT_ID.")


def _client_card(client: dict) -> str:
    return (
        f"👤 <b>{client.get('name') or '—'}</b>\n"
        f"📞 <code>{client['phone']}</code>\n"
        f"🌐 Мова: {client.get('language') or 'uk'}\n"
        f"📥 Джерело: {client.get('source') or '—'}\n"
        f"📅 Візитів: <b>{client.get('total_visits') or 0}</b> (скасовано: {client.get('total_canceled') or 0})\n"
        f"🔄 Перший: {client.get('first_visit_date') or '—'}\n"
        f"🔄 Останній: {client.get('last_visit_date') or '—'}\n"
        f"🏷️ Теги: {client.get('tags') or '—'}\n"
        f"📝 Нотатки: {client.get('notes') or '—'}"
    )


def _client_booking_card(b: dict) -> str:
    return f"  #{b['id']} | {b['date']} {b['time_slot']} | {b.get('service') or '—'} | {b['status']}"


async def cliente(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update):
        await _deny(update)
        return
    _remember_admin_chat(update)

    if not context.args:
        await update.message.reply_text("Формат: /cliente +34642101112 або /cliente 642101112\nабо /cliente id:5")
        return

    arg = context.args[0]
    if arg.startswith("id:"):
        client = get_client_by_id(int(arg[3:]))
    else:
        phone = arg if arg.startswith("+") else "+34" + arg.lstrip("34")
        client = get_client_by_phone(phone)

    if not client:
        await update.message.reply_text("❌ Клієнта не знайдено.")
        return

    bookings = get_client_bookings(client["id"], limit=20)
    lines = [_client_card(client), "", "📋 <b>Записи:</b>"]
    if bookings:
        for b in bookings:
            lines.append(_client_booking_card(b))
    else:
        lines.append("  (немає)")
    await update.message.reply_text("\n".join(lines), parse_mode="HTML")


async def clientes(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update):
        await _deny(update)
        return
    _remember_admin_chat(update)

    clients = get_all_clients(limit=50)
    if not clients:
        await update.message.reply_text("📋 Клієнтів поки немає.")
        return

    lines = ["📋 <b>Всі клієнти:</b>\n"]
    for c in clients:
        lines.append(
            f"<code>{c['phone']}</code> — {c.get('name') or '—'} "
            f"| {c.get('total_visits') or 0} візитів | {c.get('last_visit_date') or '—'}"
        )
    await update.message.reply_text("\n".join(lines), parse_mode="HTML")


async def migrate(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update):
        await _deny(update)
        return
    _remember_admin_chat(update)
    migrated = migrate_bookings_to_clients()
    await update.message.reply_text(f"✅ Міграцію завершено. Оброблено телефонів: {migrated}.")


from services.photo_service import add_photo, delete_photo, get_photo_list, get_photo_path


async def photos(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update):
        await _deny(update)
        return
    _remember_admin_chat(update)

    images = get_photo_list()
    if images:
        media_group = []
        for i, filename in enumerate(images):
            path = get_photo_path(filename)
            with open(path, "rb") as f:
                data = f.read()
                if i == 0:
                    media_group.append(InputMediaPhoto(media=data, caption=f"📸 Всього фото: {len(images)}"))
                else:
                    media_group.append(InputMediaPhoto(media=data))
        await update.message.reply_media_group(media=media_group)

    lines = ["🖼️ <b>Керування фотографіями</b>\n"]
    if images:
        for i, f in enumerate(images):
            lines.append(f"<b>{i + 1}.</b> {f}")
    else:
        lines.append("Фотографій поки немає.")

    lines.append("\n➕ <b>Додати:</b> просто надішліть фото в цей чат")
    lines.append("❌ <b>Видалити:</b> натисніть кнопку під номером фото")

    await update.message.reply_text(
        "\n".join(lines),
        reply_markup=_photos_inline_keyboard(images),
        parse_mode="HTML",
    )


def _photos_inline_keyboard(images: list[str]) -> InlineKeyboardMarkup:
    buttons = []
    for i in range(len(images)):
        buttons.append([InlineKeyboardButton(f"❌ Видалити {i + 1}", callback_data=f"photo:del:{i}")])
    buttons.append([InlineKeyboardButton("➕ Додати фото", callback_data="photo:add")])
    return InlineKeyboardMarkup(buttons)


PHOTO_ADD_STATE = "awaiting_photo"


async def photo_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()

    if not _is_admin(update):
        await query.edit_message_text("🔐 Тільки для майстра.")
        return

    data = query.data
    if data == "photo:add":
        context.user_data[PHOTO_ADD_STATE] = True
        await query.edit_message_text("📸 Надішліть фото, яке хочете додати до портфоліо.")
        return

    if data.startswith("photo:del:"):
        index = int(data.split(":")[2])
        if delete_photo(index):
            await query.edit_message_text("✅ Фото видалено.")
        else:
            await query.edit_message_text("❌ Помилка: фото не знайдено.")
        await photos(update, context)


async def handle_admin_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update):
        return
    if not context.user_data.get(PHOTO_ADD_STATE):
        return

    try:
        photo = update.message.photo[-1]
        file = await photo.get_file()
        tmp = f"/tmp/portfolio_{int(time.time())}.jpg"
        await file.download_to_drive(tmp)

        filename = add_photo(tmp)
        os.remove(tmp)

        if filename:
            context.user_data[PHOTO_ADD_STATE] = False
            await update.message.reply_text(f"✅ Фото <b>{filename}</b> додано до портфоліо!", parse_mode="HTML")
            await photos(update, context)
        else:
            await update.message.reply_text("❌ Помилка при збереженні фото.")
    except Exception:
        logging.exception("Photo upload failed")
        await update.message.reply_text("❌ Помилка при завантаженні фото. Спробуйте ще раз.")
