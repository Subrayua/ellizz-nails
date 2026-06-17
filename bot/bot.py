import logging
import os
import warnings
from logging.handlers import RotatingFileHandler

from telegram.warnings import PTBUserWarning
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ConversationHandler,
    MessageHandler,
    filters,
)

from config import LOG_FILE, REMINDER_HOURS_BEFORE
from database import init_db, log_event
from handlers import admin, booking, start
from services.booking_service import due_reminders, mark_reminded
from services.notification_service import send_due_reminders

warnings.filterwarnings("ignore", message="If 'per_message=False'.*", category=PTBUserWarning)


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[
            RotatingFileHandler(LOG_FILE, maxBytes=1_000_000, backupCount=3, encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)


async def reminders_job(context) -> None:
    for row in due_reminders(REMINDER_HOURS_BEFORE):
        try:
            await send_due_reminders(context, [row])
            mark_reminded(row["id"])
        except Exception as exc:
            logging.exception("Failed to send reminder for booking %s", row["id"])
            log_event("reminder_error", f"Booking {row['id']}: {exc}")


def build_app() -> Application:
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("Set TELEGRAM_BOT_TOKEN in .env or environment variables.")

    init_db()
    app = Application.builder().token(token).build()

    booking_conversation = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex("^(📅 Записатись|📅 Reservar cita)$"), booking.start_booking)],
        states={
            booking.CHOOSING_DATE: [
                CallbackQueryHandler(booking.choose_date, pattern="^book:(date:|back:start)")
            ],
            booking.CHOOSING_SLOT: [
                CallbackQueryHandler(booking.choose_slot, pattern="^book:(slot:|back:dates)")
            ],
            booking.NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, booking.get_name)],
            booking.PHONE: [MessageHandler(filters.CONTACT | (filters.TEXT & ~filters.COMMAND), booking.get_phone)],
            booking.COMMENT: [MessageHandler(filters.TEXT & ~filters.COMMAND, booking.get_comment)],
            booking.CONFIRM: [CallbackQueryHandler(booking.finish_booking, pattern="^book:(confirm|cancel)$")],
        },
        fallbacks=[
            CommandHandler("cancel", booking.cancel),
            CallbackQueryHandler(booking.finish_booking, pattern="^book:cancel$"),
        ],
        allow_reentry=True,
    )

    app.add_handler(CommandHandler("start", start.start))
    app.add_handler(CallbackQueryHandler(start.set_language, pattern="^lang:(uk|es)$"))
    app.add_handler(CommandHandler("master", admin.master_menu))
    app.add_handler(CommandHandler("admin", admin.master_menu))
    app.add_handler(CommandHandler("liza", admin.master_menu))
    app.add_handler(CommandHandler("pending", admin.pending))
    app.add_handler(CommandHandler("bookings", admin.bookings))
    app.add_handler(CommandHandler("blockday", admin.blockday))
    app.add_handler(CommandHandler("freeslot", admin.freeslot))
    app.add_handler(CommandHandler("adminid", admin.adminid))
    app.add_handler(CommandHandler("cliente", admin.cliente))
    app.add_handler(CommandHandler("clientes", admin.clientes))
    app.add_handler(CommandHandler("migrate", admin.migrate))
    app.add_handler(CallbackQueryHandler(admin.handle_booking_action, pattern="^admin:(confirm|cancel):\\d+$"))

    app.add_handler(booking_conversation)
    app.add_handler(CommandHandler("cancel", admin.cancel))
    app.add_handler(MessageHandler(filters.Regex("^🕊️ Очікують підтвердження$"), admin.pending))
    app.add_handler(MessageHandler(filters.Regex("^📅 Сьогодні$"), admin.today_bookings))
    app.add_handler(MessageHandler(filters.Regex("^🌙 Завтра$"), admin.tomorrow_bookings))
    app.add_handler(MessageHandler(filters.Regex("^🗓️ Тиждень$"), admin.week_bookings))
    app.add_handler(MessageHandler(filters.Regex("^📋 Підтверджені записи$"), admin.bookings))
    app.add_handler(MessageHandler(filters.Regex("^🚫 Заблоковані дні$"), admin.blocked_days))
    app.add_handler(MessageHandler(filters.Regex("^🛠️ Керування слотами$"), admin.slot_help))
    app.add_handler(MessageHandler(filters.Regex("^🔄 Оновити меню$"), admin.master_menu))
    app.add_handler(MessageHandler(filters.Regex("^🆔 Мій chat_id$"), admin.adminid))
    app.add_handler(MessageHandler(filters.Regex("^(💵 Ціни|💵 Precios)$"), start.prices))
    app.add_handler(MessageHandler(filters.Regex("^📸 Instagram$"), start.instagram))
    app.add_handler(MessageHandler(filters.Regex("^(🖼️ Роботи|🖼️ Trabajos)$"), start.portfolio))
    app.add_handler(MessageHandler(filters.Regex("^(ℹ️ Інформація|ℹ️ Información)$"), start.info))
    app.add_handler(MessageHandler(filters.Regex("^(🌐 Мова|🌐 Idioma)$"), start.language_menu))

    app.add_handler(MessageHandler(filters.Regex("^🖼️ Фотографії$"), admin.photos))
    app.add_handler(CallbackQueryHandler(admin.photo_callback, pattern="^photo:"))
    app.add_handler(MessageHandler(filters.PHOTO, admin.handle_admin_photo))

    if app.job_queue:
        app.job_queue.run_repeating(reminders_job, interval=3600, first=30)

    return app


def main() -> None:
    setup_logging()
    app = build_app()
    print("Bot is running...")
    app.run_polling(allowed_updates=None)


if __name__ == "__main__":
    main()
