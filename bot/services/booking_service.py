from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from sqlite3 import IntegrityError
from zoneinfo import ZoneInfo

from config import BOOKING_DAYS_AHEAD, RESERVE_MINUTES, TIMEZONE, WEEKDAY_SLOTS, WEEKEND_SLOTS
from database import get_db, log_event, utc_now_iso, update_client_stats, find_or_create_client
from locales import DEFAULT_LANGUAGE, format_date

STATUS_RESERVED = "RESERVED"
STATUS_PENDING = "PENDING"
STATUS_BOOKED = "BOOKED"
STATUS_CANCELED = "CANCELED"
ACTIVE_STATUSES = (STATUS_RESERVED, STATUS_PENDING, STATUS_BOOKED)


class BookingError(Exception):
    pass


class SlotUnavailableError(BookingError):
    pass


class BlacklistedError(BookingError):
    pass


def today() -> date:
    return datetime.now(ZoneInfo(TIMEZONE)).date()


def format_date_ua(value: str | date) -> str:
    return format_date(value, "uk")


def format_date_i18n(value: str | date, language: str | None = DEFAULT_LANGUAGE, with_weekday: bool = False) -> str:
    return format_date(value, language, with_weekday=with_weekday)


def slots_for_date(day: date) -> list[str]:
    return WEEKEND_SLOTS if day.weekday() >= 5 else WEEKDAY_SLOTS


def slot_start(day: date, time_slot: str) -> datetime:
    start_time = time_slot.split("-")[0]
    hour, minute = [int(part) for part in start_time.split(":")]
    return datetime.combine(day, time(hour, minute), tzinfo=ZoneInfo(TIMEZONE))


def is_future_slot(day: date, time_slot: str) -> bool:
    return slot_start(day, time_slot) > datetime.now(ZoneInfo(TIMEZONE))


def _expiry_iso() -> str:
    return (datetime.now(timezone.utc) + timedelta(minutes=RESERVE_MINUTES)).isoformat()


def cleanup_expired_reservations(conn=None) -> int:
    if conn is None:
        with get_db() as own_conn:
            return cleanup_expired_reservations(own_conn)

    cursor = conn.execute(
        """
        UPDATE bookings
        SET status = ?, updated_at = ?
        WHERE status = ? AND expires_at IS NOT NULL AND expires_at < ?
        """,
        (STATUS_CANCELED, utc_now_iso(), STATUS_RESERVED, utc_now_iso()),
    )
    count = cursor.rowcount
    if count:
        log_event("reserve_expired", f"Expired reservations: {count}", conn)
    return count


def is_blocked_day(day_iso: str) -> bool:
    with get_db() as conn:
        row = conn.execute("SELECT 1 FROM blocked_days WHERE date = ?", (day_iso,)).fetchone()
        return row is not None


def is_blacklisted(user_id: int) -> bool:
    with get_db() as conn:
        row = conn.execute("SELECT 1 FROM blacklist WHERE user_id = ?", (user_id,)).fetchone()
        return row is not None


def get_available_dates(days_ahead: int = BOOKING_DAYS_AHEAD) -> list[date]:
    cleanup_expired_reservations()
    available: list[date] = []
    start = today()
    for offset in range(days_ahead):
        day = start + timedelta(days=offset)
        if get_available_slots(day.isoformat()):
            available.append(day)
    return available


def get_available_slots(day_iso: str) -> list[str]:
    cleanup_expired_reservations()
    day = date.fromisoformat(day_iso)
    if is_blocked_day(day_iso):
        return []

    all_slots = [slot for slot in slots_for_date(day) if is_future_slot(day, slot)]
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT time_slot FROM bookings
            WHERE date = ? AND status IN (?, ?, ?)
            """,
            (day_iso, *ACTIVE_STATUSES),
        ).fetchall()
        busy = {row["time_slot"] for row in rows}
    return [slot for slot in all_slots if slot not in busy]


def reserve_slot(
    user_id: int,
    username: str | None,
    day_iso: str,
    time_slot: str,
    language: str = DEFAULT_LANGUAGE,
    source: str = "telegram",
    source_user_id: str | None = None,
    service: str | None = None,
) -> int:
    if is_blacklisted(user_id):
        raise BlacklistedError("User is blacklisted")

    now = utc_now_iso()
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        cleanup_expired_reservations(conn)

        day = date.fromisoformat(day_iso)
        if is_blocked_day(day_iso) or time_slot not in slots_for_date(day) or not is_future_slot(day, time_slot):
            raise SlotUnavailableError("Slot is unavailable")

        try:
            cursor = conn.execute(
                """
                INSERT INTO bookings(
                    user_id, username, date, time_slot, created_at, updated_at, expires_at,
                    language, source, source_user_id, service, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    username,
                    day_iso,
                    time_slot,
                    now,
                    now,
                    _expiry_iso(),
                    language,
                    source,
                    source_user_id or str(user_id),
                    service,
                    STATUS_RESERVED,
                ),
            )
            booking_id = int(cursor.lastrowid)
            log_event("reserve_created", f"Booking {booking_id}: {day_iso} {time_slot}", conn)
            return booking_id
        except IntegrityError as exc:
            raise SlotUnavailableError("Slot was just reserved or booked") from exc


