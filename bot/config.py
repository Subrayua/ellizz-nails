import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def _load_env() -> None:
    env_path = BASE_DIR / ".env"
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip().lstrip("\ufeff")
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"'))


_load_env()

DATABASE_PATH = Path(os.getenv("DB_PATH", BASE_DIR / "database" / "bookings.db"))
LOG_FILE = BASE_DIR / "bot.log"

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "rommaua").lstrip("@").lower()
ADMIN_CHAT_ID = os.getenv("ADMIN_CHAT_ID")
INSTAGRAM_URL = os.getenv("INSTAGRAM_URL", "https://instagram.com/rommaua")
TIMEZONE = os.getenv("TIMEZONE", "Europe/Madrid")

RESERVE_MINUTES = 2
BOOKING_DAYS_AHEAD = 7
COOLDOWN_SECONDS = 5
REMINDER_HOURS_BEFORE = 24

WEEKDAY_SLOTS = ["16:00-18:00", "18:00-20:00"]
WEEKEND_SLOTS = ["14:00-16:00", "16:00-18:00", "18:00-20:00"]
