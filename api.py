"""
TechnoGO API - FastAPI Server
------------------------------
Web API orqali qidiruv va boshqaruv
"""

import os
import sys
import json
import socket
import logging
from contextlib import asynccontextmanager
from html import escape
from urllib.parse import urlsplit
from pathlib import Path
from typing import Optional
from datetime import datetime

if os.name == "nt":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

from fastapi import FastAPI, Request, Query
from fastapi.staticfiles import StaticFiles
from fastapi.responses import Response, HTMLResponse, FileResponse, RedirectResponse
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
import uvicorn

# ============================================================
# PATHS
# ============================================================

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from config import DB_PATH, INDEX_JSON_PATH as JSON_PATH
from public_site import router as public_router, canonical_metadata, site_origin
STATIC_DIR = str(BASE_DIR / "static")
LOG_FILE = BASE_DIR / "search_queries.log"

# ============================================================
# ENGINE IMPORT
# ============================================================

try:
    from technogo_engine import TechnoGODatabase, TechnoGOSearchEngine
except ImportError:
    print("[!] technogo_engine.py topilmadi!")
    sys.exit(1)

# ============================================================
# UTILS FALLBACK
# ============================================================

from utils import is_safe_content, filter_search_results, is_safe_url

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app):
    db._start_auto_sync()
    live_search.start_collector()
    try:
        yield
    finally:
        await live_search.close()
        search_engine.close()
        await run_in_threadpool(db.close)

# ============================================================
# FASTAPI APP
# ============================================================

app = FastAPI(
    title="TechnoGO Search API",
    version="3.0.0",
    description="TechnoGO Local Search Engine API - Markaziy Osiyo uchun qidiruv tizimi",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in os.getenv(
        "CORS_ORIGINS", f"http://127.0.0.1:8002,http://localhost:8002,{site_origin()}"
    ).split(",") if origin.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Advanced Security Middleware (Tor, Threat filter, request limits)
from security.middleware import AdvancedSecurityMiddleware
app.add_middleware(AdvancedSecurityMiddleware)

# Auth Router (/api/v1/auth)
from auth.api import router as auth_router
app.include_router(auth_router)

from web_pages import router as pages_router
app.include_router(pages_router)
app.include_router(public_router)

from account_api import router as account_router
app.include_router(account_router)

# ============================================================
# STATIC FILES
# ============================================================

os.makedirs(STATIC_DIR, exist_ok=True)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# ============================================================
# DATABASE & SEARCH ENGINE
# ============================================================

db = TechnoGODatabase(db_path=DB_PATH, json_path=JSON_PATH, initial_sync=False, auto_sync=False)
search_engine = TechnoGOSearchEngine(db)

from realtime.service import LiveSearchService
live_search = LiveSearchService(db, search_engine)

# ============================================================
# HELPERS
# ============================================================

def log_search_query(query: str, limit: int = 20, offset: int = 0):
    try:
        if not query or not query.strip():
            return
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"{now_str} - query='{query.strip()}', limit={limit}, offset={offset}\n"
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line)
    except Exception:
        pass


def make_json_response(data: dict, status_code: int = 200) -> Response:
    content = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return Response(
        content=content,
        status_code=status_code,
        media_type="application/json; charset=utf-8"
    )


def is_port_available(port: int) -> bool:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", port))
            return True
    except OSError:
        return False


# ============================================================
# PAGES
# ============================================================

@app.get("/")
@app.get("/index.html")
async def root(request: Request):
    index_path = os.path.join(STATIC_DIR, "index.html")
    if os.path.exists(index_path):
        html = Path(index_path).read_text(encoding='utf-8')
        html = html.replace('</head>', canonical_metadata('/') + '\n</head>', 1)
        headers = {'X-Robots-Tag': 'noindex, follow'} if request.query_params else None
        return HTMLResponse(html, headers=headers)
    return HTMLResponse("<h1>TechnoGO Search Engine</h1><p>API ishga tushgan.</p>")


