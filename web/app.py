"""Ellizz.Nails website and booking API."""

from __future__ import annotations

import json
import os
import re
import smtplib
import sqlite3
import ssl
from datetime import date, datetime, time, timedelta, timezone
import re
import sqlite3
import time as _time
from contextlib import contextmanager
from email.mime.text import MIMEText
from html import escape
from pathlib import Path
from urllib import parse, request as urlrequest
from zoneinfo import ZoneInfo

from flask import Flask, jsonify, redirect, request, send_from_directory

BASE_DIR = Path(__file__).resolve().parent


def _load_env() -> None:
    env_path = BASE_DIR.parent / "bot" / ".env"
    if not env_path.exists():
        env_path = BASE_DIR / ".env"
    if not env_path.exists():
        env_path = BASE_DIR.parent / ".env"
    if env_path.exists():
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip().lstrip("\ufeff")
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"'))


_load_env()

DEFAULT_DB_PATH = BASE_DIR.parent / "data" / "bookings.db"
DATABASE_PATH = Path(os.getenv("DB_PATH", DEFAULT_DB_PATH))
TIMEZONE = os.getenv("TIMEZONE", "Europe/Madrid")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
ADMIN_CHAT_ID = os.getenv("ADMIN_CHAT_ID", "")
SMTP_EMAIL = os.getenv("SMTP_EMAIL", "romanaha17@gmail.com")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
CONTACT_EMAIL = os.getenv("CONTACT_EMAIL", "romanaha17@gmail.com")

WEEKDAY_SLOTS = ["16:00-18:00", "18:00-20:00"]
WEEKEND_SLOTS = ["14:00-16:00", "16:00-18:00", "18:00-20:00"]
SERVICES = {"Manicura", "Extensiones de uñas"}

app = Flask(__name__, static_folder="static", static_url_path="")

_ratelimit_bucket: dict[str, float] = {}


def _check_ratelimit(key: str, max_per_minute: int = 10) -> bool:
    now = _time.time()
    last = _ratelimit_bucket.get(key, 0)
    if now - last < 60.0 / max_per_minute:
        return False
    _ratelimit_bucket[key] = now
    return True


@contextmanager
def get_db():
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DATABASE_PATH, timeout=20)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def madrid_now() -> datetime:
    return datetime.now(ZoneInfo(TIMEZONE))


def slots_for_date(target: date) -> list[str]:
    return WEEKEND_SLOTS if target.weekday() >= 5 else WEEKDAY_SLOTS


def is_past_slot(target: date, slot: str) -> bool:
    hour, minute = map(int, slot.split("-")[0].split(":"))
    start = datetime.combine(target, time(hour, minute), tzinfo=ZoneInfo(TIMEZONE))
    return start <= madrid_now()


def normalize_spanish_phone(value: str) -> str | None:
    digits = re.sub(r"\D", "", value or "")
    if digits.startswith("0034"):
        digits = digits[4:]
    elif digits.startswith("34") and len(digits) == 11:
        digits = digits[2:]
    if not re.fullmatch(r"[6789]\d{8}", digits):
        return None
    return f"+34{digits}"


def website_user_id(phone: str) -> int:
    return -int(phone.removeprefix("+"))


def get_admin_chat_id(conn: sqlite3.Connection) -> str:
    if ADMIN_CHAT_ID:
        return ADMIN_CHAT_ID
    try:
        row = conn.execute("SELECT value FROM app_settings WHERE key = 'admin_chat_id'").fetchone()
    except sqlite3.OperationalError:
        return ""
    return row["value"] if row else ""


def notify_admin(booking_id: int, data: dict) -> None:
    if not TELEGRAM_BOT_TOKEN:
        return
    with get_db() as conn:
        chat_id = get_admin_chat_id(conn)
    if not chat_id:
        return

    safe = {key: escape(str(value or "")) for key, value in data.items()}
    text = (
        "🌐 <b>NUEVA SOLICITUD DESDE LA WEB</b>\n"
        "━━━━━━━━━━━━━━\n"
        f"👤 Nombre: {safe['name']}\n"
        f"📞 Teléfono: {safe['phone']}\n"
        f"💅 Servicio: {safe['service']}\n"
        f"📅 Fecha: {safe['date']}\n"
        f"🕓 Hora: {safe['time_slot']}\n"
        f"💬 Comentario: {safe.get('comment') or '—'}\n"
        f"ID: {booking_id}\n\n"
        "¿Confirmar la cita?"
    )
    keyboard = {
        "inline_keyboard": [[
            {"text": "✅ Confirmar", "callback_data": f"admin:confirm:{booking_id}"},
            {"text": "❌ Cancelar", "callback_data": f"admin:cancel:{booking_id}"},
        ]]
    }
    payload = parse.urlencode(
        {"chat_id": chat_id, "text": text, "parse_mode": "HTML", "reply_markup": json.dumps(keyboard)}
    ).encode()
    try:
        urlrequest.urlopen(
            f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
            data=payload,
            timeout=5,
        ).read()
    except Exception:
        app.logger.exception("Unable to notify master in Telegram")


