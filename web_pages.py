"""Public information pages and session-protected developer documentation."""

from html import escape
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.openapi.docs import get_redoc_html, get_swagger_ui_html
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from auth.auth_security import get_session
from public_site import PUBLIC_PATHS, canonical_metadata

router = APIRouter(include_in_schema=False)
TEMPLATES = Path(__file__).resolve().parent / "templates"
PAGE_TITLES = {
    "about": "Biz haqimizda",
    "name": "TechnoGO nomi",
    "technology": "Texnologiya",
    "features": "Imkoniyatlar",
    "coverage": "Qamrov",
    "help": "Yordam",
    "privacy": "Maxfiylik",
    "terms": "Foydalanish shartlari",
}
PRIVATE_HEADERS = {"Cache-Control": "no-store", "Vary": "Cookie"}


def session_user(request: Request) -> dict | None:
    """Use the same server-side cookie session as TechnoGO."""
    token = request.cookies.get("technogo_token")
    return get_session(token) if token else None


def render_page(name: str, title: str, *, private: bool = False) -> HTMLResponse:
    frame = (TEMPLATES / "page.html").read_text(encoding="utf-8")
    content = (TEMPLATES / "pages" / f"{name}.html").read_text(encoding="utf-8")
    frame = frame.replace("<!-- PAGE_TITLE -->", escape(title))
    frame = frame.replace("<!-- PAGE_CONTENT -->", content)
    if not private and '/' + name in PUBLIC_PATHS:
        frame = frame.replace('</head>', canonical_metadata('/' + name) + '\n</head>', 1)
    return HTMLResponse(frame, headers=PRIVATE_HEADERS if private else None)


@router.get("/developers")
async def developers(request: Request):
    page = "developer-portal" if session_user(request) else "developer-gate"
    return render_page(page, "Dasturchilar uchun", private=True)


@router.get("/developers/docs")
async def developer_docs(request: Request):
    if not session_user(request):
        return RedirectResponse("/developers?auth=register", status_code=303, headers=PRIVATE_HEADERS)
    response = get_swagger_ui_html(
        openapi_url="/developers/openapi.json",
        title="TechnoGO — API hujjatlari",
        swagger_favicon_url="/static/favicon.ico",
    )
    response.headers.update(PRIVATE_HEADERS)
    return response


@router.get("/developers/redoc")
async def developer_redoc(request: Request):
    if not session_user(request):
        return RedirectResponse("/developers?auth=register", status_code=303, headers=PRIVATE_HEADERS)
    response = get_redoc_html(
        openapi_url="/developers/openapi.json",
        title="TechnoGO — API reference",
        redoc_favicon_url="/static/favicon.ico",
    )
    response.headers.update(PRIVATE_HEADERS)
    return response


@router.get("/openapi.json")
@router.get("/developers/openapi.json")
async def developer_schema(request: Request):
    if not session_user(request):
        return JSONResponse(
            {"detail": "API hujjatlari uchun TechnoGO bilan tizimga kiring."},
            status_code=401,
            headers=PRIVATE_HEADERS,
        )
    return JSONResponse(request.app.openapi(), headers=PRIVATE_HEADERS)


@router.get("/docs")
@router.get("/docs/oauth2-redirect")
@router.get("/redoc")
async def legacy_docs(request: Request):
    if not session_user(request):
        target = "/developers?auth=register"
    else:
        target = "/developers/redoc" if request.url.path == "/redoc" else "/developers/docs"
    return RedirectResponse(target, status_code=303, headers=PRIVATE_HEADERS)


async def information_page(request: Request):
    name = request.url.path.strip("/")
    title = PAGE_TITLES.get(name)
    if title is None:
        raise HTTPException(status_code=404)
    return render_page(name, title)


for slug in PAGE_TITLES:
    router.add_api_route(f"/{slug}", information_page, methods=["GET"], name=f"page_{slug}")


ACCOUNT_SECTIONS = {"overview", "profile", "services", "security", "privacy", "notifications", "sessions", "language", "storage"}


def render_identity(template: str, title: str) -> HTMLResponse:
    html = (TEMPLATES / template).read_text(encoding="utf-8")
    shared = (TEMPLATES / "page.html").read_text(encoding="utf-8")
    footer = '<footer' + shared.split('<footer', 1)[1].split('</footer>', 1)[0] + '</footer>'
    return HTMLResponse(html.replace("<!-- SITE_FOOTER -->", footer).replace("<!-- PAGE_TITLE -->", escape(title)), headers=PRIVATE_HEADERS)


@router.get("/login")
@router.get("/register")
async def identity_entry(request: Request):
    if session_user(request):
        target = "/developers" if request.query_params.get("next") == "/developers" else "/account"
        return RedirectResponse(target, status_code=303, headers=PRIVATE_HEADERS)
    return render_identity("auth.html", "Hisob yaratish" if request.url.path == "/register" else "Tizimga kirish")


@router.get("/account")
@router.get("/account/{section}")
async def identity_account(request: Request, section: str = "overview"):
    if section not in ACCOUNT_SECTIONS:
        raise HTTPException(404)
    if not session_user(request):
        return RedirectResponse(f"/login?next=/account/{section}", status_code=303, headers=PRIVATE_HEADERS)
    return render_identity("account.html", "TechnoGO — Mening hisobim")
