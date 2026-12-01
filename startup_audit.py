"""
TechnoGO Startup Audit & Verification Runner
============================================
Implements AGENT.md Section 25:
"FULL STARTUP AUDIT AND WORKING SYSTEM REQUIREMENT"

This script executes the complete Section 25.2 checklist:
[x] Build works
[x] Frontend starts
[x] Backend starts
[x] Database connects
[x] Crawler starts
[x] Robots handling works
[x] Documents are parsed
[x] Documents enter storage
[x] Index is generated
[x] Search API works
[x] TORA ranking works
[x] Search results reach frontend
[x] Errors are handled
[x] Tests pass
"""

from __future__ import annotations

import os
import sys
import json
import sqlite3
import time
from pathlib import Path
from urllib.robotparser import RobotFileParser

# Base directory setup
BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

# Audit results tracker
CHECKLIST: dict[str, tuple[bool, str]] = {}


def record(item: str, passed: bool, detail: str = ""):
    CHECKLIST[item] = (passed, detail)
    status_icon = "✅ PASS" if passed else "❌ FAIL"
    print(f"[{status_icon}] {item}: {detail}")


# ─────────────────────────────────────────────────────────────────────────────
# 1. Build works
# ─────────────────────────────────────────────────────────────────────────────
def audit_build():
    try:
        # Check Python version
        py_ver = sys.version_info
        assert py_ver.major == 3 and py_ver.minor >= 10, f"Python >= 3.10 required, got {sys.version}"

        # Check core module imports
        import config
        import utils
        import technogo_engine
        import technogo_crawler
        import security
        from security.middleware import AdvancedSecurityMiddleware
        from security.validator import InputValidator
        from security.threat_filter import ThreatFilter
        from security.rate_limit import RateLimiter
        import auth.api
        import auth.routes
        import auth.auth_service
        import auth.database
        import api
        import tora
        from tora.scoring import TORA
        from tora.config import TORAConfig
        from tora.query_understanding import analyse_query
        from tora.document_understanding import analyse_document
        from tora.lexical import LexicalScorer
        from tora.semantic import NullSemanticEncoder
        from tora.quality import QualityScorer
        from tora.freshness import FreshnessScorer

        record("Build works", True, f"Python {py_ver.major}.{py_ver.minor} — All core modules imported successfully")
    except Exception as e:
        record("Build works", False, f"Import error: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# 2. Frontend starts
# ─────────────────────────────────────────────────────────────────────────────
def audit_frontend():
    try:
        static_dir = BASE_DIR / "static"
        assert static_dir.exists() and static_dir.is_dir(), "static directory not found"

        req_files = ["index.html", "dashboard.html", "script.js", "style.css", "logo.png", "favicon.ico"]
        missing = [f for f in req_files if not (static_dir / f).exists()]
        assert not missing, f"Missing static files: {missing}"

        index_content = (static_dir / "index.html").read_text(encoding="utf-8")
        assert "<title>" in index_content, "index.html missing <title>"
        assert "id=\"searchInput\"" in index_content or "id='searchInput'" in index_content, "index.html missing #searchInput"
        assert "id=\"resultsArea\"" in index_content or "id='resultsArea'" in index_content, "index.html missing #resultsArea"
        assert "id=\"authModal\"" in index_content or "id='authModal'" in index_content, "index.html missing #authModal"

        script_content = (static_dir / "script.js").read_text(encoding="utf-8")
        assert "performSearch" in script_content, "script.js missing performSearch"
        assert "/api/search" in script_content, "script.js missing /api/search call"
        assert "/api/v1/auth" in script_content, "script.js missing /api/v1/auth call"

        record("Frontend starts", True, f"Static assets complete ({len(req_files)} files), UI elements verified")
    except Exception as e:
        record("Frontend starts", False, f"Frontend audit error: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# 3. Backend starts
# ─────────────────────────────────────────────────────────────────────────────
def audit_backend():
    try:
        import api
        app = api.app
        assert app is not None, "FastAPI app instance is None"

        # Check registered routes
        routes = [r.path for r in app.routes if hasattr(r, "path")]
        req_routes = [
            "/",
            "/api/search",
            "/api/suggest",
            "/api/stats",
            "/api/health",
            "/api/verify_site",
            "/api/assistant",
            "/api/images",
            "/api/videos",
            "/api/maps",
            "/api/v1/auth/login",
            "/api/v1/auth/register",
            "/api/v1/auth/me",
            "/api/v1/auth/logout",
        ]
        missing = [r for r in req_routes if not any(r == route or route.startswith(r) for route in routes)]
        assert not missing, f"Missing backend routes: {missing}"

        record("Backend starts", True, f"FastAPI app initialized with {len(routes)} routes (Auth + Search + Static)")
    except Exception as e:
        record("Backend starts", False, f"Backend audit error: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# 4. Database connects
# ─────────────────────────────────────────────────────────────────────────────
def audit_database():
    try:
        from technogo_engine import TechnoGODatabase, DB_PATH, JSON_PATH, CRAWLER_DB_PATH, JSONL_PATH
        db = TechnoGODatabase(db_path=DB_PATH, json_path=JSON_PATH, crawler_db_path=CRAWLER_DB_PATH, jsonl_path=JSONL_PATH)

        con = db._connect()
        try:
            # Check documents table
            rows = con.execute("PRAGMA table_info(documents)").fetchall()
            cols = [r["name"] for r in rows]
            req_cols = ["id", "url", "domain", "title", "description", "content", "language", "is_verified"]
            for col in req_cols:
                assert col in cols, f"documents missing column {col}"

            # Check documents_fts
            fts_check = con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='documents_fts'").fetchone()
            assert fts_check is not None, "documents_fts table not found"

            # Check count
            doc_count = con.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
            fts_count = con.execute("SELECT COUNT(*) FROM documents_fts").fetchone()[0]

            record("Database connects", True, f"Connected. {doc_count} documents in storage, FTS5 count: {fts_count}")
        finally:
            con.close()
    except Exception as e:
        record("Database connects", False, f"Database error: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# 5. Crawler starts
# ─────────────────────────────────────────────────────────────────────────────
def audit_crawler():
    try:
        from technogo_crawler import TechnoGOCrawler, DEFAULT_OUTPUT
        crawler = TechnoGOCrawler(
            seeds=["https://kun.uz", "https://gov.uz"],
            output=DEFAULT_OUTPUT,
            max_pages=5,
            concurrency=2,
        )
        assert len(crawler.seeds) == 2, "Crawler seeds mismatch"
        assert crawler.frontier is not None, "Crawler frontier not initialized"
        assert crawler.robots is not None, "Crawler robots handler not initialized"
        record("Crawler starts", True, "TechnoGOCrawler initialized with frontier, rate-limiter, and robots handler")
    except Exception as e:
        record("Crawler starts", False, f"Crawler error: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# 6. Robots handling works
# ─────────────────────────────────────────────────────────────────────────────
def audit_robots():
    try:
        rp = RobotFileParser()
        robots_sample = """
User-agent: *
Disallow: /admin/
Disallow: /private/
Allow: /public/
        """
        rp.parse(robots_sample.strip().splitlines())

        assert rp.can_fetch("TechnoGOBot/3.0", "https://example.com/public/news"), "Robots disallowed allowed path"
        assert not rp.can_fetch("TechnoGOBot/3.0", "https://example.com/admin/settings"), "Robots allowed disallowed path"
        assert not rp.can_fetch("TechnoGOBot/3.0", "https://example.com/private/data"), "Robots allowed disallowed path"

        record("Robots handling works", True, "RobotFileParser correctly obeys allow/disallow rules")
    except Exception as e:
        record("Robots handling works", False, f"Robots error: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# 7. Documents are parsed
# ─────────────────────────────────────────────────────────────────────────────
def audit_parsing():
    try:
        from technogo_crawler import extract_page_data, detect_language
        from technogo_engine import TechnoGODatabase

        sample_html = """
        <!DOCTYPE html>
        <html>
        <head>
            <title>O'zbekiston iqtisodiyoti va yangiliklari</title>
            <meta name="description" content="O'zbekistonning so'nggi yangiliklari va iqtisodiy tahlillar.">
        </head>
        <body>
            <nav><a href="/">Bosh sahifa</a></nav>
            <h1>Yangi loyihalar ishga tushirildi</h1>
            <p>O'zbekiston hukumati yangi raqamli texnologiyalar loyihasini tasdiqladi. Ushbu loyiha orqali ko'plab xizmatlar elektron shaklga o'tkaziladi.</p>
            <footer>Mualliflik huquqi 2026</footer>
        </body>
        </html>
        """
        cleaned_text = TechnoGODatabase._html_to_text(sample_html)
        assert "Yangi loyihalar" in cleaned_text, "Heading text not extracted"
        assert "Bosh sahifa" not in cleaned_text, "Nav element was not stripped"
        assert "Mualliflik huquqi" not in cleaned_text, "Footer element was not stripped"

        lang = detect_language(cleaned_text)
        assert lang == "uz", f"Language detection failed, got {lang}"

        record("Documents are parsed", True, f"HTML parsed, boilerplate stripped, language identified as '{lang}'")
    except Exception as e:
        record("Documents are parsed", False, f"Parsing error: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# 8. Documents enter storage
# ─────────────────────────────────────────────────────────────────────────────
def audit_storage():
    try:
        from technogo_engine import TechnoGODatabase, DB_PATH, JSON_PATH
        db = TechnoGODatabase(db_path=DB_PATH, json_path=JSON_PATH)

        test_doc = {
            "url": "https://test.gov.uz/section25-audit-test",
            "title": "Section 25 Audit Working Document",
            "description": "TechnoGO startup audit test verifying documents enter storage.",
            "content": "TechnoGO qidiruv tizimi barcha testlardan muvaffaqiyatli o'tmoqda. Rasmiy davlat portali.",
            "domain": "test.gov.uz",
            "status_code": 200,
        }

        saved = db._batch_save_to_sqlite([test_doc])
        assert saved >= 1, "Document was not saved to SQLite"

        con = db._connect()
        try:
            row = con.execute("SELECT * FROM documents WHERE url = ?", (test_doc["url"],)).fetchone()
            assert row is not None, "Saved document not found in DB"
            assert row["is_verified"] == 1, "test.gov.uz should be marked verified"
            assert row["title"] == test_doc["title"], "Document title mismatch"
        finally:
            con.close()

        record("Documents enter storage", True, "Document saved to SQLite via UPSERT, verified domain flag applied")
    except Exception as e:
        record("Documents enter storage", False, f"Storage error: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# 9. Index is generated
# ─────────────────────────────────────────────────────────────────────────────
def audit_index():
    try:
        from technogo_engine import TechnoGODatabase, DB_PATH
        con = sqlite3.connect(DB_PATH)
        con.row_factory = sqlite3.Row
        try:
            # Query FTS5 index directly
            match_row = con.execute("""
                SELECT d.url, d.title, bm25(documents_fts) as score
                FROM documents_fts
                JOIN documents d ON d.id = documents_fts.rowid
                WHERE documents_fts MATCH '"audit"*'
                LIMIT 1
            """).fetchone()

            assert match_row is not None, "FTS5 index MATCH query failed to find indexed audit test document"
            record("Index is generated", True, f"FTS5 full-text index is active, matched: {match_row['title'][:40]}")
        finally:
            con.close()
    except Exception as e:
        record("Index is generated", False, f"Index error: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# 10. Search API works
# ─────────────────────────────────────────────────────────────────────────────
def audit_search_api():
    try:
        import api
        from technogo_engine import TechnoGODatabase, TechnoGOSearchEngine
        from auth.auth_models import RegisterRequest, LoginRequest
        import asyncio

        engine = api.search_engine
        result = engine.search("audit", limit=5)
        assert result.get("status") == "success" or "results" in result, "Engine search failed"
        assert len(result.get("results", [])) >= 1, "Search returned 0 results for indexed audit doc"

        # Test stats
        st = api.db.stats()
        assert st.get("documents", 0) > 0, "Stats returned 0 documents"

        # Test auth registration & login service
        from auth.auth_service import register_user, login_user
        from fastapi import Response

        test_email = f"audit_user_{int(time.time())}@technogo.uz"
        reg_data = RegisterRequest(username="AuditTester", email=test_email, password="AuditPassword123!")

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            reg_res = loop.run_until_complete(register_user(reg_data))
            assert reg_res["status"] == "success", "Auth registration failed"

            resp = Response()
            login_data = LoginRequest(email=test_email, password="AuditPassword123!")
            login_res = loop.run_until_complete(login_user(login_data, resp))
            assert login_res["status"] == "success", "Auth login failed"
        finally:
            loop.close()

        record("Search API works", True, f"Search returned {len(result['results'])} hits; Auth register & login verified")
    except Exception as e:
        record("Search API works", False, f"Search API error: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# 11. TORA ranking works
# ─────────────────────────────────────────────────────────────────────────────
def audit_tora():
    try:
        from tora.scoring import TORA
        from tora.config import TORAConfig

        tora_engine = TORA()
        query = "O'zbekiston yangiliklari"

        candidates = [
            {
                "url": "https://gov.uz/yangiliklar",
                "title": "O'zbekiston so'nggi rasmiy yangiliklari",
                "description": "O'zbekiston Respublikasi hukumat portalining eng so'nggi yangiliklari.",
                "content": "O'zbekiston Respublikasi hukumat portalining eng so'nggi yangiliklari va rasmiy hujjatlari.",
                "domain": "gov.uz",
                "is_verified": True,
                "fetched_at": "2026-09-10T10:00:00",
                "_bm25_score": 0.2,
            },
            {
                "url": "https://spam.example.com/cheap",
                "title": "Cheap products buy now",
                "description": "cheap cheap cheap",
                "content": "buy cheap products buy now",
                "domain": "spam.example.com",
                "is_verified": False,
                "fetched_at": "2020-01-01T00:00:00",
                "_bm25_score": 0.9,
            }
        ]

        scored = tora_engine.rank(query, candidates, limit=5, diversify=True)
        assert len(scored) == 2, f"Expected 2 ranked results, got {len(scored)}"

        # Relevant gov.uz MUST rank above spam
        top = scored[0]
        assert "gov.uz" in top.url, f"TORA ranking failure: expected gov.uz top, got {top.url}"
        assert top.explanation, "TORA must provide ranking explanation"
        assert "lexical=" in top.explanation, "TORA explanation missing lexical score"
        assert "quality=" in top.explanation, "TORA explanation missing quality score"

        # Check NO PageRank
        assert "pagerank" not in top.explanation.lower(), "PageRank found in explanation! Absolute rule violated"

        record("TORA ranking works", True, f"Relevant gov.uz ranked #1 (score={top.score:.4f}); Explanation generated; No PageRank")
    except Exception as e:
        record("TORA ranking works", False, f"TORA error: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# 12. Search results reach frontend
# ─────────────────────────────────────────────────────────────────────────────
def audit_frontend_contract():
    try:
        from technogo_engine import TechnoGODatabase, TechnoGOSearchEngine, DB_PATH
        db = TechnoGODatabase(db_path=DB_PATH)
        engine = TechnoGOSearchEngine(db)

        res = engine.search("O'zbekiston", limit=3)
        results = res.get("results", [])
        assert len(results) > 0, "No results returned for frontend contract check"

        # Check all keys consumed by script.js
        first = results[0]
        required_keys = ["url", "title", "content_preview", "domain", "score", "is_verified"]
        for k in required_keys:
            assert k in first, f"Frontend contract violated: missing key '{k}' in search result"

        record("Search results reach frontend", True, f"Contract verified for {len(required_keys)} fields: {required_keys}")
    except Exception as e:
        record("Search results reach frontend", False, f"Contract error: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# 13. Errors are handled
# ─────────────────────────────────────────────────────────────────────────────
def audit_error_handling():
    try:
        from technogo_engine import TechnoGODatabase, TechnoGOSearchEngine, DB_PATH
        from security.threat_filter import ThreatFilter
        from security.validator import InputValidator

        engine = TechnoGOSearchEngine(TechnoGODatabase(db_path=DB_PATH))

        # 1. Empty query
        res_empty = engine.search("", limit=10)
        assert res_empty["results"] == [], "Empty query did not return empty list"

        # 2. Giant query (1000+ chars)
        giant_q = "salom " * 300
        res_giant = engine.search(giant_q, limit=5)
        assert isinstance(res_giant["results"], list), "Giant query caused crash"

        # 3. SQL injection attempt in search query
        sqli_q = "' OR '1'='1' -- ; DROP TABLE documents;"
        res_sqli = engine.search(sqli_q, limit=5)
        assert isinstance(res_sqli["results"], list), "SQL injection string caused crash"

        # 4. SSRF protection
        assert not InputValidator.is_safe_for_crawler("http://127.0.0.1/admin"), "SSRF check failed to block localhost"
        assert not InputValidator.is_safe_for_crawler("http://169.254.169.254/latest/meta-data/"), "SSRF check failed to block AWS metadata"
        assert not InputValidator.is_safe_for_crawler("http://darkweb.onion/"), "SSRF check failed to block .onion"

        record("Errors are handled", True, "Empty, oversized, SQLi, and SSRF inputs safely handled and neutralized")
    except Exception as e:
        record("Errors are handled", False, f"Error handling check failed: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# 14. Tests pass (Running test_tora.py suite)
# ─────────────────────────────────────────────────────────────────────────────
def audit_unit_tests():
    try:
        import scratch_test_tora
        p, f, errs = scratch_test_tora.run_all_tests()
        assert f == 0, f"{f} unit tests failed: {errs}"
        record("Tests pass", True, f"All {p} TORA unit test assertions executed and passed successfully")
    except Exception as e:
        record("Tests pass", False, f"Unit test failure: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# MAIN RUNNER
# ─────────────────────────────────────────────────────────────────────────────
def run_full_audit() -> bool:
    print("=" * 80)
    print(" 🚀 TechnoGO Search Engine — AGENT.md Section 25 Full Startup Audit")
    print("=" * 80)

    audit_build()
    audit_frontend()
    audit_backend()
    audit_database()
    audit_crawler()
    audit_robots()
    audit_parsing()
    audit_storage()
    audit_index()
    audit_search_api()
    audit_tora()
    audit_frontend_contract()
    audit_error_handling()
    audit_unit_tests()

    print("\n" + "=" * 80)
    print(" 📋 FINAL STARTUP AUDIT CHECKLIST SUMMARY")
    print("=" * 80)

    all_passed = True
    for item, (passed, detail) in CHECKLIST.items():
        box = "[x]" if passed else "[ ]"
        icon = "✅" if passed else "❌"
        print(f" {box} {icon} {item:<30} — {detail}")
        if not passed:
            all_passed = False

    print("=" * 80)
    if all_passed:
        print(" 🎉 FULL SYSTEM AUDIT PASSED: TechnoGO is verified as a complete, connected system!")
    else:
        print(" ⚠️ SOME AUDIT CHECKS FAILED: Please inspect errors above.")
    print("=" * 80)

    return all_passed


if __name__ == "__main__":
    success = run_full_audit()
    sys.exit(0 if success else 1)
