from __future__ import annotations

from datetime import date

LANGUAGES = {
    "uk": "🇺🇦 Українська",
    "es": "🇪🇸 Español",
}

DEFAULT_LANGUAGE = "uk"

MONTHS = {
    "uk": {
        1: "січня",
        2: "лютого",
        3: "березня",
        4: "квітня",
        5: "травня",
        6: "червня",
        7: "липня",
        8: "серпня",
        9: "вересня",
        10: "жовтня",
        11: "листопада",
        12: "грудня",
    },
    "es": {
        1: "enero",
        2: "febrero",
        3: "marzo",
        4: "abril",
        5: "mayo",
        6: "junio",
        7: "julio",
        8: "agosto",
        9: "septiembre",
        10: "octubre",
        11: "noviembre",
        12: "diciembre",
    },
}

WEEKDAYS = {
    "uk": ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Нд"],
    "es": ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"],
}

TEXTS = {
    "uk": {
        "choose_language": "💅 Вітаю у Ellizz Nails\n\nОберіть мову / Elige idioma:",
        "language_saved": "✨ Мову обрано: Українська",
        "welcome": (
            "💅 <b>Ellizz Nails</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "Дівчатка, привіт 🌸\n\n"
            "Мене звати <b>Ліза</b> — я професійно навчаюсь манікюру та шукаю моделей для відпрацювання нових технік і дизайнів.\n\n"
            "✨ <b>Чому варто записатись?</b>\n"
            "▫️ Робота від сертифікованої майстрині\n"
            "▫️ Нові професійні інструменти, стерилізація та дезінфекція\n"
            "▫️ Сучасні матеріали та дизайни\n"
            "▫️ Тепла, приємна атмосфера ☕️\n\n"
            "💖 <b>Оплата — тільки за матеріал!</b>\n\n"
            "Місце знаходиться в <b>Парлі</b> (Calle Carolina Coronado, 15).\n\n"
            "Нижче можете обрати дію 👇"
        ),
        "book": "📅 Записатись",
        "prices": "💵 Ціни",
        "instagram": "📸 Instagram",
        "portfolio": "🖼️ Роботи",
        "info": "ℹ️ Інформація",
        "change_language": "🌐 Мова",
        "prices_text": (
            "💵 <b>Прайс Ellizz Nails</b>\n"
            "━━━━━━━━━━━━━━\n"
            "💅 Манікюр (моделі) — від 15€\n"
            "✨ Нарощування нігтів — за домовленністю\n"
            "✨ Покриття гель-лаком — за домовленністю\n"
            "🎨 Дизайн — за домовленністю\n\n"
            "Точна ціна залежить від дизайну та довжини."
        ),
        "info_text": (
            "ℹ️ <b>Інформація</b>\n"
            "━━━━━━━━━━━━━━\n"
            "Бот показує тільки вільні слоти, бронює час на 2 хвилини під час оформлення "
            "і не дозволяє подвійні записи.\n\n"
            "📍 Після заявки майстер підтверджує запис у своєму меню."
        ),
        "instagram_text": "📸 <b>Instagram майстра</b>\n\nНатисніть кнопку нижче, щоб відкрити профіль.",
        "instagram_button": "📸 Відкрити Instagram",
        "portfolio_button": "🖼️ Подивитись роботи",
        "portfolio_caption": "✨ <b>Мої роботи</b>\n\nТут ви можете побачити приклад робіт, які я виконую. Кожен дизайн створюється з любов'ю та увагою до деталей 💅\n\n📅 Записатись можна через меню нижче.",
        "cooldown": "⏳ Зачекайте кілька секунд перед наступною дією.",
        "no_dates": "🌙 На найближчий тиждень вільних слотів немає. Спробуйте пізніше або напишіть майстру.",
        "choose_date": "📅 <b>Оберіть дату</b>\n\nПоказую тільки доступні дні на найближчий тиждень:",
        "date_busy": "Цей день уже зайнятий. Оберіть іншу дату:",
        "choose_slot": "📅 <b>{date}</b>\n\n🕓 Доступний час:",
        "slot_taken": "Ой, цей слот щойно зайняли. Оберіть інший час:",
        "day_taken": "Цей день уже зайнятий. Оберіть іншу дату:",
        "back": "⬅️ Назад",
        "back_dates": "⬅️ До дат",
        "active_booking": "У вас уже є активний запис. Для змін напишіть майстру.",
        "blacklisted": "Запис для цього акаунта недоступний.",
        "reserved": (
            "✨ Слот зарезервовано на <b>2 хвилини</b>.\n"
            "━━━━━━━━━━━━━━\n"
            "👤 Введіть ваше ім’я:"
        ),
        "ask_phone": (
            "📞 Можете поділитись номером через Telegram.\n\n"
            "Це необов’язково: якщо не хочете, натисніть <b>Без номера</b>."
        ),
        "share_phone": "📲 Поділитись номером",
        "skip_phone": "Без номера",
        "phone_saved": "✅ Номер отримано.",
        "phone_skipped": "Добре, оформлю без номера. Майстер побачить ваш Telegram.",
        "ask_comment": "💬 Коментар до запису. Якщо коментаря немає, напишіть -",
        "confirm_title": "🪄 <b>Підтвердіть запис</b>",
        "confirm": "✅ Підтвердити",
        "cancel": "❌ Скасувати",
        "pending": (
            "🕊️ <b>Заявку відправлено майстру</b>\n"
            "━━━━━━━━━━━━━━\n"
            "📅 {date}\n"
            "🕓 {time}\n\n"
            "Статус: <b>очікує підтвердження</b> ✨\n"
            "Коли майстер підтвердить запис, я одразу напишу вам."
        ),
        "approved": (
            "🎉 <b>Ваш запис підтверджено майстром!</b>\n"
            "━━━━━━━━━━━━━━\n"
            "📅 {date}\n"
            "🕓 {time}\n\n"
            "До зустрічі в Ellizz Nails 💅"
        ),
        "rejected": (
            "❌ <b>На жаль, майстер скасував цю заявку.</b>\n\n"
            "Спробуйте обрати інший час або напишіть майстру напряму."
        ),
        "confirmed": (
            "✅ <b>Запис підтверджено!</b>\n"
            "━━━━━━━━━━━━━━\n"
            "📅 {date}\n"
            "🕓 {time}\n\n"
            "До зустрічі в Ellizz Nails 💅"
        ),
        "reservation_missing": "Резерв не знайдено. Почніть запис заново.",
        "reservation_expired": "⏰ Резерв минув. Почніть запис заново через кнопку 📅 Записатись.",
        "booking_canceled": "❌ Запис скасовано.",
        "choose_action": "Оберіть дію в меню нижче 💅",
        "admin_will_see": "🕊️ Заявку створено. Майстер побачить її в меню підтвердження.",
        "reminder": "⏰ Нагадую про ваш запис 💅\n\n📅 {date}\n🕓 {time}\n\nЧекаю вас!",
    },
    "es": {
        "choose_language": "💅 Bienvenida a Ellizz Nails\n\nElige idioma / Оберіть мову:",
        "language_saved": "✨ Idioma seleccionado: Español",
        "welcome": (
            "💅 <b>Ellizz Nails</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "Chicas, hola 🌸\n\n"
            "Me llamo <b>Liza</b> — me estoy formando profesionalmente en manicura y busco modelos para practicar nuevas técnicas y diseños.\n\n"
            "✨ <b>¿Por qué reservar?</b>\n"
            "▫️ Trabajo de una manicurista certificada\n"
            "▫️ Instrumentos profesionales nuevos, esterilizados y desinfectados\n"
            "▫️ Materiales y diseños modernos\n"
            "▫️ Ambiente acogedor y agradable ☕️\n\n"
            "💖 <b>¡Solo pagas el material!</b>\n\n"
            "Estamos en <b>Parla</b> (Calle Carolina Coronado, 15).\n\n"
            "Elige una opción abajo 👇"
        ),
        "book": "📅 Reservar cita",
        "prices": "💵 Precios",
        "instagram": "📸 Instagram",
        "portfolio": "🖼️ Trabajos",
        "info": "ℹ️ Información",
        "change_language": "🌐 Idioma",
        "prices_text": (
            "💵 <b>Precios Ellizz Nails</b>\n"
            "━━━━━━━━━━━━━━\n"
            "💅 Manicura (modelo) — desde 15€\n"
            "✨ Extensiones de uñas — por confirmar\n"
            "✨ Esmaltado semipermanente — por confirmar\n"
            "🎨 Diseño — según el trabajo\n\n"
            "El precio final depende del diseño y la longitud."
        ),
        "info_text": (
            "ℹ️ <b>Información</b>\n"
            "━━━━━━━━━━━━━━\n"
            "El bot muestra solo horarios disponibles, reserva el hueco durante 2 minutos "
            "mientras completas tus datos y evita reservas dobles.\n\n"
            "📍 Después de enviar la solicitud, la manicurista confirma la cita en su menú."
        ),
        "instagram_text": "📸 <b>Instagram de la manicurista</b>\n\nPulsa el botón para abrir el perfil.",
        "instagram_button": "📸 Abrir Instagram",
        "portfolio_button": "🖼️ Ver trabajos",
        "portfolio_caption": "✨ <b>Nuestros trabajos</b>\n\nAquí puedes ver algunos ejemplos de nuestros trabajos. Cada diseño se crea con amor y atención al detalle 💅\n\n📅 Puedes reservar tu cita desde el menú de abajo.",
        "cooldown": "⏳ Espera unos segundos antes de la siguiente acción.",
        "no_dates": "🌙 No hay huecos libres para la próxima semana. Inténtalo más tarde o escribe a la manicurista.",
        "choose_date": "📅 <b>Elige fecha</b>\n\nSolo muestro días disponibles de la próxima semana:",
        "date_busy": "Ese día ya está completo. Elige otra fecha:",
        "choose_slot": "📅 <b>{date}</b>\n\n🕓 Horarios disponibles:",
        "slot_taken": "Ese horario acaba de ocuparse. Elige otro:",
        "day_taken": "Ese día ya está completo. Elige otra fecha:",
        "back": "⬅️ Atrás",
        "back_dates": "⬅️ Fechas",
        "active_booking": "Ya tienes una cita activa. Para cambiarla, escribe a la manicurista.",
        "blacklisted": "Las reservas no están disponibles para esta cuenta.",
        "reserved": (
            "✨ Horario reservado durante <b>2 minutos</b>.\n"
            "━━━━━━━━━━━━━━\n"
            "👤 Escribe tu nombre:"
        ),
        "ask_phone": (
            "📞 Puedes compartir tu teléfono desde Telegram.\n\n"
            "Es opcional: si prefieres no compartirlo, pulsa <b>Sin teléfono</b>."
        ),
        "share_phone": "📲 Compartir teléfono",
        "skip_phone": "Sin teléfono",
        "phone_saved": "✅ Teléfono recibido.",
        "phone_skipped": "Perfecto, enviaremos la solicitud sin teléfono. La manicurista verá tu Telegram.",
        "ask_comment": "💬 Comentario para la cita. Si no tienes comentario, escribe -",
        "confirm_title": "🪄 <b>Confirma tu cita</b>",
        "confirm": "✅ Confirmar",
        "cancel": "❌ Cancelar",
        "pending": (
            "🕊️ <b>Solicitud enviada a la manicurista</b>\n"
            "━━━━━━━━━━━━━━\n"
            "📅 {date}\n"
            "🕓 {time}\n\n"
            "Estado: <b>pendiente de confirmación</b> ✨\n"
            "Cuando la manicurista confirme la cita, te aviso aquí."
        ),
        "approved": (
            "🎉 <b>Tu cita está confirmada por la manicurista</b>\n"
            "━━━━━━━━━━━━━━\n"
            "📅 {date}\n"
            "🕓 {time}\n\n"
            "Nos vemos en Ellizz Nails 💅"
        ),
        "rejected": (
            "❌ <b>La manicurista ha cancelado esta solicitud.</b>\n\n"
            "Puedes intentar elegir otro horario o escribirle directamente."
        ),
        "confirmed": (
            "✅ <b>Cita confirmada</b>\n"
            "━━━━━━━━━━━━━━\n"
            "📅 {date}\n"
            "🕓 {time}\n\n"
            "Nos vemos en Ellizz Nails 💅"
        ),
        "reservation_missing": "No encontré la reserva. Empieza de nuevo.",
        "reservation_expired": "⏰ La reserva temporal expiró. Empieza de nuevo con 📅 Reservar cita.",
        "booking_canceled": "❌ Reserva cancelada.",
        "choose_action": "Elige una opción en el menú de abajo 💅",
        "admin_will_see": "🕊️ Solicitud creada. La manicurista la verá en el menú de confirmación.",
        "reminder": "⏰ Te recordamos tu cita 💅\n\n📅 {date}\n🕓 {time}\n\n¡Te esperamos!",
    },
}


def normalize_lang(language: str | None) -> str:
    return language if language in TEXTS else DEFAULT_LANGUAGE


def t(language: str | None, key: str, **kwargs: object) -> str:
    language = normalize_lang(language)
    text = TEXTS[language][key]
    return text.format(**kwargs) if kwargs else text


def format_date(value: str | date, language: str | None = DEFAULT_LANGUAGE, with_weekday: bool = False) -> str:
    language = normalize_lang(language)
    parsed = date.fromisoformat(value) if isinstance(value, str) else value
    base = f"{parsed.day} {MONTHS[language][parsed.month]}"
    if not with_weekday:
        return base
    return f"{WEEKDAYS[language][parsed.weekday()]}, {base}"