def submit_booking_request(booking_id: int, user_id: int, name: str, phone: str | None, comment: str | None) -> dict:
    now = utc_now_iso()
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        cleanup_expired_reservations(conn)
        booking = conn.execute(
            """
            SELECT * FROM bookings
            WHERE id = ? AND user_id = ? AND status = ?
            """,
            (booking_id, user_id, STATUS_RESERVED),
        ).fetchone()
        if not booking:
            raise SlotUnavailableError("Reservation expired or canceled")
        if booking["expires_at"] and booking["expires_at"] < now:
            conn.execute(
                "UPDATE bookings SET status = ?, updated_at = ? WHERE id = ?",
                (STATUS_CANCELED, now, booking_id),
            )
            raise SlotUnavailableError("Reservation expired")

        conn.execute(
            """
            UPDATE bookings
            SET name = ?, phone = ?, comment = ?, status = ?, expires_at = NULL, updated_at = ?
            WHERE id = ?
            """,
            (name, phone or "", comment or "", STATUS_PENDING, now, booking_id),
        )
        # Link or create client profile
        if phone:
            client_id = find_or_create_client(phone, name=name, language="uk", source="telegram", conn=conn)
            conn.execute(
                "UPDATE bookings SET client_id = ? WHERE id = ?",
                (client_id, booking_id),
            )
        row = conn.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)).fetchone()
        log_event("booking_pending", f"Booking {booking_id}: {row['date']} {row['time_slot']}", conn)
        return dict(row)


def approve_booking(booking_id: int) -> dict | None:
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT * FROM bookings WHERE id = ? AND status = ?",
            (booking_id, STATUS_PENDING),
        ).fetchone()
        if not row:
            return None

        conn.execute(
            "UPDATE bookings SET status = ?, updated_at = ? WHERE id = ?",
            (STATUS_BOOKED, utc_now_iso(), booking_id),
        )
        approved = conn.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)).fetchone()
        log_event("booking_approved", f"Booking {booking_id} approved by admin", conn)
        if approved and approved["client_id"]:
            update_client_stats(approved["client_id"], conn)
        return dict(approved)


def cancel_user_reservation(user_id: int) -> None:
    with get_db() as conn:
        conn.execute(
            """
            UPDATE bookings
            SET status = ?, updated_at = ?
            WHERE user_id = ? AND status = ?
            """,
            (STATUS_CANCELED, utc_now_iso(), user_id, STATUS_RESERVED),
        )


def list_bookings(limit: int = 20) -> list[dict]:
    cleanup_expired_reservations()
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT * FROM bookings
            WHERE status = ?
            ORDER BY date ASC, time_slot ASC
            LIMIT ?
            """,
            (STATUS_BOOKED, limit),
        ).fetchall()
        return [dict(row) for row in rows]


def list_pending_bookings(limit: int = 20) -> list[dict]:
    cleanup_expired_reservations()
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT * FROM bookings
            WHERE status = ?
            ORDER BY created_at ASC
            LIMIT ?
            """,
            (STATUS_PENDING, limit),
        ).fetchall()
        return [dict(row) for row in rows]


def list_bookings_for_date(day_iso: str) -> list[dict]:
    cleanup_expired_reservations()
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT * FROM bookings
            WHERE date = ? AND status IN (?, ?)
            ORDER BY time_slot ASC
            """,
            (day_iso, STATUS_PENDING, STATUS_BOOKED),
        ).fetchall()
        return [dict(row) for row in rows]


def list_bookings_for_week() -> list[dict]:
    start = today()
    end = start + timedelta(days=7)
    cleanup_expired_reservations()
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT * FROM bookings
            WHERE date >= ? AND date < ? AND status IN (?, ?)
            ORDER BY date ASC, time_slot ASC
            """,
            (start.isoformat(), end.isoformat(), STATUS_PENDING, STATUS_BOOKED),
        ).fetchall()
        return [dict(row) for row in rows]


