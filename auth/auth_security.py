# auth/auth_security.py

import hashlib
import secrets
import hmac
import time
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError, InvalidHashError
from typing import Optional

# Xotiradagi sessiyalar (Production da Redis ishlatiladi)
SESSIONS: dict[str, dict] = {}
_password_hasher = PasswordHasher()
_session_expiry: dict[str, float] = {}
_session_metadata: dict[str, dict] = {}


def hash_password(password: str, salt: Optional[str] = None) -> tuple[str, str]:
    """
    Parolni xeshlash va salt generatsiya qilish

    Returns:
        tuple: (password_hash, salt)
    """
    if salt is None:
        salt = secrets.token_hex(16)

    pwd_hash = _password_hasher.hash(password)
    return pwd_hash, salt


def verify_password(password: str, stored_hash: str, salt: str) -> bool:
    """
    Parolni tekshirish
    """
    if stored_hash.startswith('$argon2'):
        try:
            return _password_hasher.verify(stored_hash, password)
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False
    # Preserve existing accounts; migrate the old digest at the next login.
    legacy_hash = hashlib.sha256((password + salt).encode()).hexdigest()
    return hmac.compare_digest(legacy_hash, stored_hash)


def generate_token() -> str:
    """
    Xavfsiz token generatsiya qilish
    """
    return secrets.token_urlsafe(32)


def generate_api_token(email: str) -> str:
    """
    Foydalanuvchi uchun API token generatsiya qilish
    """
    return secrets.token_urlsafe(32)


def create_session(token: str, user_data: dict, *, agent: str = "", ip: str = "") -> None:
    """
    Yangi sessiya yaratish
    """
    SESSIONS[token] = user_data
    _session_expiry[token] = time.time() + 86400
    _session_metadata.setdefault(token, {"created_at": int(time.time()), "agent": agent[:300], "ip": ip[:64]})


def get_session(token: str) -> Optional[dict]:
    """
    Token bo'yicha sessiyani olish
    """
    if time.time() >= _session_expiry.get(token, 0):
        delete_session(token)
        return None
    return SESSIONS.get(token)


def delete_session(token: str) -> bool:
    """
    Sessiyani o'chirish (logout)
    """
    if token in SESSIONS:
        del SESSIONS[token]
        _session_expiry.pop(token, None)
        _session_metadata.pop(token, None)
        return True
    return False


def account_sessions(email: str, current_token: str) -> list[dict]:
    result = []
    for token in list(SESSIONS):
        user = get_session(token)
        if user and user.get("email") == email:
            result.append({"id": hashlib.sha256(token.encode()).hexdigest()[:24],
                           "current": token == current_token, **_session_metadata.get(token, {})})
    return result


def revoke_account_session(email: str, session_id: str) -> bool:
    for token, user in list(SESSIONS.items()):
        if user.get("email") == email and hashlib.sha256(token.encode()).hexdigest()[:24] == session_id:
            return delete_session(token)
    return False


def generate_user_id(email: str) -> str:
    """
    Foydalanuvchi uchun unikal ID generatsiya qilish
    """
    return f"TG-{hashlib.md5(email.encode()).hexdigest()[:8].upper()}"