IMAGES_DIR = BASE_DIR / "static" / "images"


def get_photo_list() -> list[str]:
    conn = sqlite3.connect(DATABASE_PATH, timeout=5)
    try:
        row = conn.execute(
            "SELECT value FROM app_settings WHERE key = 'portfolio_images'"
        ).fetchone()
        if row:
            return json.loads(row["value"])
    except Exception:
        pass
    finally:
        conn.close()

    try:
        existing = sorted(
            f for f in os.listdir(IMAGES_DIR)
            if f.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))
        )
        return existing
    except FileNotFoundError:
        return []


@app.get("/api/health")
def health() -> tuple:
    return jsonify({"ok": True, "database": str(DATABASE_PATH)})


@app.get("/api/photos")
def photos():
    images = get_photo_list()
    return jsonify({"images": images})


@app.get("/api/slots/<date_str>")
def get_slots(date_str: str) -> tuple:
    try:
        target = datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        return jsonify({"error": "Fecha no válida"}), 400

    with get_db() as conn:
        blocked = conn.execute("SELECT reason FROM blocked_days WHERE date = ?", (date_str,)).fetchone()
        taken_rows = conn.execute(
            """
            SELECT time_slot FROM bookings
            WHERE date = ? AND status IN ('RESERVED', 'PENDING', 'BOOKED')
            """,
            (date_str,),
        ).fetchall()
    taken = {row["time_slot"] for row in taken_rows}
    return jsonify(
        {
            "date": date_str,
            "blocked": bool(blocked),
            "reason": blocked["reason"] if blocked else "",
            "slots": [
                {"time": slot, "taken": slot in taken, "past": is_past_slot(target, slot)}
                for slot in slots_for_date(target)
            ],
        }
    )


