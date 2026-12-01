"""Real account preferences, profile and connected-service management."""

from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from auth.auth_security import (get_session, generate_user_id, account_sessions,
                                revoke_account_session, SESSIONS)
from auth.database import get_user_by_email, update_user_fields

router = APIRouter(prefix="/api/v1/account", tags=["TechnoGO"])
CATALOG = [
    {"id": "search", "name": "TechnoGO Search", "icon": "search", "description": "Internet bo‘ylab ma’lumot izlash", "url": "/", "available": True},
    {"id": "maps", "name": "TechnoMaps", "icon": "map-pin", "description": "Joylar va manzillarni xaritada topish", "url": "/?q=Samarqand&cat=maps", "available": True},
    {"id": "translate", "name": "TechnoTranslate", "icon": "languages", "description": "Matnlarni boshqa tilga tarjima qilish", "url": "/?q=Salom&cat=translate", "available": True},
    {"id": "images", "name": "TechnoImages", "icon": "images", "description": "Rasmlar va vizual g‘oyalarni izlash", "url": "/?q=Samarqand&cat=images", "available": True},
    {"id": "videos", "name": "TechnoVideo", "icon": "video", "description": "Mavzular bo‘yicha videolarni topish", "url": "/?q=texnologiya&cat=videos", "available": True},
    {"id": "developers", "name": "TechnoGO Developers", "icon": "code-2", "description": "API hujjatlari va integratsiyalar", "url": "/developers", "available": True},
    {"id": "mail", "name": "TechnoMail", "icon": "mail", "description": "Pochta xizmati hali ulanmagan", "url": None, "available": False},
    {"id": "drive", "name": "TechnoDrive", "icon": "cloud", "description": "Fayl saqlash xizmati hali ulanmagan", "url": None, "available": False},
    {"id": "meeting", "name": "TechnoMeet", "icon": "video", "description": "Uchrashuv xizmati hali ulanmagan", "url": None, "available": False},
]
DEFAULT_PREFS = {"language": "uz", "region": "O‘zbekiston", "notifications": {"security": True, "updates": False, "tips": False}, "privacy": {"personalization": False}}


async def require_account(request: Request) -> dict:
    token = request.cookies.get("technogo_token")
    session = get_session(token) if token else None
    user = get_user_by_email(session["email"]) if session else None
    if not user:
        raise HTTPException(401, "Avval TechnoGO hisobingizga kiring.")
    return user


def public_profile(user: dict) -> dict:
    return {"username": user["username"], "email": user["email"],
            "display_name": user.get("display_name", user["username"]),
            "bio": user.get("bio", ""), "avatar_color": user.get("avatar_color", "blue"),
            "created_at": user.get("created_at"), "user_id": generate_user_id(user["email"])}


def persist(user: dict, fields: dict) -> dict:
    updated = update_user_fields(user["email"], fields)
    if not updated:
        raise HTTPException(500, "O‘zgarishlarni saqlab bo‘lmadi. Qayta urinib ko‘ring.")
    for session in SESSIONS.values():
        if session.get("email") == user["email"]:
            session.update(updated)
    return updated


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    display_name: str = Field(min_length=1, max_length=80)
    bio: str = Field(default="", max_length=240)
    avatar_color: Literal["blue", "orange", "purple", "cyan"] = "blue"


class NotificationPreferences(BaseModel):
    model_config = ConfigDict(extra="forbid")
    security: bool = True
    updates: bool = False
    tips: bool = False


class PrivacyPreferences(BaseModel):
    model_config = ConfigDict(extra="forbid")
    personalization: bool = False


class PreferencesUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    language: Literal["uz", "qr", "ru", "en"] = "uz"
    region: str = Field(default="O‘zbekiston", min_length=1, max_length=80)
    notifications: NotificationPreferences = Field(default_factory=NotificationPreferences)
    privacy: PrivacyPreferences = Field(default_factory=PrivacyPreferences)


class ServicesUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    services: list[str] = Field(max_length=9)


@router.get("")
async def account(request: Request, user: dict = Depends(require_account)):
    prefs = {**DEFAULT_PREFS, **user.get("preferences", {})}
    return JSONResponse({"profile": public_profile(user), "preferences": prefs,
                         "services": user.get("services", ["search", "maps", "translate"]),
                         "catalog": CATALOG,
                         "sessions": account_sessions(user["email"], request.cookies.get("technogo_token", ""))},
                        headers={"Cache-Control": "no-store"})


@router.patch("/profile")
async def update_profile(data: ProfileUpdate, user: dict = Depends(require_account)):
    return {"profile": public_profile(persist(user, data.model_dump()))}


@router.put("/preferences")
async def update_preferences(data: PreferencesUpdate, user: dict = Depends(require_account)):
    persist(user, {"preferences": data.model_dump()})
    return {"preferences": data.model_dump()}


@router.put("/services")
async def update_services(data: ServicesUpdate, user: dict = Depends(require_account)):
    available = {service["id"] for service in CATALOG if service["available"]}
    if set(data.services) - available:
        raise HTTPException(400, "Bu xizmat hozircha mavjud emas.")
    services = list(dict.fromkeys(["search", *data.services]))
    persist(user, {"services": services})
    return {"services": services}


@router.delete("/sessions/{session_id}")
async def revoke_session(session_id: str, user: dict = Depends(require_account)):
    if not revoke_account_session(user["email"], session_id):
        raise HTTPException(404, "Sessiya topilmadi.")
    return {"status": "success"}


@router.get("/export")
async def export_account(user: dict = Depends(require_account)):
    return JSONResponse({"profile": public_profile(user), "preferences": user.get("preferences", DEFAULT_PREFS),
                         "services": user.get("services", ["search", "maps", "translate"])},
                        headers={"Cache-Control": "no-store", "Content-Disposition": 'attachment; filename="technoid-data.json"'})
