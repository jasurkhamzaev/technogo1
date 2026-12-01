# auth/database.py

import os
import json
import tempfile
from threading import RLock
from pathlib import Path

# Ma'lumotlar bazasi fayli (loyiha ildizida joylashgan)
BASE_DIR = Path(__file__).resolve().parent.parent
DB_FILE = str(BASE_DIR / "technogo_users.json")
USER_LOCK = RLock()


def load_users() -> dict:
    """
    Barcha foydalanuvchilarni JSON fayldan yuklash
    """
    if not os.path.exists(DB_FILE):
        return {}

    try:
        with open(DB_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return {}


def save_users(users: dict) -> bool:
    """
    Foydalanuvchilar ro'yxatini JSON faylga saqlash
    """
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=Path(DB_FILE).parent, delete=False) as f:
            temporary = f.name
            json.dump(users, f, indent=4, ensure_ascii=False)
        os.replace(temporary, DB_FILE)
        return True
    except IOError:
        return False


def get_user_by_email(email: str) -> dict | None:
    """
    Email bo'yicha bitta foydalanuvchini topish
    """
    users = load_users()
    return users.get(email)


def create_user(email: str, username: str, password_hash: str, salt: str, created_at: int) -> bool:
    """
    Yangi foydalanuvchini bazaga qo'shish
    """
    with USER_LOCK:
        users = load_users()
        if email in users:
            return False
        users[email] = {
            "username": username,
            "email": email,
            "password_hash": password_hash,
            "salt": salt,
            "created_at": created_at
        }
        return save_users(users)


def update_user_fields(email: str, fields: dict) -> dict | None:
    """Persist account fields without losing another account's changes."""
    with USER_LOCK:
        users = load_users()
        if email not in users:
            return None
        users[email].update(fields)
        if not save_users(users):
            return None
        return users[email]


def update_user_password(email: str, new_password_hash: str, new_salt: str) -> bool:
    """
    Foydalanuvchi parolini yangilash
    """
    return update_user_fields(email, {"password_hash": new_password_hash, "salt": new_salt}) is not None
