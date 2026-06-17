from telegram import InputMediaPhoto, Update
from telegram.ext import ContextTypes

from database import get_user_language, set_user_language
from keyboards.menus import instagram_keyboard, language_keyboard, main_menu
from locales import DEFAULT_LANGUAGE, normalize_lang, t
from services.photo_service import get_photo_list, get_photo_path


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


async def portfolio(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    language = get_language(update, context)
    images = get_photo_list()
    if not images:
        await update.message.reply_text(
            "📸 Наразі фотографій робіт немає. Загляньте пізніше!" if language == "uk"
            else "📸 No hay fotos de trabajos disponibles. ¡Vuelve más tarde!",
            reply_markup=main_menu(language),
        )
        return
    media_group = []
    for i, filename in enumerate(images):
        path = get_photo_path(filename)
        with open(path, "rb") as f:
            data = f.read()
            if i == 0:
                media_group.append(InputMediaPhoto(media=data, caption=t(language, "portfolio_caption"), parse_mode="HTML"))
            else:
                media_group.append(InputMediaPhoto(media=data))
    await update.message.reply_media_group(media=media_group)
    await update.message.reply_text(
        t(language, "choose_action"),
        reply_markup=main_menu(language),
    )
