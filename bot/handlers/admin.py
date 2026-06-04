from datetime import timedelta

from telegram import Update
from telegram.ext import ContextTypes

from config import ADMIN_USERNAME
from database import set_setting
from keyboards.menus import admin_booking_actions, admin_menu
from services.booking_service import (
    approve_booking,
    block_day,
    cancel_booking,
    format_date_ua,
    free_slot,
    get_booking,
    list_blocked_days,
    list_bookings,
    list_bookings_for_date,
    list_bookings_for_week,
    list_pending_bookings,
    today,
)
from services.notification_service import notify_client_approved, notify_client_rejected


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
    contact = f"Telegram: @{username}" if source == "telegram" else f"Контакт: {row.get('source_user_id') or phone}"
    return (
        f"{title}\n"
        "━━━━━━━━━━━━━━\n"
        f"#{row['id']} | {status}\n"
        f"📅 {format_date_ua(row['date'])}\n"
        f"🕓 {row['time_slot']}\n"
        f"👤 {row.get('name') or '—'}\n"
        f"📞 {phone}\n"
        f"💅 {service}\n"
        f"📥 {source}\n"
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
    await update.message.reply_text(
        "💅 <b>Кабінет майстра</b>\n"
        "━━━━━━━━━━━━━━\n"
        f"🕊️ Очікують підтвердження: <b>{pending_count}</b>\n"
        f"📅 Записів сьогодні: <b>{today_count}</b>\n\n"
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


async def week_bookings(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update):
        await _deny(update)
        return
    _remember_admin_chat(update)
    await _send_booking_list(update, "🗓️ Записи на найближчі 7 днів", list_bookings_for_week())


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

    lines = ["📋 Підтверджені записи\n"]
    for row in rows:
        lines.append(_booking_card(row, "✅ Підтверджено"))
    await update.message.reply_text("\n\n".join(lines), reply_markup=admin_menu())


async def handle_booking_action(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update):
        await update.callback_query.answer("Немає доступу", show_alert=True)
        return

    query = update.callback_query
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

    booking = get_booking(booking_id)
    if not booking or not cancel_booking(booking_id):
        await query.edit_message_text("Заявку не знайдено або її вже оброблено.")
        return

    await query.edit_message_text(_booking_card({**booking, "status": "CANCELED"}, "❌ Скасовано майстром"))
    await notify_client_rejected(context, booking)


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
