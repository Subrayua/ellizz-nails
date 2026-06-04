from datetime import datetime
from html import escape

from telegram import ReplyKeyboardRemove, Update
from telegram.ext import ContextTypes, ConversationHandler

from config import BOOKING_DAYS_AHEAD, COOLDOWN_SECONDS
from database import get_user_language
from keyboards.menus import contact_keyboard, confirm_keyboard, dates_keyboard, main_menu, slots_keyboard
from locales import DEFAULT_LANGUAGE, normalize_lang, t
from services.booking_service import (
    ActiveBookingError,
    BlacklistedError,
    SlotUnavailableError,
    cancel_user_reservation,
    format_date_i18n,
    get_available_dates,
    get_available_slots,
    reserve_slot,
    submit_booking_request,
)
from services.notification_service import notify_admin

CHOOSING_DATE, CHOOSING_SLOT, NAME, PHONE, COMMENT, CONFIRM = range(6)


def _language(update: Update, context: ContextTypes.DEFAULT_TYPE) -> str:
    if "language" in context.user_data:
        return normalize_lang(context.user_data["language"])

    user = update.effective_user
    language = get_user_language(user.id) if user else DEFAULT_LANGUAGE
    language = normalize_lang(language)
    context.user_data["language"] = language
    return language


def _username(update: Update) -> str | None:
    user = update.effective_user
    return user.username if user and user.username else None


def _cooldown_ok(context: ContextTypes.DEFAULT_TYPE, user_id: int) -> bool:
    now = datetime.now().timestamp()
    cooldowns = context.bot_data.setdefault("cooldowns", {})
    last = cooldowns.get(user_id, 0)
    if now - last < COOLDOWN_SECONDS:
        return False
    cooldowns[user_id] = now
    return True


