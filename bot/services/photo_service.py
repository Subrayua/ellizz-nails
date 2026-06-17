from __future__ import annotations

import json
import os
import time
import shutil

from database import get_setting, set_setting

PHOTO_DIR = os.path.normpath(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..", "web", "static", "images"))
SETTINGS_KEY = "portfolio_images"


def _ensure_dir() -> None:
    os.makedirs(PHOTO_DIR, exist_ok=True)


def get_photo_list() -> list[str]:
    raw = get_setting(SETTINGS_KEY)
    if raw:
        return json.loads(raw)
    existing = sorted(
        f for f in os.listdir(PHOTO_DIR)
        if f.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))
    )
    if existing:
        set_setting(SETTINGS_KEY, json.dumps(existing))
        return existing
    return []


def add_photo(source_path: str) -> str | None:
    _ensure_dir()
    ext = os.path.splitext(source_path)[1] or ".jpg"
    filename = f"portfolio_{int(time.time())}{ext}"
    dest = os.path.join(PHOTO_DIR, filename)
    try:
        shutil.copy2(source_path, dest)
    except Exception:
        return None
    images = get_photo_list()
    images.append(filename)
    set_setting(SETTINGS_KEY, json.dumps(images))
    return filename


def delete_photo(index: int) -> bool:
    images = get_photo_list()
    if index < 0 or index >= len(images):
        return False
    filename = images.pop(index)
    set_setting(SETTINGS_KEY, json.dumps(images))
    filepath = os.path.join(PHOTO_DIR, filename)
    if os.path.exists(filepath):
        os.remove(filepath)
    return True


def get_photo_path(filename: str) -> str:
    return os.path.normpath(os.path.join(PHOTO_DIR, filename))