@app.get("/dashboard")
@app.get("/dashboard.html")
async def dashboard():
    return RedirectResponse("/account", status_code=303)


# ============================================================
# SEARCH API
# ============================================================

@app.get("/api/search")
async def search(
    q: str = Query("", max_length=500),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    format: Optional[str] = None,
    live: bool = False,
    lang: str = Query("uz", pattern="^(uz|ru|en|tr|ar|qr)$")
):
    if not q or not q.strip():
        return make_json_response({
            "status": "success",
            "query": "",
            "total": 0,
            "limit": limit,
            "offset": offset,
            "has_more": False,
            "results": []
        })

    q_clean = q.strip()
    log_search_query(q_clean, limit=limit, offset=offset)

    if not is_safe_content(q_clean):
        return make_json_response({
            "status": "success",
            "query": q_clean,
            "total": 0,
            "results": [],
            "message": "Xavfsizlik filtri: taqiqlangan so'rov."
        })

    try:
        if live:
            raw_result = await live_search.search(q_clean,limit,offset,lang)
        else:
            raw_result = await run_in_threadpool(live_search.search_local, q_clean, limit=limit, offset=offset)
            raw_result = await run_in_threadpool(live_search.store.annotate,raw_result)
        filtered = filter_search_results(raw_result.get("results", []))
        raw_result["results"] = filtered
        raw_result["status"] = "success"

        if format == "html":
            html = f"<html><head><title>{escape(q_clean)} - TechnoGO</title></head><body>"
            html += f"<h1>Natijalar: {escape(q_clean)}</h1>"
            for res in filtered:
                url = str(res.get('url', ''))
                if urlsplit(url).scheme not in {'http', 'https'}:
                    continue
                html += f"<div style='margin:15px 0'><h3><a href='{escape(url, quote=True)}'>{escape(str(res.get('title', '')))}</a></h3>"
                html += f"<p>{escape(str(res.get('content_preview', '')))}</p></div>"
            html += "</body></html>"
            return HTMLResponse(content=html)

        return make_json_response(raw_result)

    except Exception as e:
        logger.exception("Search failed")
        return make_json_response({
            "status": "error",
            "message": "Qidiruvda xatolik yuz berdi. Qayta urinib ko'ring.",
            "results": [],
            "total": 0
        }, status_code=500)


# ============================================================
# VERIFY SITE
# ============================================================

@app.get("/api/search/live")
async def live_search_endpoint(q: str = Query(...,min_length=1,max_length=500),
                               limit: int = Query(20,ge=1,le=100),
                               offset: int = Query(0,ge=0),
                               lang: str = Query("uz",pattern="^(uz|ru|en|tr|ar|qr)$")):
    try:
        return make_json_response(await live_search.search(q.strip(),limit,offset,lang))
    except Exception:
        logger.exception('Live search failed; preserving local search')
        result=await run_in_threadpool(live_search.search_local,q.strip(),limit,offset)
        result['results']=filter_search_results(result.get('results',[]))
        result['live']={'state':'unavailable','indexed':0}
        return make_json_response(result)

@app.get("/api/verify_site")
async def verify_site(url: str = ""):
    if not url:
        return make_json_response({"safe": True, "verified": False, "url": ""})

    safe = is_safe_url(url)
    is_verified = False

    try:
        con = db._connect()
        try:
            domain = url.lower().replace("https://", "").replace("http://", "").split("/")[0]
            row = con.execute(
                "SELECT is_verified FROM documents WHERE url = ? OR domain = ? LIMIT 1",
                (url, domain)
            ).fetchone()
            if row and row["is_verified"]:
                is_verified = True
            else:
                if any(domain.endswith(ext) for ext in [
                    ".gov.uz", ".edu.uz", "kun.uz", "daryo.uz",
                    "gazeta.uz", "review.uz", "qalampir.uz", "president.uz"
                ]):
                    is_verified = True
        finally:
            con.close()
    except Exception:
        pass

    return make_json_response({
        "status": "success",
        "url": url,
        "safe": safe,
        "verified": is_verified
    })