def list_week_schedule() -> dict[str, list[dict]]:
    start = today()
    end = start + timedelta(days=7)
    cleanup_expired_reservations()
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT * FROM bookings
            WHERE date >= ? AND date < ? AND status = ?
            ORDER BY date ASC, time_slot ASC
            """,
            (start.isoformat(), end.isoformat(), STATUS_BOOKED),
        ).fetchall()
        schedule: dict[str, list[dict]] = {}
        for row in rows:
            d = row["date"]
            if d not in schedule:
                schedule[d] = []
            schedule[d].append(dict(row))
        return schedule


def list_blocked_days() -> list[dict]:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT date, reason FROM blocked_days WHERE date >= ? ORDER BY date ASC",
            (today().isoformat(),),
        ).fetchall()
        return [dict(row) for row in rows]


def get_booking(booking_id: int) -> dict | None:
    cleanup_expired_reservations()
    with get_db() as conn:
        row = conn.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)).fetchone()
        return dict(row) if row else None


def complete_booking(booking_id: int) -> dict | None:
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM bookings WHERE id = ? AND status = ?",
            (booking_id, STATUS_BOOKED),
        ).fetchone()
        if not row:
            return None
        conn.execute(
            "UPDATE bookings SET completed_at = ?, updated_at = ? WHERE id = ?",
            (utc_now_iso(), utc_now_iso(), booking_id),
        )
        completed = conn.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)).fetchone()
        log_event("booking_completed", f"Booking {booking_id} completed", conn)
        return dict(completed)


def cancel_booking(booking_id: int) -> bool:
    with get_db() as conn:
        row = conn.execute(
            "SELECT client_id FROM bookings WHERE id = ?", (booking_id,)
        ).fetchone()
        cursor = conn.execute(
            "UPDATE bookings SET status = ?, updated_at = ? WHERE id = ? AND status IN (?, ?, ?)",
            (STATUS_CANCELED, utc_now_iso(), booking_id, STATUS_RESERVED, STATUS_PENDING, STATUS_BOOKED),
        )
        if cursor.rowcount and row and row["client_id"]:
            update_client_stats(row["client_id"], conn)
        if cursor.rowcount:
            log_event("booking_canceled", f"Booking {booking_id} canceled", conn)
        return bool(cursor.rowcount)


def block_day(day_iso: str, reason: str = "") -> None:
    date.fromisoformat(day_iso)
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            """
            INSERT INTO blocked_days(date, reason, created_at)
            VALUES (?, ?, ?)
            ON CONFLICT(date) DO UPDATE SET reason = excluded.reason
            """,
            (day_iso, reason, utc_now_iso()),
        )
        conn.execute(
            "UPDATE bookings SET status = ?, updated_at = ? WHERE date = ? AND status IN (?, ?)",
            (STATUS_CANCELED, utc_now_iso(), day_iso, STATUS_RESERVED, STATUS_PENDING),
        )
        log_event("day_blocked", f"Blocked day {day_iso}: {reason}", conn)


def free_slot(day_iso: str, time_slot: str) -> int:
    date.fromisoformat(day_iso)
    with get_db() as conn:
        cursor = conn.execute(
            """
            UPDATE bookings
            SET status = ?, updated_at = ?
            WHERE date = ? AND time_slot = ? AND status IN (?, ?, ?)
            """,
            (STATUS_CANCELED, utc_now_iso(), day_iso, time_slot, STATUS_RESERVED, STATUS_PENDING, STATUS_BOOKED),
        )
        log_event("slot_freed", f"Freed {day_iso} {time_slot}", conn)
        return cursor.rowcount


def appointment_start(row: dict) -> datetime:
    return slot_start(date.fromisoformat(row["date"]), row["time_slot"])


def due_reminders(hours_before: int) -> list[dict]:
    now = datetime.now(ZoneInfo(TIMEZONE))
    target = now + timedelta(hours=hours_before)
    rows = list_bookings(limit=200)
    due = []
    for row in rows:
        start_at = appointment_start(row)
        if now < start_at <= target and not row.get("reminded_at"):
            due.append(row)
    return due


def mark_reminded(booking_id: int) -> None:
    with get_db() as conn:
        conn.execute("UPDATE bookings SET reminded_at = ? WHERE id = ?", (utc_now_iso(), booking_id))