async def start_booking(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    language = _language(update, context)
    user_id = update.effective_user.id
    if not _cooldown_ok(context, user_id):
        await update.message.reply_text(t(language, "cooldown"))
        return ConversationHandler.END

    dates = get_available_dates()
    if not dates:
        await update.message.reply_text(t(language, "no_dates"), reply_markup=main_menu(language))
        return ConversationHandler.END

    await update.message.reply_text(
        t(language, "choose_date"),
        reply_markup=dates_keyboard(dates, language),
        parse_mode="HTML",
    )
    return CHOOSING_DATE


async def choose_date(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    language = _language(update, context)
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "book:back:start":
        await query.edit_message_text(t(language, "choose_action"))
        return ConversationHandler.END

    day_iso = data.replace("book:date:", "", 1)
    slots = get_available_slots(day_iso)
    context.user_data["selected_date"] = day_iso

    if not slots:
        dates = get_available_dates()
        await query.edit_message_text(
            t(language, "date_busy"),
            reply_markup=dates_keyboard(dates, language),
        )
        return CHOOSING_DATE

    await query.edit_message_text(
        t(
            language,
            "choose_slot",
            date=format_date_i18n(day_iso, language, with_weekday=True),
        ),
        reply_markup=slots_keyboard(day_iso, slots, language),
        parse_mode="HTML",
    )
    return CHOOSING_SLOT


async def choose_slot(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    language = _language(update, context)
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "book:back:dates":
        dates = get_available_dates()
        await query.edit_message_text(
            t(language, "choose_date"),
            reply_markup=dates_keyboard(dates, language),
            parse_mode="HTML",
        )
        return CHOOSING_DATE

    _, _, day_iso, time_slot = data.split(":", 3)
    user = update.effective_user

    try:
        booking_id = reserve_slot(user.id, _username(update), day_iso, time_slot, language=language)
    except ActiveBookingError:
        await query.edit_message_text(t(language, "active_booking"))
        return ConversationHandler.END
    except BlacklistedError:
        await query.edit_message_text(t(language, "blacklisted"))
        return ConversationHandler.END
    except SlotUnavailableError:
        slots = get_available_slots(day_iso)
        if slots:
            await query.edit_message_text(
                t(language, "slot_taken"),
                reply_markup=slots_keyboard(day_iso, slots, language),
            )
            return CHOOSING_SLOT
        await query.edit_message_text(
            t(language, "day_taken"),
            reply_markup=dates_keyboard(get_available_dates(), language),
        )
        return CHOOSING_DATE

    context.user_data["booking"] = {
        "id": booking_id,
        "date": day_iso,
        "time_slot": time_slot,
        "language": language,
    }
    await query.edit_message_text(t(language, "reserved"), parse_mode="HTML")
    return NAME


async def get_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    language = _language(update, context)
    context.user_data["booking"]["name"] = update.message.text.strip()
    await update.message.reply_text(
        t(language, "ask_phone"),
        reply_markup=contact_keyboard(language),
        parse_mode="HTML",
    )
    return PHONE


async def get_phone(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    language = _language(update, context)
    contact = update.message.contact
    if contact and (contact.user_id is None or contact.user_id == update.effective_user.id):
        context.user_data["booking"]["phone"] = contact.phone_number
        message = t(language, "phone_saved")
    else:
        context.user_data["booking"]["phone"] = ""
        message = t(language, "phone_skipped")

    await update.message.reply_text(message, reply_markup=ReplyKeyboardRemove())
    await update.message.reply_text(t(language, "ask_comment"))
    return COMMENT


async def get_comment(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    language = _language(update, context)
    text = update.message.text.strip()
    booking = context.user_data["booking"]
    booking["comment"] = "" if text == "-" else text

    comment = booking["comment"] or "—"
    phone = booking.get("phone") or "—"
    username = _username(update)
    telegram = f"@{username}" if username else f"id:{update.effective_user.id}"
    safe_name = escape(booking["name"])
    safe_phone = escape(phone)
    safe_telegram = escape(telegram)
    safe_comment = escape(comment)
    await update.message.reply_text(
        f"{t(language, 'confirm_title')}\n"
        "━━━━━━━━━━━━━━\n"
        f"📅 {format_date_i18n(booking['date'], language, with_weekday=True)}\n"
        f"🕓 {booking['time_slot']}\n"
        f"👤 {safe_name}\n"
        f"📞 {safe_phone}\n"
        f"💌 Telegram: {safe_telegram}\n"
        f"💬 {safe_comment}",
        reply_markup=confirm_keyboard(language),
        parse_mode="HTML",
    )
    return CONFIRM


async def finish_booking(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    language = _language(update, context)
    query = update.callback_query
    await query.answer()

    if query.data == "book:cancel":
        await cancel(update, context)
        return ConversationHandler.END

    booking_data = context.user_data.get("booking")
    if not booking_data:
        await query.edit_message_text(t(language, "reservation_missing"))
        return ConversationHandler.END

    try:
        booking = submit_booking_request(
            booking_data["id"],
            update.effective_user.id,
            booking_data["name"],
            booking_data["phone"],
            booking_data.get("comment"),
        )
    except SlotUnavailableError:
        await query.edit_message_text(t(language, "reservation_expired"))
        context.user_data.pop("booking", None)
        return ConversationHandler.END

    await query.edit_message_text(
        t(
            language,
            "pending",
            date=format_date_i18n(booking["date"], language, with_weekday=True),
            time=booking["time_slot"],
        ),
        parse_mode="HTML",
    )
    await notify_admin(context, booking)
    context.user_data.pop("booking", None)
    return ConversationHandler.END


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    language = _language(update, context)
    if update.effective_user:
        cancel_user_reservation(update.effective_user.id)
    context.user_data.pop("booking", None)

    if update.callback_query:
        await update.callback_query.edit_message_text(t(language, "booking_canceled"))
    else:
        await update.message.reply_text(t(language, "booking_canceled"), reply_markup=main_menu(language))
    return ConversationHandler.END