@app.post("/api/book")
def book_slot() -> tuple:
    client_ip = request.remote_addr or "unknown"
    if not _check_ratelimit(f"book:{client_ip}", 5):
        return jsonify({"error": "Demasiadas solicitudes. Espera un momento."}), 429

    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    phone = normalize_spanish_phone(str(data.get("phone", "")))
    date_str = str(data.get("date", "")).strip()
    time_slot = str(data.get("time_slot", "")).strip()
    comment = str(data.get("comment", "")).strip()
    service = str(data.get("service", "")).strip()
    lang = str(data.get("lang", "es")).strip()[:2]
    if lang not in ("es", "ua", "uk"):
        lang = "es"
    db_lang = "uk" if lang in ("ua", "uk") else "es"

    if len(name) < 2 or not phone or service not in SERVICES:
        return jsonify({"error": "Revisa el nombre, el teléfono español y el servicio."}), 400
    try:
        target = datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        return jsonify({"error": "Fecha no válida."}), 400
    if time_slot not in slots_for_date(target) or is_past_slot(target, time_slot):
        return jsonify({"error": "Ese horario ya no está disponible."}), 400

    uid = website_user_id(phone)
    now = now_iso()
    try:
        with get_db() as conn:
            if conn.execute("SELECT 1 FROM blocked_days WHERE date = ?", (date_str,)).fetchone():
                return jsonify({"error": "Ese día no está disponible."}), 409

            cursor = conn.execute(
                """
                INSERT INTO bookings(
                    user_id, username, name, phone, date, time_slot, comment,
                    created_at, updated_at, language, source, source_user_id, service, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    uid,
                    "website",
                    name,
                    phone,
                    date_str,
                    time_slot,
                    comment,
                    now,
                    now,
                    db_lang,
                    "website",
                    phone,
                    service,
                    "PENDING",
                ),
            )
            booking_id = int(cursor.lastrowid)

            # Create / update client profile
            try:
                client_row = conn.execute(
                    "SELECT id FROM clients WHERE phone = ?", (phone,)
                ).fetchone()
                if client_row:
                    conn.execute(
                        "UPDATE clients SET name = ?, updated_at = ? WHERE id = ?",
                        (name, now, client_row["id"]),
                    )
                    client_id = client_row["id"]
                else:
                    conn.execute(
                        """
                        INSERT INTO clients(phone, name, language, source, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (phone, name, db_lang, "website", now, now),
                    )
                    client_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
                conn.execute(
                    "UPDATE bookings SET client_id = ? WHERE id = ?",
                    (client_id, booking_id),
                )
            except Exception:
                app.logger.exception("Unable to create/update client profile")

            # Enqueue WhatsApp notification to client
            try:
                if lang == "es":
                    pending_msg = (
                        "🌸 *Bienvenida!* 💅\n\n"
                        "Tu solicitud ha sido enviada y está pendiente de confirmación ✨\n\n"
                        f"📅 {date_str}\n"
                        f"🕓 {time_slot}\n\n"
                        "En cuanto la maestra lo revise, te avisaré. ¡Buen día! 💜"
                    )
                else:
                    pending_msg = (
                        "🌸 *Вітаю!* 💅\n\n"
                        "Ваша заявка оформлена та очікує на підтвердження майстра ✨\n\n"
                        f"📅 {date_str}\n"
                        f"🕓 {time_slot}\n\n"
                        "Як тільки майстер перевірить — я одразу напишу вам. Гарного дня! 💜"
                    )
                conn.execute(
                    """
                    INSERT INTO outbound_notifications(channel, recipient, message, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    ("whatsapp", phone, pending_msg, now),
                )
            except Exception:
                app.logger.exception("Unable to queue WhatsApp notification")
    except sqlite3.IntegrityError:
        return jsonify({"error": "Ese horario acaba de ocuparse. Elige otro."}), 409

    notify_admin(booking_id, {**data, "phone": phone, "lang": lang})
    return jsonify(
        {
            "success": True,
            "booking_id": booking_id,
            "message": "Solicitud enviada. Recibirás la confirmación por WhatsApp.",
        }
    )


@app.post("/api/contact")
def contact_form() -> tuple:
    client_ip = request.remote_addr or "unknown"
    if not _check_ratelimit(f"contact:{client_ip}", 5):
        return jsonify({"error": "Demasiadas solicitudes. Espera un momento."}), 429

    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    phone = str(data.get("phone", "")).strip()
    email = str(data.get("email", "")).strip()
    service = str(data.get("service", "")).strip()
    msg = str(data.get("message", "")).strip()

    if not name or not phone or not msg:
        return jsonify({"error": "Nombre, teléfono y mensaje son obligatorios."}), 400

    # Send email notification (if SMTP configured)
    if SMTP_EMAIL and SMTP_PASSWORD:
        body = (
            f"Nuevo mensaje desde la web\n\n"
            f"Nombre: {name}\n"
            f"Teléfono: {phone}\n"
            f"Email: {email or '—'}\n"
            f"Servicio: {service or '—'}\n\n"
            f"Mensaje:\n{msg}\n"
        )
        m = MIMEText(body, "plain", "utf-8")
        m["Subject"] = f"✉️ Nuevo contacto de {name}"
        m["From"] = SMTP_EMAIL
        m["To"] = CONTACT_EMAIL

        try:
            ctx = ssl.create_default_context()
            with smtplib.SMTP("smtp.gmail.com", 587, timeout=15) as s:
                s.starttls(context=ctx)
                s.login(SMTP_EMAIL, SMTP_PASSWORD)
                s.send_message(m)
        except Exception:
            app.logger.exception("Failed to send contact email")

    return jsonify({"success": True, "message": "Mensaje enviado correctamente."})


@app.get("/api/available-dates")
def available_dates() -> tuple:
    start = madrid_now().date()
    with get_db() as conn:
        blocked = {
            row["date"]: row["reason"]
            for row in conn.execute("SELECT date, reason FROM blocked_days WHERE date >= ?", (start.isoformat(),))
        }
    dates = []
    for offset in range(7):
        current = start + timedelta(days=offset)
        dates.append(
            {
                "date": current.isoformat(),
                "blocked": current.isoformat() in blocked,
                "reason": blocked.get(current.isoformat(), ""),
            }
        )
    return jsonify({"dates": dates})


@app.after_request
def add_cors_headers(response) -> tuple:
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return response


@app.get("/taller/")
@app.get("/taller/<path:subpath>")
def serve_taller(subpath: str = ""):
    taller_dir = Path(app.static_folder) / "taller"
    if not subpath:
        return send_from_directory(str(taller_dir), "index.html")
    full = taller_dir / subpath
    if full.exists() and full.is_file():
        ext = full.suffix.lower()
        if ext in (".jpg", ".jpeg", ".png", ".webp"):
            return send_from_directory(str(taller_dir), subpath, max_age=0)
        return send_from_directory(str(taller_dir), subpath)
    return send_from_directory(str(taller_dir), "index.html")

@app.get("/taller")
def redirect_taller():
    return redirect("/taller/"), 301


@app.get("/roman/")
@app.get("/roman")
@app.get("/roman/<path:subpath>")
def serve_roman(subpath: str = ""):
    roman_dir = Path(app.static_folder) / "roman"
    if not subpath:
        return send_from_directory(str(roman_dir), "index.html")
    full = roman_dir / subpath
    if full.exists() and full.is_file():
        ext = full.suffix.lower()
        if ext in (".jpg", ".jpeg", ".png", ".webp"):
            return send_from_directory(str(roman_dir), subpath, max_age=0)
        return send_from_directory(str(roman_dir), subpath)
    return send_from_directory(str(roman_dir), "index.html")


@app.get("/", defaults={"path": ""})
@app.get("/<path:path>")
def serve(path: str):
    if path and (Path(app.static_folder) / path).exists():
        ext = Path(path).suffix.lower()
        if ext in (".jpg", ".jpeg", ".png", ".webp"):
            return send_from_directory(app.static_folder, path, max_age=0)
        return send_from_directory(app.static_folder, path)
    return send_from_directory(app.static_folder, "index.html")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")))
