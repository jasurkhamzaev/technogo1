# auth/auth_service.py

import time
from typing import Optional
from fastapi import HTTPException, Response, Request
from security import InputValidator

from .database import (
    get_user_by_email,
    create_user,
    update_user_password,
)
from .auth_security import (
    hash_password,
    verify_password,
    generate_token,
    generate_api_token,
    create_session,
    get_session,
    delete_session,
    generate_user_id,
    SESSIONS,
)
from .auth_models import RegisterRequest, LoginRequest, SecurityUpdate

COOKIE_NAME = "technogo_token"
COOKIE_MAX_AGE = 86400  # 1 kun


async def register_user(data: RegisterRequest) -> dict:
    # Validate inputs securely
    if not InputValidator.validate_username(data.username):
        raise HTTPException(status_code=400, detail="Foydalanuvchi nomi yaroqsiz formatda! (3-50 ta harf, raqam va tag chiziq)")
        
    if not InputValidator.validate_email(data.email):
        raise HTTPException(status_code=400, detail="Email manzili yaroqsiz formatda!")
        
    if not InputValidator.validate_password_strength(data.password):
        raise HTTPException(status_code=400, detail="Parol juda oddiy! (Kamida 6 ta belgi bo'lishi, harf va raqam qatnashishi kerak)")

    existing_user = get_user_by_email(data.email)
    if existing_user:
        raise HTTPException(status_code=400, detail="Bu email allaqachon ro'yxatdan o'tgan!")

    pwd_hash, salt = hash_password(data.password)
    success = create_user(
        email=data.email,
        username=data.username,
        password_hash=pwd_hash,
        salt=salt,
        created_at=int(time.time())
    )

    if not success:
        raise HTTPException(status_code=500, detail="Ro'yxatdan o'tishda xatolik yuz berdi")

    return {
        "status": "success",
        "message": f"{data.username}, TechnoGO ID ga xush kelibsiz!"
    }


async def login_user(data: LoginRequest, response: Response, request: Request | None = None) -> dict:
    user = get_user_by_email(data.email)

    if not user:
        raise HTTPException(status_code=401, detail="Email yoki parol noto'g'ri")

    if not verify_password(data.password, user["password_hash"], user["salt"]):
        raise HTTPException(status_code=401, detail="Email yoki parol noto'g'ri")

    if not user["password_hash"].startswith('$argon2'):
        pwd_hash, salt = hash_password(data.password)
        update_user_password(data.email, pwd_hash, salt)

    token = generate_token()
    create_session(token, user, agent=request.headers.get("user-agent", "") if request else "",
                   ip=request.client.host if request and request.client else "")

    # ✅ DEBUG: Server terminaliga chiqarish

    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        secure=bool(request and request.url.scheme == 'https'),
        samesite="lax",
        max_age=COOKIE_MAX_AGE,
        path="/"
    )

    return {
        "status": "success",
        "message": "Muvaffaqiyatli kirdingiz!",
        "user": {
            "username": user["username"],
            "email": user["email"]
        }
    }


async def logout_user(request: Request, response: Response) -> dict:
    token = request.cookies.get(COOKIE_NAME)
    if token:
        delete_session(token)
    
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"status": "success", "message": "Tizimdan chiqdingiz"}


async def get_current_user(request: Request) -> dict:
    token = request.cookies.get(COOKIE_NAME)
    
    # ✅ DEBUG
    print(f"🔍 CHECK AUTH: Token present? {bool(token)}")

    if not token:
        raise HTTPException(status_code=401, detail="No token")

    user = get_session(token)
    
    # ✅ DEBUG
    print(f"🔍 SESSION FOUND? {bool(user)}")

    if not user:
        raise HTTPException(status_code=401, detail="Invalid session")

    return user


async def update_password(data: SecurityUpdate, request: Request) -> dict:
    # Validate password strength securely
    if not InputValidator.validate_password_strength(data.new_password):
        raise HTTPException(status_code=400, detail="Yangi parol juda oddiy! (Kamida 6 ta belgi bo'lishi, harf va raqam qatnashishi kerak)")

    user = await get_current_user(request)
    if not verify_password(data.current_password, user["password_hash"], user["salt"]):
        raise HTTPException(status_code=400, detail="Joriy parol noto'g'ri!")

    new_pwd_hash, new_salt = hash_password(data.new_password)
    success = update_user_password(user["email"], new_pwd_hash, new_salt)

    if not success:
        raise HTTPException(status_code=500, detail="Xatolik")

    token = request.cookies.get(COOKIE_NAME)
    for other_token, session in list(SESSIONS.items()):
        if other_token != token and session.get("email") == user["email"]:
            delete_session(other_token)
    if token:
        updated_user = get_user_by_email(user["email"])
        if updated_user:
            create_session(token, updated_user)

    return {"status": "success", "message": "Parol yangilandi!"}


async def get_user_profile(request: Request) -> dict:
    user = await get_current_user(request)
    return {
        "username": user["username"],
        "email": user["email"],
        "user_id": generate_user_id(user["email"]),
        "created_at": user.get("created_at", int(time.time())),
        "status": "active"
    }


async def get_user_services(request: Request) -> dict:
    user = await get_current_user(request)
    api_token = generate_api_token(user["email"])
    return {
        "api_token": api_token,
        "services": {
            "search_limit": "1000 so'rov / kun",
            "crawler_status": "Ulangan ✅",
            "cloud_storage": "5 GB / 10 GB"
        }
    }
