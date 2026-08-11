import logging
from html import escape

from telegram.ext import ContextTypes

from config import ADMIN_CHAT_ID
from database import enqueue_notification, get_setting
from keyboards.menus import admin_booking_actions
from locales import t
from services.booking_service import format_date_i18n, format_date_ua

_SOURCE_LABELS = {
    "telegram": "📱 Telegram",
    "website": "🌐 Веб-сайт",
    "whatsapp": "💬 WhatsApp",
}


def _source_label(source: str) -> str:
    return _SOURCE_LABELS.get(source, source)


def admin_message(booking: dict) -> str:
    username = escape(booking.get("username") or "без username")
    phone = escape(booking.get("phone") or "—")
    comment = escape(booking.get("comment") or "—")
    name = escape(booking.get("name") or "—")
    language = booking.get("language") or "uk"
    source = booking.get("source") or "telegram"
    if source == "telegram":
        contact = f"@{username}"
    else:
        contact = phone
    return (
        "🕊️ <b>НОВА ЗАЯВКА НА ЗАПИС</b>\n"
        "━━━━━━━━━━━━━━\n"
        f"👤 Ім'я: {name}\n"
        f"📞 Телефон: {phone}\n"
        f"📅 Дата: {format_date_ua(booking['date'])}\n"
        f"🕓 Час: {booking['time_slot']}\n"
        f"💅 Послуга: {escape(booking.get('service') or '—')}\n"
        f"💬 Коментар: {comment}\n"
        f"🌐 Мова: {language.upper()}\n"
        f"📥 Джерело: {_source_label(source)}\n"
        f"💌 Контакт: {contact}\n"
        f"ID запису: {booking['id']}\n\n"
        "Підтвердити запис?"
    )


def reminder_message(booking: dict) -> str:
    language = booking.get("language") or "uk"
    return t(
        language,
        "reminder",
        date=format_date_i18n(booking["date"], language, with_weekday=True),
        time=booking["time_slot"],
    )


def client_approved_message(booking: dict) -> str:
    language = booking.get("language") or "uk"
    return t(
        language,
        "approved",
        date=format_date_i18n(booking["date"], language, with_weekday=True),
        time=booking["time_slot"],
    )


def client_rejected_message(booking: dict) -> str:
    return t(booking.get("language") or "uk", "rejected")


async def notify_admin(context: ContextTypes.DEFAULT_TYPE, booking: dict) -> None:
    admin_chat_id = ADMIN_CHAT_ID or get_setting("admin_chat_id")
    if admin_chat_id:
        await context.bot.send_message(
            chat_id=int(admin_chat_id),
            text=admin_message(booking),
            reply_markup=admin_booking_actions(booking["id"]),
            parse_mode="HTML",
        )
        return

    await context.bot.send_message(
        chat_id=booking["user_id"],
        text=t(booking.get("language"), "admin_will_see"),
    )


async def notify_client_approved(context: ContextTypes.DEFAULT_TYPE, booking: dict) -> None:
    await _notify_client(context, booking, client_approved_message(booking))


async def notify_client_rejected(context: ContextTypes.DEFAULT_TYPE, booking: dict) -> None:
    await _notify_client(context, booking, client_rejected_message(booking))


async def _notify_client(context: ContextTypes.DEFAULT_TYPE, booking: dict, message: str) -> None:
    source = booking.get("source") or "telegram"
    if source == "telegram":
        await context.bot.send_message(chat_id=booking["user_id"], text=message, parse_mode="HTML")
        return
    recipient = booking.get("source_user_id") or booking.get("phone")
    if recipient:
        enqueue_notification("whatsapp", recipient, message)


async def send_due_reminders(context: ContextTypes.DEFAULT_TYPE, bookings: list[dict]) -> None:
    for booking in bookings:
        await _notify_client(context, booking, reminder_message(booking))


def admin_reminder_text(booking: dict) -> str:
    name = escape(booking.get("name") or "—")
    phone = escape(booking.get("phone") or "—")
    service = escape(booking.get("service") or "—")
    return (
        "⏰ <b>Нагадування про запис</b>\n"
        "━━━━━━━━━━━━━━\n"
        f"👤 {name}\n"
        f"📞 {phone}\n"
        f"📅 {format_date_ua(booking['date'])}\n"
        f"🕓 {booking['time_slot']}\n"
        f"💅 {service}"
    )


async def notify_admin_reminder(context: ContextTypes.DEFAULT_TYPE, booking: dict) -> None:
    admin_chat_id = ADMIN_CHAT_ID or get_setting("admin_chat_id")
    if admin_chat_id:
        try:
            await context.bot.send_message(
                chat_id=int(admin_chat_id),
                text=admin_reminder_text(booking),
                parse_mode="HTML",
            )
        except Exception:
            logging.exception("Failed to send admin reminder")
