from telegram import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup

from config import INSTAGRAM_URL
from locales import LANGUAGES, t
from services.booking_service import format_date_i18n


def language_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton(label, callback_data=f"lang:{code}")] for code, label in LANGUAGES.items()]
    )


def main_menu(language: str = "uk") -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        [
            [t(language, "book")],
            [t(language, "prices"), t(language, "instagram"), t(language, "portfolio")],
            [t(language, "info"), t(language, "change_language")],
        ],
        resize_keyboard=True,
    )


def contact_keyboard(language: str = "uk") -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        [
            [KeyboardButton(t(language, "share_phone"), request_contact=True)],
            [t(language, "skip_phone")],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def admin_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        [
            ["🕊️ Очікують підтвердження"],
            ["📅 Сьогодні", "🌙 Завтра"],
            ["🗓️ Розклад", "📋 Підтверджені"],
            ["🚫 Заблоковані дні", "🛠️ Керування слотами"],
            ["🖼️ Фотографії", "🔄 Оновити меню"],
        ],
        resize_keyboard=True,
    )


def dates_keyboard(dates, language: str = "uk") -> InlineKeyboardMarkup:
    buttons = [
        [
            InlineKeyboardButton(
                f"🌸 {format_date_i18n(day, language, with_weekday=True)}",
                callback_data=f"book:date:{day.isoformat()}",
            )
        ]
        for day in dates
    ]
    buttons.append([InlineKeyboardButton(t(language, "back"), callback_data="book:back:start")])
    return InlineKeyboardMarkup(buttons)


def slots_keyboard(day_iso: str, slots: list[str], language: str = "uk") -> InlineKeyboardMarkup:
    buttons = [
        [InlineKeyboardButton(f"✨ {slot}", callback_data=f"book:slot:{day_iso}:{slot}")]
        for slot in slots
    ]
    buttons.append([InlineKeyboardButton(t(language, "back_dates"), callback_data="book:back:dates")])
    return InlineKeyboardMarkup(buttons)


def confirm_keyboard(language: str = "uk") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(t(language, "confirm"), callback_data="book:confirm")],
            [InlineKeyboardButton(t(language, "cancel"), callback_data="book:cancel")],
        ]
    )


def instagram_keyboard(language: str = "uk") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton(t(language, "instagram_button"), url=INSTAGRAM_URL)]])


def admin_booking_actions(booking_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✅ Підтвердити", callback_data=f"admin:confirm:{booking_id}"),
                InlineKeyboardButton("❌ Скасувати", callback_data=f"admin:cancel:{booking_id}"),
            ]
        ]
    )


def confirmed_booking_actions(booking_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("🔖 Завершити", callback_data=f"admin:complete:{booking_id}"),
                InlineKeyboardButton("❌ Скасувати", callback_data=f"admin:cancel:{booking_id}"),
            ]
        ]
    )
