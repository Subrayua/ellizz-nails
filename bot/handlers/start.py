from telegram import Update
from telegram.ext import ContextTypes

from database import get_user_language, set_user_language
from keyboards.menus import instagram_keyboard, language_keyboard, main_menu
from locales import DEFAULT_LANGUAGE, normalize_lang, t


def get_language(update: Update, context: ContextTypes.DEFAULT_TYPE) -> str:
    if "language" in context.user_data:
        return normalize_lang(context.user_data["language"])

    user = update.effective_user
    language = get_user_language(user.id) if user else None
    language = normalize_lang(language)
    context.user_data["language"] = language
    return language


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        t(DEFAULT_LANGUAGE, "choose_language"),
        reply_markup=language_keyboard(),
    )


async def set_language(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()

    language = normalize_lang(query.data.split(":", 1)[1])
    context.user_data["language"] = language
    set_user_language(update.effective_user.id, language)

    await query.edit_message_text(t(language, "language_saved"))
    await query.message.reply_text(
        t(language, "welcome"),
        reply_markup=main_menu(language),
        parse_mode="HTML",
    )


async def language_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    language = get_language(update, context)
    await update.message.reply_text(t(language, "choose_language"), reply_markup=language_keyboard())


async def prices(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    language = get_language(update, context)
    await update.message.reply_text(t(language, "prices_text"), reply_markup=main_menu(language), parse_mode="HTML")


async def info(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    language = get_language(update, context)
    await update.message.reply_text(t(language, "info_text"), reply_markup=main_menu(language), parse_mode="HTML")


async def instagram(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    language = get_language(update, context)
    await update.message.reply_text(
        t(language, "instagram_text"),
        reply_markup=instagram_keyboard(language),
        parse_mode="HTML",
    )