# ============================================================
# RATE
# ============================================================

class RatingRequest(BaseModel):
    url: str = Field(min_length=8, max_length=2048)
    rating: int = Field(ge=1, le=5)


@app.post("/api/rate")
def rate_site(body: RatingRequest):
    if not is_safe_url(body.url) or urlsplit(body.url).scheme not in {"http", "https"}:
        return make_json_response({"status": "error", "message": "URL yaroqsiz."}, 422)
    try:
        con = db._connect()
        try:
            with con:
                con.execute("CREATE TABLE IF NOT EXISTS ratings (id INTEGER PRIMARY KEY, url TEXT NOT NULL, rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5), created_at TEXT NOT NULL)")
                con.execute("INSERT INTO ratings(url, rating, created_at) VALUES (?, ?, ?)",
                            (body.url, body.rating, datetime.now().isoformat()))
        finally:
            con.close()
        return make_json_response({
            "status": "success",
            "message": "Rahmat! Bahoyingiz qabul qilindi.",
            "url": body.url,
            "rating": body.rating
        })
    except Exception as e:
        return make_json_response({"status": "error", "message": str(e)}, status_code=400)


# ============================================================
# ASSISTANT
# ============================================================

@app.get("/api/assistant")
def assistant(q: str = Query("O'zbekiston", max_length=500)):
    q_clean = q.strip() or "O'zbekiston"
    search_res = search_engine.search(q_clean, limit=5)
    titles = [r.get("title") for r in search_res.get("results", []) if r.get("title")]

    facts = titles[:3]

    return make_json_response({
        "status": "success",
        "query": q_clean,
        "badge": "TechnoGO manbalari",
        "summary": "Indeksdagi tegishli sahifalar sarlavhalari." if facts else "Indeksda tegishli manba topilmadi.",
        "sources": [{"title": r["title"], "url": r["url"]} for r in search_res.get("results", [])],
        "key_facts": facts,
        "suggestions": [
            f"{q_clean} haqida yangiliklar",
            f"{q_clean} rasmiy ma'lumotlari",
            f"{q_clean} rivojlanishi"
        ]
    })


# ============================================================
# IMAGES / VIDEOS / MAPS (placeholder)
# ============================================================

class TranslationRequest(BaseModel):
    text: str = Field(max_length=5000)
    source: str = Field(default="uz", pattern="^(uz|en|ru|qr)$")
    target: str = Field(default="en", pattern="^(uz|en|ru|qr)$")


@app.post("/api/translate")
async def translate(body: TranslationRequest):
    # No provider is configured: do not present the input as a translation.
    if not body.text.strip() or body.source == body.target:
        return make_json_response({"status": "success", "translated": body.text})
    return make_json_response({"status": "unavailable", "translated": None,
                               "message": "Tarjima xizmati hali ulanmagan. Hozircha matn tarjima qilinmaydi."})

@app.get("/api/images")
async def images(q: str = Query("", max_length=500)):
    return make_json_response({"status": "unavailable", "query": q, "images": [],
                               "message": "Rasm qidiruvi uchun media indeksi hali ulanmagan."})


@app.get("/api/videos")
async def videos(q: str = Query("", max_length=500)):
    return make_json_response({"status": "unavailable", "query": q, "videos": [],
                               "message": "Video qidiruvi uchun media indeksi hali ulanmagan."})


@app.get("/api/maps")
async def maps(q: str = "Toshkent"):
    locations = [
        {"title": "Toshkent", "lat": 41.2995, "lng": 69.2401, "address": "O'zbekiston"},
        {"title": "Samarqand", "lat": 39.6542, "lng": 66.9597, "address": "O'zbekiston"},
        {"title": "Buxoro", "lat": 39.7747, "lng": 64.4286, "address": "O'zbekiston"},
        {"title": "Xiva", "lat": 41.3783, "lng": 60.3639, "address": "O'zbekiston"},
    ]
    matched = [loc for loc in locations if q.strip() and q.strip().lower() == loc["title"].lower()]
    if not matched:
        return make_json_response({"status": "success", "query": q, "locations": [],
                                   "message": "Bu manzil mahalliy xarita ro'yxatida topilmadi."})
    primary = matched[0]
    return make_json_response({
        "status": "success",
        "query": q,
        "name": primary["title"],
        "lat": primary["lat"],
        "lon": primary["lng"],
        "locations": matched
    })


