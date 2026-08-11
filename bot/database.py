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
        _ensure_column(conn, "bookings", "client_id", "INTEGER")
        _ensure_column(conn, "bookings", "completed_at", "TEXT")

        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS clients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                phone TEXT NOT NULL UNIQUE,
                name TEXT,
                language TEXT DEFAULT 'uk',
                source TEXT DEFAULT 'website',
                first_visit_date TEXT,
                last_visit_date TEXT,
                total_visits INTEGER DEFAULT 0,
                total_canceled INTEGER DEFAULT 0,
                total_spent REAL DEFAULT 0,
                notes TEXT DEFAULT '',
                tags TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )

        # One-time migration of existing booking data to clients table
        migrated = migrate_bookings_to_clients()
        if migrated:
            log_event("info", f"Migrated {migrated} existing phones to clients table")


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


# ─── CLIENTS ──────────────────────────────────────────────────────────────────

def find_or_create_client(phone: str, name: str | None = None,
                          language: str = "uk", source: str = "website",
                          conn: sqlite3.Connection | None = None) -> int:
    if conn is None:
        with get_db() as own_conn:
            return find_or_create_client(phone, name, language, source, own_conn)

    row = conn.execute("SELECT id FROM clients WHERE phone = ?", (phone,)).fetchone()
    if row:
        if name:
            conn.execute(
                "UPDATE clients SET name = ?, updated_at = ? WHERE id = ?",
                (name, utc_now_iso(), row["id"]),
            )
        return row["id"]
    now = utc_now_iso()
    conn.execute(
        """
        INSERT INTO clients(phone, name, language, source, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (phone, name or "", language, source, now, now),
    )
    return conn.execute("SELECT last_insert_rowid()").fetchone()[0]


def get_client_by_phone(phone: str) -> dict | None:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM clients WHERE phone = ?", (phone,)).fetchone()
        return dict(row) if row else None


def get_client_by_id(client_id: int) -> dict | None:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM clients WHERE id = ?", (client_id,)).fetchone()
        return dict(row) if row else None


def get_client_bookings(client_id: int, limit: int = 20) -> list[dict]:
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT id, date, time_slot, service, status, created_at
            FROM bookings WHERE client_id = ?
            ORDER BY created_at DESC LIMIT ?
            """,
            (client_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]


def update_client_stats(client_id: int, conn: sqlite3.Connection | None = None) -> None:
    if conn is None:
        with get_db() as own_conn:
            return update_client_stats(client_id, own_conn)

    row = conn.execute(
        """
        SELECT
            COUNT(*) as total_visits,
            SUM(CASE WHEN status = 'BOOKED' THEN 1 ELSE 0 END) as total_booked,
            SUM(CASE WHEN status = 'CANCELED' THEN 1 ELSE 0 END) as total_canceled,
            MIN(date) as first_visit,
            MAX(date) as last_visit
        FROM bookings WHERE client_id = ?
        """,
        (client_id,),
    ).fetchone()
    if row and row["total_visits"]:
        conn.execute(
            """
            UPDATE clients SET
                total_visits = ?, total_canceled = ?,
                first_visit_date = ?, last_visit_date = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                row["total_visits"], row["total_canceled"],
                row["first_visit"], row["last_visit"],
                utc_now_iso(), client_id,
            ),
        )


def get_all_clients(limit: int = 100) -> list[dict]:
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT id, phone, name, language, source,
                   total_visits, total_canceled,
                   first_visit_date, last_visit_date, notes, tags
            FROM clients ORDER BY last_visit_date DESC LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


def migrate_bookings_to_clients() -> int:
    with get_db() as conn:
        phones = conn.execute(
            "SELECT DISTINCT phone FROM bookings WHERE phone IS NOT NULL AND phone != ''"
        ).fetchall()
        migrated = 0
        for row in phones:
            phone = row["phone"]
            booking = conn.execute(
                """
                SELECT name, language, source FROM bookings
                WHERE phone = ? ORDER BY created_at ASC LIMIT 1
                """,
                (phone,),
            ).fetchone()
            if not booking:
                continue
            now = utc_now_iso()
            conn.execute(
                """
                INSERT OR IGNORE INTO clients(phone, name, language, source, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (phone, booking["name"] or "", booking["language"] or "uk",
                 booking["source"] or "website", now, now),
            )
            migrated += 1
        # Link existing bookings to clients
        conn.execute(
            """
            UPDATE bookings SET client_id = (
                SELECT id FROM clients WHERE clients.phone = bookings.phone
            ) WHERE client_id IS NULL AND phone IS NOT NULL AND phone != ''
            """
        )
        # Recalculate stats
        for row in conn.execute("SELECT id FROM clients").fetchall():
            conn.execute(
                """
                UPDATE clients SET
                    total_visits = (SELECT COUNT(*) FROM bookings WHERE client_id = clients.id),
                    total_canceled = (SELECT COUNT(*) FROM bookings WHERE client_id = clients.id AND status = 'CANCELED'),
                    first_visit_date = (SELECT MIN(date) FROM bookings WHERE client_id = clients.id),
                    last_visit_date = (SELECT MAX(date) FROM bookings WHERE client_id = clients.id),
                    updated_at = ?
                WHERE id = ?
                """,
                (utc_now_iso(), row["id"]),
            )
        return migrated
