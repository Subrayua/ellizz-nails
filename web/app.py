"""Ellizz.Nails website and booking API."""

from __future__ import annotations

import json
import os
import re
import sqlite3
from datetime import date, datetime, time, timedelta, timezone
import re
import sqlite3
import time as _time
from contextlib import contextmanager
from html import escape
from pathlib import Path
from urllib import parse, request as urlrequest
from zoneinfo import ZoneInfo

from flask import Flask, jsonify, request, send_from_directory

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR.parent / "data" / "bookings.db"
DATABASE_PATH = Path(os.getenv("DB_PATH", DEFAULT_DB_PATH))
TIMEZONE = os.getenv("TIMEZONE", "Europe/Madrid")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
ADMIN_CHAT_ID = os.getenv("ADMIN_CHAT_ID", "")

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


@app.get("/api/health")
def health() -> tuple:
    return jsonify({"ok": True, "database": str(DATABASE_PATH)})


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

    if len(name) < 2 or not phone or service not in SERVICES:
        return jsonify({"error": "Revisa el nombre, el teléfono español y el servicio."}), 400
    try:
        target = datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        return jsonify({"error": "Fecha no válida."}), 400
    if time_slot not in slots_for_date(target) or is_past_slot(target, time_slot):
        return jsonify({"error": "Ese horario ya no está disponible."}), 400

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
                    website_user_id(phone),
                    "website",
                    name,
                    phone,
                    date_str,
                    time_slot,
                    comment,
                    now,
                    now,
                    "es",
                    "website",
                    phone,
                    service,
                    "PENDING",
                ),
            )
            booking_id = int(cursor.lastrowid)
    except sqlite3.IntegrityError:
        return jsonify({"error": "Ese horario acaba de ocuparse. Elige otro."}), 409

    notify_admin(booking_id, {**data, "phone": phone})
    return jsonify(
        {
            "success": True,
            "booking_id": booking_id,
            "message": "Solicitud enviada. Recibirás la confirmación por WhatsApp.",
        }
    )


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


@app.get("/", defaults={"path": ""})
@app.get("/<path:path>")
def serve(path: str):
    if path and (Path(app.static_folder) / path).exists():
        return send_from_directory(app.static_folder, path)
    return send_from_directory(app.static_folder, "index.html")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")))
