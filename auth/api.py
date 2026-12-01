# auth/api.py

from fastapi import APIRouter, HTTPException, Request

# ======================================================
# 1. routes.py dan barcha tayyor routelarni import qilamiz
# ======================================================
from .routes import router as auth_routes_router

# ======================================================
# 1.1. SESSIONS ni auth_security.py dan import qilamiz
#      (Chunki u endi o'sha yerda saqlanadi)
# ======================================================
from .auth_security import get_session

# ======================================================
# 2. Asosiy router (prefix shu yerda BIR MARTA belgilanadi)
# ======================================================
router = APIRouter(
    prefix="/api/v1/auth",
    tags=["TechnoGO ID"]
)

# ======================================================
# 3. routes.py dagi barcha routelarni ulash
# ======================================================
router.include_router(auth_routes_router)


# ======================================================
# QO'SHIMCHA ENDPOINTLAR (routes.py da yo'qlari)
# ======================================================

@router.get("/status")
async def auth_status():
    """Auth modulining umumiy holati"""
    return {
        "status": "online",
        "module": "TechnoGO ID Auth",
    }


@router.get("/me")
async def get_me(request: Request):
    """Cookie (token) orqali joriy foydalanuvchini qaytarish"""
    token = request.cookies.get("technogo_token")

    user = get_session(token) if token else None
    if not user:
        raise HTTPException(
            status_code=401,
            detail="Avval tizimga kiring!",
        )

    return {
        "status": "success",
        "user": {
            "username": user["username"],
            "email": user["email"],
            "display_name": user.get("display_name", user["username"]),
        },
    }
