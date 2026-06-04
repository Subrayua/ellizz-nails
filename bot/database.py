import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from config import DATABASE_PATH


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def get_db():
    Path(DATABASE_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DATABASE_PATH, timeout=20, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    try:
        yield conn
        if conn.in_transaction:
            conn.commit()
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with get_db() as conn:
        conn.execute("DROP INDEX IF EXISTS uniq_active_slot")
        conn.execute("DROP INDEX IF EXISTS uniq_user_active_booking")
        _create_bookings_table(conn)
        _migrate_bookings_schema(conn)
        conn.executescript(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS uniq_active_slot
            ON bookings(date, time_slot)
            WHERE status IN ('RESERVED', 'PENDING', 'BOOKED');

            CREATE UNIQUE INDEX IF NOT EXISTS uniq_user_active_booking
            ON bookings(user_id)
            WHERE status IN ('RESERVED', 'PENDING', 'BOOKED');

            CREATE TABLE IF NOT EXISTS blocked_days (
                date TEXT PRIMARY KEY,
                reason TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS blacklist (
                user_id INTEGER PRIMARY KEY,
                reason TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS bot_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS user_settings (
                user_id INTEGER PRIMARY KEY,
                language TEXT NOT NULL DEFAULT 'uk',
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS outbound_notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                channel TEXT NOT NULL,
                recipient TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at TEXT NOT NULL,
                sent_at TEXT,
                error TEXT
            );
            """
        )
        _ensure_column(conn, "bookings", "source", "TEXT NOT NULL DEFAULT 'telegram'")
        _ensure_column(conn, "bookings", "source_user_id", "TEXT")
        _ensure_column(conn, "bookings", "service", "TEXT")


def _create_bookings_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS bookings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            username TEXT,
            name TEXT,
            phone TEXT,
            date TEXT NOT NULL,
            time_slot TEXT NOT NULL,
            comment TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            expires_at TEXT,
            reminded_at TEXT,
            language TEXT NOT NULL DEFAULT 'uk',
            source TEXT NOT NULL DEFAULT 'telegram',
            source_user_id TEXT,
            service TEXT,
            status TEXT NOT NULL CHECK(status IN ('FREE', 'RESERVED', 'PENDING', 'BOOKED', 'CANCELED'))
        )
        """
    )


def _migrate_bookings_schema(conn: sqlite3.Connection) -> None:
    table_sql = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'bookings'"
    ).fetchone()["sql"]
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(bookings)").fetchall()}
    if "PENDING" in table_sql and "language" in columns:
        return

    conn.execute("ALTER TABLE bookings RENAME TO bookings_old")
    _create_bookings_table(conn)

    old_columns = {row["name"] for row in conn.execute("PRAGMA table_info(bookings_old)").fetchall()}
    target_columns = [
        "id",
        "user_id",
        "username",
        "name",
        "phone",
        "date",
        "time_slot",
        "comment",
        "created_at",
        "updated_at",
        "expires_at",
        "reminded_at",
        "language",
        "source",
        "source_user_id",
        "service",
        "status",
    ]
    defaults = {
        "username": "NULL",
        "name": "NULL",
        "phone": "NULL",
        "comment": "NULL",
        "expires_at": "NULL",
        "reminded_at": "NULL",
        "language": "'uk'",
        "source": "'telegram'",
        "source_user_id": "NULL",
        "service": "NULL",
    }
    select_parts = [column if column in old_columns else defaults.get(column, "NULL") for column in target_columns]
    conn.execute(
        f"""
        INSERT INTO bookings ({", ".join(target_columns)})
        SELECT {", ".join(select_parts)}
        FROM bookings_old
        """
    )
    conn.execute("DROP TABLE bookings_old")


def log_event(event_type: str, message: str, conn: sqlite3.Connection | None = None) -> None:
    params = (event_type, message, utc_now_iso())
    if conn is not None:
        conn.execute("INSERT INTO bot_logs(event_type, message, created_at) VALUES (?, ?, ?)", params)
        return

    with get_db() as own_conn:
        own_conn.execute("INSERT INTO bot_logs(event_type, message, created_at) VALUES (?, ?, ?)", params)


def get_user_language(user_id: int) -> str | None:
    with get_db() as conn:
        row = conn.execute("SELECT language FROM user_settings WHERE user_id = ?", (user_id,)).fetchone()
        return row["language"] if row else None


def set_user_language(user_id: int, language: str) -> None:
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO user_settings(user_id, language, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                language = excluded.language,
                updated_at = excluded.updated_at
            """,
            (user_id, language, utc_now_iso()),
        )


def get_setting(key: str) -> str | None:
    with get_db() as conn:
        row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None


def set_setting(key: str, value: str) -> None:
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO app_settings(key, value, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET
                value = excluded.value,
                updated_at = excluded.updated_at
            """,
            (key, value, utc_now_iso()),
        )


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in columns:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def enqueue_notification(channel: str, recipient: str, message: str) -> None:
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO outbound_notifications(channel, recipient, message, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (channel, recipient, message, utc_now_iso()),
        )