# ============================================================
# STATS / HEALTH / SYNC
# ============================================================

@app.get("/api/stats")
async def stats():
    try:
        st = db.stats()
        return make_json_response({
            "status": "success",
            "documents": st.get("documents", 0),
            "domains": st.get("domains", 0),
            "verified": st.get("verified", 0),
            "database_path": st.get("database_path", ""),
            "json_path": st.get("json_path", "")
        })
    except Exception as e:
        return make_json_response({"status": "error", "message": str(e)}, 500)


@app.get("/api/health")
async def health():
    try:
        st = db.stats()
        return make_json_response({
            "status": "ok",
            "service": "TechnoGO Search API",
            "version": "3.0.0",
            "documents": st.get("documents", 0)
        })
    except Exception as e:
        return make_json_response({"status": "error", "message": str(e)}, 500)


@app.post("/api/sync")
def sync(force: bool = False):
    try:
        count = db.force_sync() if force else (db._sync_from_json() + db._sync_from_jsonl() + db._sync_from_crawler_db())
        return make_json_response({
            "status": "success",
            "message": f"{count} ta hujjat sinxronlandi",
            "synced": count
        })
    except Exception as e:
        return make_json_response({"status": "error", "message": str(e)}, 500)


@app.get("/api/documents")
def get_documents(limit: int = Query(100, ge=1, le=1000), offset: int = Query(0, ge=0)):
    try:
        docs = db.get_all_documents(limit=limit, offset=offset)
        return make_json_response({
            "status": "success",
            "total": len(docs),
            "documents": docs
        })
    except Exception as e:
        return make_json_response({"status": "error", "message": str(e)}, 500)


@app.get("/api/suggest")
def suggest(q: str = Query("", max_length=500), limit: int = Query(5, ge=1, le=20)):
    if not q or not q.strip():
        return make_json_response({"status": "success", "suggestions": []})

    try:
        q_clean = q.strip().lower()
        suggestions = []
        con = db._connect()
        try:
            rows = con.execute("""
                SELECT DISTINCT title FROM documents
                WHERE title LIKE ? LIMIT ?
            """, (f"%{q_clean}%", limit * 2)).fetchall()
            for row in rows:
                title = (row[0] or "").strip()
                if title and len(title) < 80 and is_safe_content(title):
                    if title.lower() not in [s.lower() for s in suggestions]:
                        suggestions.append(title)
                if len(suggestions) >= limit:
                    break
        finally:
            con.close()
        return make_json_response({
            "status": "success",
            "query": q_clean,
            "suggestions": suggestions[:limit]
        })
    except Exception as e:
        return make_json_response({"status": "error", "message": str(e)}, 500)


# ============================================================
# MAIN
# ============================================================

def run_server():
    port = int(os.getenv("PORT", "8002"))
    while not is_port_available(port):
        port += 1

    print("=" * 70)
    print(" 🚀 TechnoGO API Server")
    print("=" * 70)
    print(f" [*] Server:  http://127.0.0.1:{port}")
    print(f" [*] Search:  http://127.0.0.1:{port}/api/search?q=test")
    print(f" [*] Stats:   http://127.0.0.1:{port}/api/stats")
    print(f" [*] Health:  http://127.0.0.1:{port}/api/health")
    print("=" * 70)

    uvicorn.run(
        app,
        host="127.0.0.1",
        port=port,
        reload=False,
        log_level="info"
    )


if __name__ == "__main__":
    run_server()
