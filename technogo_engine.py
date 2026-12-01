"""
TechnoGO Engine - Unified Crawler & Local Search System
-------------------------------------------------------

1. Web Crawler:
   Web-sahifalardan ma'lumotlarni yig'adi.
   robots.txt ni hurmat qiladi.

2. Search Database:
   SQLite FTS5 -> technogo_search.db

3. Crawler Database:
   technogo_crawler.db

4. JSON Index:
   technogo_index.json

5. Auto Sync:
   Crawler DB -> Search DB
   JSON       -> Search DB

6. Auto Save:
   Har bir crawler sahifasi:
       SQLite Search DB
       JSON Index
   ga saqlanadi.

7. UPSERT:
   INSERT ... ON CONFLICT(url) DO UPDATE
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import re
import shutil
import sqlite3
import threading
import time
import urllib.parse
from copy import deepcopy
from searchcore.query_cache import RankedQueryCache
from urllib.robotparser import RobotFileParser

from datetime import datetime, timezone
from time import time as unix_time
from typing import Optional, Dict, List, Any
from pathlib import Path

import aiohttp
from bs4 import BeautifulSoup
from searchcore.network import PublicTCPConnector

# TORA — TechnoGO Original Relevance Algorithm
try:
    from tora.scoring import TORA as _TORA
    _tora_engine = _TORA()
    _TORA_AVAILABLE = True
except Exception as _tora_err:
    _TORA_AVAILABLE = False
    _tora_engine = None
    print(f"[!] TORA yuklanmadi (oddiy skorlash ishlatiladi): {_tora_err}")


# =====================================================================
# 0. PATHS / CONFIG
# =====================================================================

BASE_DIR = Path(__file__).resolve().parent if "__file__" in globals() else Path.cwd()

from config import DB_PATH, CRAWLER_DB_PATH, INDEX_JSON_PATH as JSON_PATH, JSONL_PATH

FETCH_TIMEOUT = 10
DEBUG = True
AUTO_SYNC_INTERVAL = 5
CRAWLER_SYNC_INTERVAL = 5
REBUILD_FTS_AFTER_BATCH = False  # INSERT/UPDATE/DELETE triggers maintain FTS incrementally.

# Verified domenlar (bir joyda saqlanadi)
VERIFIED_DOMAINS = [
    ".gov.uz",
    ".edu.uz",
    ".gov.kz",
    ".gov.kg",
    "kun.uz",
    "daryo.uz",
    "gazeta.uz",
    "president.uz",
    "gov.uz",
    "review.uz",
    "vaqt.uz",
    "qalampir.uz",
]


# =====================================================================
# 1. HELPERS
# =====================================================================

def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_text(text: str) -> str:
    if text is None:
        return ""
    text = str(text)
    text = text.replace("\u2018", "'").replace("\u2019", "'")
    text = text.replace("\u02bb", "'").replace("\u0060", "'")
    text = text.replace("\u00a0", " ")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def normalize_query(query: str) -> str:
    q = normalize_text(query).lower()
    q = (q.replace("`", "'").replace("‘", "'").replace("’", "'")
           .replace("ʻ", "'").replace("ʼ", "'"))
    q = re.sub(r"[^0-9a-zA-Z\u0400-\u04ff\u0100-\u024f'\- ]+", " ", q)
    tokens = re.findall(
        r"[0-9a-zA-Z\u0400-\u04ff\u0100-\u024f]+(?:[-'][0-9a-zA-Z\u0400-\u04ff\u0100-\u024f]+)*",
        q
    )
    tokens = [t for t in tokens if len(t) > 1]
    if not tokens:
        return ""
    result = []
    for token in tokens[:15]:
        token = token.replace('"', "")
        if token:
            result.append(f'"{token}"*')
    return " OR ".join(result)


def build_search_tokens(query: str) -> list[str]:
    q = normalize_text(query).lower()
    q = (q.replace("`", "'").replace("‘", "'").replace("’", "'")
           .replace("ʻ", "'").replace("ʼ", "'"))
    raw_tokens = re.findall(r"[0-9a-zA-Z\u0400-\u04ff']+", q)
    tokens = set()
    for token in raw_tokens:
        clean = token.strip("'")
        if len(clean) >= 2:
            tokens.add(clean)
    return list(tokens)


def normalize_url(url: str, base: str | None = None) -> str | None:
    if not url:
        return None
    try:
        url = str(url).strip()
        if base:
            url = urllib.parse.urljoin(base, url)
        url, _ = urllib.parse.urldefrag(url)
        p = urllib.parse.urlparse(url)
        if p.scheme not in {"http", "https"} or not p.netloc:
            return None
        scheme = p.scheme.lower()
        host = p.netloc.lower()
        if host.endswith(":80") and scheme == "http":
            host = host[:-3]
        if host.endswith(":443") and scheme == "https":
            host = host[:-4]
        path = p.path or "/"
        return urllib.parse.urlunparse((scheme, host, path, "", p.query, ""))
    except Exception:
        return None


def domain_of(url: str) -> str:
    try:
        return urllib.parse.urlparse(url).netloc.lower()
    except Exception:
        return ""


def is_domain_verified(domain: str) -> bool:
    domain = domain.lower().strip()
    for v in VERIFIED_DOMAINS:
        if domain.endswith(v) or domain == v.lstrip("."):
            return True
    return False


# =====================================================================
# 2. DATABASE
# =====================================================================

class TechnoGODatabase:

    def __init__(
        self,
        db_path: str = DB_PATH,
        json_path: str = JSON_PATH,
        crawler_db_path: str = CRAWLER_DB_PATH,
        jsonl_path: str = JSONL_PATH,
        auto_sync: bool = True,
        initial_sync: bool = True,
    ):
        self.db_path = db_path
        self.json_path = json_path
        self.crawler_db_path = crawler_db_path
        self.jsonl_path = jsonl_path
        self._last_json_mtime = 0.0
        self._last_jsonl_mtime = 0.0
        self._last_crawler_db_mtime = 0.0
        self._pending_documents: list[Dict[str, Any]] = []
        self._sync_lock = threading.Lock()
        self._auto_sync_running = False
        self._sync_thread = None
        self._stop_event = threading.Event()

        self._init_db()
        if initial_sync:
            self.force_sync()
        if auto_sync:
            self._start_auto_sync()

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.db_path, timeout=30)
        con.row_factory = sqlite3.Row
        try:
            con.execute("PRAGMA journal_mode=WAL")
            con.execute("PRAGMA synchronous=NORMAL")
            con.execute("PRAGMA busy_timeout=30000")
        except Exception:
            pass
        return con

    def _init_db(self) -> None:
        con = self._connect()
        try:
            con.execute("""
                CREATE TABLE IF NOT EXISTS documents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    url TEXT NOT NULL UNIQUE,
                    url_hash TEXT NOT NULL UNIQUE,
                    domain TEXT NOT NULL,
                    title TEXT NOT NULL DEFAULT '',
                    description TEXT NOT NULL DEFAULT '',
                    content TEXT NOT NULL DEFAULT '',
                    content_hash TEXT DEFAULT '',
                    language TEXT NOT NULL DEFAULT 'uz',
                    fetched_at TEXT NOT NULL,
                    last_checked_at TEXT DEFAULT '',
                    status_code INTEGER NOT NULL DEFAULT 200,
                    is_verified INTEGER DEFAULT 0,
                    verification_type TEXT DEFAULT ''
                )
            """)
            con.execute("""
                CREATE VIRTUAL TABLE IF NOT EXISTS documents_fts
                USING fts5(
                    title, description, content,
                    content='documents', content_rowid='id',
                    tokenize='unicode61 remove_diacritics 0'
                )
            """)
            con.execute("""
                CREATE TRIGGER IF NOT EXISTS documents_ai AFTER INSERT ON documents
                BEGIN
                    INSERT INTO documents_fts(rowid, title, description, content)
                    VALUES(new.id, new.title, new.description, new.content);
                END
            """)

            con.execute("""
                CREATE TRIGGER IF NOT EXISTS documents_ad AFTER DELETE ON documents
                BEGIN
                    INSERT INTO documents_fts(documents_fts, rowid, title, description, content)
                        VALUES('delete', old.id, old.title, old.description, old.content);
                END
            """)
            con.execute("""
                CREATE TRIGGER IF NOT EXISTS documents_au AFTER UPDATE ON documents BEGIN
                    INSERT INTO documents_fts(documents_fts, rowid, title, description, content)
                    VALUES('delete', old.id, old.title, old.description, old.content);
                    INSERT INTO documents_fts(rowid, title, description, content)
                    VALUES(new.id, new.title, new.description, new.content);
                END
            """)
            con.execute("CREATE INDEX IF NOT EXISTS idx_documents_domain ON documents(domain)")
            con.execute("CREATE INDEX IF NOT EXISTS idx_documents_fetched ON documents(fetched_at)")
            con.execute("CREATE INDEX IF NOT EXISTS idx_documents_verified ON documents(is_verified)")
            con.commit()
            self._ensure_fts_consistency(con)
        finally:
            con.close()

    def _ensure_fts_consistency(self, con: sqlite3.Connection) -> None:
        try:
            # COUNT(*) on an external-content FTS table reads documents, so it
            # cannot detect missing postings. rank=1 checks the actual index.
            con.execute("INSERT INTO documents_fts(documents_fts, rank) VALUES('integrity-check', 1)")
            con.commit()
        except sqlite3.DatabaseError:
            con.rollback()
            con.execute("INSERT INTO documents_fts(documents_fts) VALUES('rebuild')")
            con.commit()

    def _get_table_columns(self, con: sqlite3.Connection, table_name: str) -> list[str]:
        try:
            rows = con.execute(f'PRAGMA table_info("{table_name}")').fetchall()
            return [row["name"] for row in rows]
        except Exception:
            return []

    @staticmethod
    def _find_column(columns: list[str], candidates: list[str]) -> str | None:
        lookup = {c.lower(): c for c in columns}
        for candidate in candidates:
            found = lookup.get(candidate.lower())
            if found:
                return found
        return None

    def _discover_crawler_tables(self, con: sqlite3.Connection) -> list[dict]:
        result = []
        rows = con.execute("""
            SELECT name FROM sqlite_master
            WHERE type='table' AND name NOT LIKE 'sqlite_%'
            ORDER BY name
        """).fetchall()
        for row in rows:
            table_name = row["name"]
            columns = self._get_table_columns(con, table_name)
            if not columns:
                continue
            url_col = self._find_column(columns, ["url", "source_url", "canonical_url", "page_url", "link"])
            if not url_col:
                continue
            title_col = self._find_column(columns, ["title", "page_title", "name"])
            description_col = self._find_column(columns, ["description", "meta_description", "desc", "summary"])
            content_col = self._find_column(columns, ["content", "text", "body", "page_content", "clean_text", "text_content"])
            html_col = self._find_column(columns, ["html", "html_content", "source"])
            domain_col = self._find_column(columns, ["domain", "host", "hostname"])
            status_col = self._find_column(columns, ["status_code", "http_status", "status"])
            fetched_col = self._find_column(columns, ["fetched_at", "crawled_at", "created_at", "updated_at", "timestamp"])
            result.append({
                "table": table_name, "columns": columns,
                "url": url_col, "title": title_col, "description": description_col,
                "content": content_col, "html": html_col, "domain": domain_col,
                "status": status_col, "fetched": fetched_col
            })
        return result

    @staticmethod
    def _html_to_text(html: str) -> str:
        if not html:
            return ""
        try:
            try:
                soup = BeautifulSoup(html, "lxml")
            except Exception:
                soup = BeautifulSoup(html, "html.parser")
            for element in soup(["script", "style", "nav", "footer", "iframe", "header", "aside", "form", "noscript"]):
                element.decompose()
            return normalize_text(soup.get_text(" ", strip=True))
        except Exception:
            return normalize_text(html)

    def _batch_save_to_sqlite(self, documents: List[Dict[str, Any]]) -> int:
        if not documents:
            return 0
        con = self._connect()
        saved = 0
        try:
            with con:
                for data in documents:
                    try:
                        raw_url = str(data.get("url", "") or "").strip()
                        if not raw_url:
                            continue
                        norm_url = normalize_url(raw_url) or raw_url
                        domain = normalize_text(str(data.get("domain", "") or ""))
                        if not domain:
                            domain = domain_of(norm_url)
                        title = normalize_text(str(data.get("title", "") or ""))[:1000]
                        description = normalize_text(str(data.get("description", "") or ""))[:3000]
                        content = str(data.get("content", "") or data.get("text", "") or "")
                        if not content:
                            content = description or title
                        content_clean = normalize_text(content)[:120000]
                        url_hash = hashlib.sha256(norm_url.encode("utf-8")).hexdigest()
                        content_hash = hashlib.sha256(content_clean.encode("utf-8")).hexdigest()

                        # VERIFIED — bir xil logika
                        is_verified = 1 if is_domain_verified(domain) else 0

                        try:
                            status_code = int(data.get("status_code", 200) or 200)
                        except Exception:
                            status_code = 200
                        fetched_at = normalize_text(str(data.get("fetched_at", "") or ""))
                        if not fetched_at:
                            fetched_at = now_iso()

                        con.execute("""
                            INSERT INTO documents (
                                url, url_hash, domain, title, description, content,
                                content_hash, language, fetched_at, last_checked_at,
                                status_code, is_verified
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'uz', ?, ?, ?, ?)
                            ON CONFLICT(url) DO UPDATE SET
                                url_hash = excluded.url_hash,
                                domain = excluded.domain,
                                title = excluded.title,
                                description = excluded.description,
                                content = excluded.content,
                                content_hash = excluded.content_hash,
                                fetched_at = excluded.fetched_at,
                                last_checked_at = excluded.last_checked_at,
                                status_code = excluded.status_code,
                                is_verified = MAX(documents.is_verified, excluded.is_verified)
                            WHERE documents.content_hash != excluded.content_hash
                               OR documents.title != excluded.title
                               OR documents.description != excluded.description
                               OR documents.status_code != excluded.status_code
                               OR documents.fetched_at != excluded.fetched_at
                        """, (
                            norm_url, url_hash, domain, title, description,
                            content_clean, content_hash, fetched_at, now_iso(),
                            status_code, is_verified
                        ))
                        saved += 1
                    except Exception as e:
                        print(f"[!] Document save error: {e}")

                if REBUILD_FTS_AFTER_BATCH:
                    try:
                        con.execute("INSERT INTO documents_fts(documents_fts) VALUES('rebuild')")
                    except Exception as e:
                        print(f"[!] FTS rebuild error: {e}")
        finally:
            con.close()
        if saved:
            print(f"[✓] {saved} ta hujjat Search DB ga yozildi.")
        return saved

    def _sync_from_json(self, force: bool = False) -> int:
        if not os.path.exists(self.json_path):
            return 0
        try:
            mtime = os.path.getmtime(self.json_path)
            if not force and mtime <= self._last_json_mtime:
                return 0
            with open(self.json_path, "r", encoding="utf-8") as f:
                items = json.load(f)
            if not isinstance(items, list):
                self._last_json_mtime = mtime
                return 0
            saved = self._batch_save_to_sqlite(items)
            self._last_json_mtime = mtime
            if saved:
                print(f"[✓] JSON -> Search DB: {saved} ta hujjat.")
            return saved
        except Exception as e:
            print(f"[!] JSON sync xatosi: {e}")
            return 0

    def _sync_from_jsonl(self, force: bool = False) -> int:
        if not os.path.exists(self.jsonl_path):
            return 0
        try:
            mtime = os.path.getmtime(self.jsonl_path)
            if not force and mtime <= self._last_jsonl_mtime:
                return 0
            items = []
            with open(self.jsonl_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        try:
                            item = json.loads(line)
                            if isinstance(item, dict) and item.get("url"):
                                items.append(item)
                        except Exception:
                            continue
            if not items:
                self._last_jsonl_mtime = mtime
                return 0
            saved = self._batch_save_to_sqlite(items)
            self._last_jsonl_mtime = mtime
            if saved:
                print(f"[✓] JSONL -> Search DB: {saved} ta hujjat.")
            return saved
        except Exception as e:
            print(f"[!] JSONL sync xatosi: {e}")
            return 0

    def _sync_from_crawler_db(self, force: bool = False) -> int:
        if not os.path.exists(self.crawler_db_path):
            return 0
        try:
            mtime = os.path.getmtime(self.crawler_db_path)
            if not force and mtime <= self._last_crawler_db_mtime:
                return 0
            print(f"[*] Crawler DB sync: {self.crawler_db_path}")
            crawler_con = sqlite3.connect(self.crawler_db_path, timeout=30)
            crawler_con.row_factory = sqlite3.Row
            total_saved = 0
            try:
                tables = self._discover_crawler_tables(crawler_con)
                if not tables:
                    print("[!] Crawler DB'da URL saqlaydigan jadval topilmadi.")
                    self._last_crawler_db_mtime = mtime
                    return 0
                for info in tables:
                    table = info["table"]
                    url_col = info["url"]
                    title_col = info["title"]
                    description_col = info["description"]
                    content_col = info["content"]
                    html_col = info["html"]
                    domain_col = info["domain"]
                    status_col = info["status"]
                    fetched_col = info["fetched"]

                    select_parts = [f'"{url_col}" AS crawler_url']
                    select_parts.append(f'"{title_col}" AS crawler_title' if title_col else "'' AS crawler_title")
                    select_parts.append(f'"{description_col}" AS crawler_description' if description_col else "'' AS crawler_description")
                    select_parts.append(f'"{content_col}" AS crawler_content' if content_col else "'' AS crawler_content")
                    select_parts.append(f'"{html_col}" AS crawler_html' if html_col else "'' AS crawler_html")
                    select_parts.append(f'"{domain_col}" AS crawler_domain' if domain_col else "'' AS crawler_domain")
                    select_parts.append(f'"{status_col}" AS crawler_status' if status_col else "200 AS crawler_status")
                    select_parts.append(f'"{fetched_col}" AS crawler_fetched' if fetched_col else "'' AS crawler_fetched")

                    sql = f"""
                        SELECT {", ".join(select_parts)}
                        FROM "{table}"
                        WHERE "{url_col}" IS NOT NULL AND TRIM("{url_col}") != ''
                    """
                    try:
                        rows = crawler_con.execute(sql).fetchall()
                    except Exception as e:
                        print(f"[!] Table sync error {table}: {e}")
                        continue

                    print(f"[*] {table}: {len(rows)} ta yozuv.")
                    documents = []
                    for row in rows:
                        url = normalize_url(str(row["crawler_url"] or ""))
                        if not url:
                            continue
                        title = normalize_text(str(row["crawler_title"] or ""))
                        description = normalize_text(str(row["crawler_description"] or ""))
                        content = normalize_text(str(row["crawler_content"] or ""))
                        if not content:
                            html = str(row["crawler_html"] or "")
                            if html:
                                content = self._html_to_text(html)
                        if not content:
                            content = description or title
                        domain = normalize_text(str(row["crawler_domain"] or ""))
                        if not domain:
                            domain = domain_of(url)
                        try:
                            status_code = int(row["crawler_status"] or 200)
                        except Exception:
                            status_code = 200
                        fetched_at = normalize_text(str(row["crawler_fetched"] or ""))
                        if not fetched_at:
                            fetched_at = now_iso()
                        documents.append({
                            "url": url, "title": title, "description": description,
                            "content": content, "domain": domain,
                            "status_code": status_code, "fetched_at": fetched_at
                        })
                    if documents:
                        total_saved += self._batch_save_to_sqlite(documents)
                self._last_crawler_db_mtime = mtime
                if total_saved:
                    print(f"[✓] Crawler DB -> Search DB: {total_saved} ta.")
                return total_saved
            finally:
                crawler_con.close()
        except sqlite3.DatabaseError as e:
            print(f"[!] Crawler SQLite error: {e}")
            return 0
        except Exception as e:
            print(f"[!] Crawler DB sync error: {e}")
            return 0

    def _start_auto_sync(self):
        if self._auto_sync_running:
            return
        self._auto_sync_running = True

        def worker():
            while self._auto_sync_running:
                try:
                    docs = []
                    with self._sync_lock:
                        if self._pending_documents:
                            docs = self._pending_documents.copy()
                            self._pending_documents.clear()
                    if docs:
                        self._batch_save_to_sqlite(docs)
                    self._sync_from_json(force=False)
                    self._sync_from_jsonl(force=False)
                    self._sync_from_crawler_db(force=False)
                except Exception as e:
                    print(f"[!] Auto-sync error: {e}")
                self._stop_event.wait(AUTO_SYNC_INTERVAL)

        self._sync_thread = threading.Thread(target=worker, daemon=True, name="TechnoGO-AutoSync")
        self._sync_thread.start()
        print(f"[✓] Auto-sync ishga tushdi ({AUTO_SYNC_INTERVAL}s)")

    def close(self):
        """Stop background imports before releasing application resources."""
        self._auto_sync_running = False
        self._stop_event.set()
        if self._sync_thread is not None:
            self._sync_thread.join(timeout=35)

    def save_document(self, url: str, title: str, description: str, content: str, status_code: int = 200) -> None:
        norm_url = normalize_url(url) or url
        norm_title = normalize_text(title)[:1000]
        norm_description = normalize_text(description)[:3000]
        norm_content = normalize_text(content)[:120000]
        domain = domain_of(norm_url)
        is_verified = 1 if is_domain_verified(domain) else 0
        fetched_at = now_iso()

        document = {
            "url": norm_url, "title": norm_title, "description": norm_description,
            "content": norm_content, "domain": domain, "status_code": status_code,
            "fetched_at": fetched_at, "is_verified": is_verified
        }
        self._batch_save_to_sqlite([document])
        self._save_to_json({
            "url": norm_url, "title": norm_title, "description": norm_description,
            "content": norm_content, "content_preview": norm_content[:300],
            "domain": domain, "status_code": status_code,
            "is_verified": bool(is_verified), "fetched_at": fetched_at
        })

    def queue_document(self, data: Dict[str, Any]) -> None:
        with self._sync_lock:
            self._pending_documents.append(data)

    def _atomic_write_json(self, data: list) -> None:
        temp_path = self.json_path + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            try:
                os.fsync(f.fileno())
            except Exception:
                pass
        try:
            os.replace(temp_path, self.json_path)
        except OSError:
            try:
                if os.path.exists(self.json_path):
                    os.remove(self.json_path)
                shutil.move(temp_path, self.json_path)
            except Exception:
                try:
                    if os.path.exists(self.json_path):
                        os.remove(self.json_path)
                    os.rename(temp_path, self.json_path)
                except Exception as e:
                    print(f"[!] Atomic write failed, writing directly: {e}")
                    with open(self.json_path, "w", encoding="utf-8") as f:
                        json.dump(data, f, ensure_ascii=False, indent=2)
                    try:
                        if os.path.exists(temp_path):
                            os.remove(temp_path)
                    except Exception:
                        pass
        try:
            self._last_json_mtime = os.path.getmtime(self.json_path)
        except Exception:
            pass

    def _save_to_json(self, data: dict) -> None:
        with self._sync_lock:
            try:
                existing = []
                if os.path.exists(self.json_path):
                    try:
                        with open(self.json_path, "r", encoding="utf-8") as f:
                            existing = json.load(f)
                            if not isinstance(existing, list):
                                existing = []
                    except Exception:
                        existing = []
                url = data.get("url")
                updated = False
                if url:
                    for index, item in enumerate(existing):
                        if item.get("url") == url:
                            existing[index] = data
                            updated = True
                            break
                if not updated:
                    existing.append(data)
                self._atomic_write_json(existing)
            except Exception as e:
                print(f"[!] JSON save error: {e}")

    def get_all_documents(self, limit: int = 100, offset: int = 0) -> List[Dict[str, Any]]:
        con = self._connect()
        try:
            rows = con.execute("""
                SELECT url, title, description, content, domain, is_verified, fetched_at
                FROM documents ORDER BY fetched_at DESC LIMIT ? OFFSET ?
            """, (limit, offset)).fetchall()
            return [dict(row) for row in rows]
        finally:
            con.close()

    def stats(self) -> dict:
        con = self._connect()
        try:
            total = con.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
            domains = con.execute("SELECT COUNT(DISTINCT domain) FROM documents").fetchone()[0]
            verified = con.execute("SELECT COUNT(*) FROM documents WHERE is_verified=1").fetchone()[0]
            try:
                fts_count = con.execute("SELECT COUNT(*) FROM documents_fts").fetchone()[0]
            except Exception:
                fts_count = 0
            crawler_exists = os.path.exists(self.crawler_db_path)
            crawler_size = os.path.getsize(self.crawler_db_path) if crawler_exists else 0
            json_exists = os.path.exists(self.json_path)
            json_size = os.path.getsize(self.json_path) if json_exists else 0
            search_size = os.path.getsize(self.db_path) if os.path.exists(self.db_path) else 0
            return {
                "documents": int(total), "fts_documents": int(fts_count),
                "domains": int(domains), "verified": int(verified),
                "pending": len(self._pending_documents),
                "database_path": self.db_path,
                "crawler_database_path": self.crawler_db_path,
                "json_path": self.json_path,
                "crawler_db_exists": crawler_exists, "crawler_db_size": crawler_size,
                "json_exists": json_exists, "json_size": json_size,
                "search_db_size": search_size
            }
        finally:
            con.close()

    def force_sync(self) -> int:
        total = 0
        with self._sync_lock:
            docs = self._pending_documents.copy()
            self._pending_documents.clear()
        if docs:
            total += self._batch_save_to_sqlite(docs)
        total += self._sync_from_json(force=True)
        total += self._sync_from_jsonl(force=True)
        total += self._sync_from_crawler_db(force=True)
        return total

    def export_json(self, limit: int = 1000) -> int:
        documents = self.get_all_documents(limit=limit)
        json_data = []
        for doc in documents:
            json_data.append({
                "url": doc["url"], "title": doc["title"],
                "description": doc["description"], "content": doc["content"],
                "content_preview": (doc["content"][:300] if doc["content"] else ""),
                "domain": doc["domain"], "is_verified": bool(doc["is_verified"]),
                "fetched_at": doc["fetched_at"]
            })
        with self._sync_lock:
            self._atomic_write_json(json_data)
        return len(json_data)


# =====================================================================
# 3. CRAWLER (robots.txt qo‘llab-quvvatlash bilan)
# =====================================================================

class TechnoGOCrawler:

    def __init__(
        self,
        start_url: str,
        db: TechnoGODatabase,
        max_concurrent_requests: int = 50,
        max_depth: int = 2
    ):
        self.start_url = normalize_url(start_url) or start_url
        self.db = db
        self.max_concurrent_requests = max_concurrent_requests
        self.max_depth = max_depth
        self.visited_urls = set()
        self.queue = asyncio.Queue()
        self.scraped_count = 0
        self.total_links = 0
        self.start_time = 0
        self.user_agent = "TechnoGOBot/1.0 (+https://technogo.lovable.app/; High-Speed Custom Search Engine Bot)"
        self.robots_cache: Dict[str, RobotFileParser] = {}
        self.robots_lock = asyncio.Lock()

    async def is_allowed(self, url: str) -> bool:
        """robots.txt bo‘yicha ruxsatni tekshiradi."""
        try:
            parsed = urllib.parse.urlparse(url)
            domain = f"{parsed.scheme}://{parsed.netloc}"
            robots_url = f"{domain}/robots.txt"

            async with self.robots_lock:
                if domain not in self.robots_cache:
                    rp = RobotFileParser()
                    rp.set_url(robots_url)
                    try:
                        async with aiohttp.ClientSession(connector=PublicTCPConnector()) as session:
                            async with session.get(robots_url, timeout=aiohttp.ClientTimeout(total=5)) as resp:
                                if resp.status == 200:
                                    text = await resp.text(errors="ignore")
                                    rp.parse(text.splitlines())
                                else:
                                    rp.allow_all = resp.status == 404
                                    rp.disallow_all = resp.status != 404
                    except Exception:
                        rp.disallow_all = True
                    self.robots_cache[domain] = rp
                rp = self.robots_cache[domain]

            return rp.can_fetch(self.user_agent, url)
        except Exception:
            return False

    async def fetch(self, session: aiohttp.ClientSession, url: str):
        forbidden_suffixes = [".onion", ".tor2web.", ".onion.ly", ".onion.pet", ".onion.dog"]
        if any(suffix in url.lower() for suffix in forbidden_suffixes):
            print(f"[!] Darknet URL bloklandi: {url}")
            return url, None, 0
        try:
            headers = {
                "User-Agent": self.user_agent,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Referer": "https://www.google.com/",
                "Accept-Language": "uz,en;q=0.9,ru;q=0.8"
            }
            timeout = aiohttp.ClientTimeout(total=FETCH_TIMEOUT)
            async with session.get(url, headers=headers, timeout=timeout) as response:
                if response.status == 200:
                    text = await response.text(errors="ignore")
                    return url, text, response.status
                if DEBUG:
                    print(f"[!] HTTP {response.status}: {url}")
        except asyncio.TimeoutError:
            if DEBUG:
                print(f"[!] Timeout: {url}")
        except Exception as e:
            if DEBUG:
                print(f"[!] Fetch error ({url}): {e}")
        return url, None, 0

    def extract_info(self, html: str, url: str) -> dict:
        try:
            soup = BeautifulSoup(html, "lxml")
        except Exception:
            soup = BeautifulSoup(html, "html.parser")
        for element in soup(["script", "style", "nav", "footer", "iframe", "header", "aside", "form", "noscript"]):
            element.decompose()
        title = soup.title.get_text(strip=True) if soup.title else ""
        h1 = soup.find("h1")
        main_title = h1.get_text(strip=True) if h1 else title
        description = ""
        meta_desc = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
        if meta_desc:
            description = meta_desc.get("content", "")
        if not description:
            og_desc = soup.find("meta", attrs={"property": "og:description"})
            if og_desc:
                description = og_desc.get("content", "")
        main_body = (soup.find("article") or soup.find("main") or
                     soup.find("div", class_=re.compile(r"content|article|main|post|body", re.I)))
        if main_body:
            text_content = main_body.get_text(separator=" ", strip=True)
        else:
            text_content = soup.get_text(separator=" ", strip=True)
        clean_text = re.sub(r"\s+", " ", text_content).strip()
        if len(clean_text) < 100:
            clean_text = re.sub(r"\s+", " ", soup.get_text(separator=" ", strip=True)).strip()
        links = []
        for a_tag in soup.find_all("a", href=True):
            href = a_tag.get("href")
            if not href:
                continue
            full_url = urllib.parse.urljoin(url, href)
            if not full_url.startswith(("http://", "https://")):
                continue
            if any(x in full_url.lower() for x in [".onion", ".tor"]):
                continue
            norm = normalize_url(full_url)
            if norm and norm not in self.visited_urls:
                links.append(norm)
        return {
            "url": url,
            "title": normalize_text(main_title),
            "description": normalize_text(description),
            "content": normalize_text(clean_text)[:5000],
            "links": list(set(links[:25]))
        }

    async def worker(self, session: aiohttp.ClientSession):
        while True:
            try:
                current_url, current_depth = await self.queue.get()
            except asyncio.CancelledError:
                break
            try:
                if current_url in self.visited_urls or current_depth > self.max_depth:
                    continue

                # robots.txt tekshiruvi
                if not await self.is_allowed(current_url):
                    if DEBUG:
                        print(f"[!] robots.txt taqiqladi: {current_url}")
                    continue

                self.visited_urls.add(current_url)
                elapsed = unix_time() - self.start_time
                rate = self.scraped_count / elapsed if elapsed > 0 else 0
                print(f"[*] #{self.scraped_count + 1} {current_url} (Depth: {current_depth}, Rate: {rate:.1f}/s)")

                url, html, status = await self.fetch(session, current_url)
                if not html:
                    continue
                parsed_data = self.extract_info(html, url)
                self.db.save_document(
                    url=parsed_data["url"],
                    title=parsed_data["title"],
                    description=parsed_data["description"],
                    content=parsed_data["content"],
                    status_code=status
                )
                self.scraped_count += 1
                if self.scraped_count % 5 == 0:
                    print(f"[✓] {self.scraped_count} ta sahifa saqlandi.")

                if current_depth < self.max_depth:
                    for link in parsed_data["links"]:
                        if link and link not in self.visited_urls:
                            self.total_links += 1
                            await self.queue.put((link, current_depth + 1))
            except Exception as e:
                print(f"[!] Worker error: {e}")
            finally:
                self.queue.task_done()

    async def run(self):
        self.start_time = unix_time()
        print("=" * 70)
        print(" TechnoGO Crawler ishga tushmoqda...")
        print("=" * 70)
        print(f"[*] URL: {self.start_url}")
        print(f"[*] Max depth: {self.max_depth}")
        print(f"[*] Concurrency: {self.max_concurrent_requests}")
        print("[*] robots.txt: ON")
        print("[*] SQLite + JSON real-time save: ON")
        print("-" * 70)

        await self.queue.put((self.start_url, 0))
        connector = PublicTCPConnector(limit=self.max_concurrent_requests)
        async with aiohttp.ClientSession(connector=connector) as session:
            worker_count = min(self.max_concurrent_requests, 50)
            workers = [asyncio.create_task(self.worker(session)) for _ in range(worker_count)]
            await self.queue.join()
            for w in workers:
                w.cancel()
            await asyncio.gather(*workers, return_exceptions=True)

        print("[*] Final sync...")
        self.db.force_sync()
        elapsed = unix_time() - self.start_time
        print("-" * 70)
        print(f"[✓] Crawl tugadi: {elapsed:.2f} soniya.")
        print(f"[✓] Sahifalar: {self.scraped_count}")
        print(f"[✓] Topilgan linklar: {self.total_links}")
        stats = self.db.stats()
        print("\n📊 DATABASE")
        print(f"   Documents: {stats['documents']}")
        print(f"   FTS5: {stats['fts_documents']}")
        print(f"   Domains: {stats['domains']}")
        print(f"   Verified: {stats['verified']}")


# =====================================================================
# 4. SEARCH ENGINE
# =====================================================================

class TechnoGOSearchEngine:

    def __init__(self, db: TechnoGODatabase):
        self.db = db
        self._query_cache = RankedQueryCache(db.db_path)

    def search(self, query: str, limit: int = 10, offset: int = 0) -> dict:
        query = normalize_text(query)
        limit = max(1, min(int(limit), 100))
        offset = max(0, int(offset))
        ranked = self._query_cache.get_or_compute(query, lambda: self._rank_query(query))
        return {**ranked, "results": deepcopy(ranked["results"][offset:offset + limit]),
                "limit": limit, "offset": offset,
                "has_more": offset + limit < len(ranked["results"])}

    def close(self):
        self._query_cache.close()

    def _rank_query(self, query: str) -> dict:
        tokens = build_search_tokens(query)
        match_query = normalize_query(query)
        if not match_query and not tokens:
            return {"status": "success", "query": query, "results": [], "total": 0, "has_more": False}

        con = self.db._connect()
        try:
            rows = []
            total = 0
            if match_query:
                try:
                    rows = con.execute("""
                        SELECT d.id, d.url, d.domain, d.title, d.description, d.content,
                               d.fetched_at, d.is_verified,
                               bm25(documents_fts, 8.0, 3.0, 1.0) AS bm25_score
                        FROM documents_fts
                        JOIN documents d ON d.id = documents_fts.rowid
                        WHERE documents_fts MATCH ?
                        ORDER BY bm25_score ASC
                        LIMIT ? OFFSET ?
                    """, (match_query, 300, 0)).fetchall()
                    total = int(con.execute("""
                        SELECT COUNT(*) FROM documents_fts WHERE documents_fts MATCH ?
                    """, (match_query,)).fetchone()[0] or 0)
                except Exception as e:
                    if DEBUG:
                        print(f"[!] FTS error: {e}")
                    rows = []

            if not rows and tokens:
                like_clauses = []
                params = []
                for token in tokens[:10]:
                    like_clauses.append("(title LIKE ? OR description LIKE ? OR content LIKE ? OR url LIKE ?)")
                    pattern = f"%{token}%"
                    params.extend([pattern, pattern, pattern, pattern])
                where_sql = " OR ".join(like_clauses)
                rows = con.execute(f"""
                    SELECT *, 0.5 AS bm25_score FROM documents WHERE {where_sql} LIMIT ? OFFSET ?
                """, (*params, 300, 0)).fetchall()
                total = int(con.execute(f"SELECT COUNT(*) FROM documents WHERE {where_sql}", params).fetchone()[0] or 0)

            # ── URL normalization and basic field extraction ────────────────────
            candidate_dicts = []
            for row in rows:
                raw_url = row["url"] or ""
                if "technogo.uz/archive/" in raw_url:
                    parts = raw_url.split("technogo.uz/archive/")[-1].lstrip("/")
                    clean_url = f"https://{parts}"
                elif "archive/" in raw_url and "technogo.uz" in raw_url:
                    parts = raw_url.split("archive/")[-1].lstrip("/")
                    clean_url = f"https://{parts}"
                else:
                    clean_url = raw_url

                domain = (row["domain"] or domain_of(clean_url)).lower()
                if "technogo" in domain or not domain:
                    domain = domain_of(clean_url)

                is_verified = bool(row["is_verified"]) or is_domain_verified(domain)

                candidate_dicts.append({
                    "url":         clean_url,
                    "domain":      domain,
                    "title":       row["title"] or clean_url,
                    "description": row["description"] or "",
                    "content":     row["content"] or "",
                    "is_verified": is_verified,
                    "fetched_at":  row["fetched_at"] or "",
                    # pass through BM25 score from FTS5 for fallback
                    "_bm25_score": float(row["bm25_score"] or 0.5),
                })

            # ── Ranking: TORA (preferred) or legacy score (fallback) ──────────
            results = []
            if _TORA_AVAILABLE and _tora_engine is not None:
                # TORA re-ranks the FTS5 candidates
                scored = _tora_engine.rank(
                    query, candidate_dicts, limit=0, diversify=True
                )
                for sd in scored:
                    preview = self._make_preview(
                        sd.raw.get("description") or sd.raw.get("content", ""), query
                    )
                    results.append({
                        "url":             sd.url,
                        "title":           sd.raw.get("title", sd.url),
                        "description":     sd.raw.get("description", ""),
                        "content_preview": preview,
                        "domain":          sd.raw.get("domain", ""),
                        "score":           round(sd.score, 6),
                        "is_verified":     sd.raw.get("is_verified", False),
                        "fetched_at":      sd.raw.get("fetched_at", ""),
                        "tora_explanation": sd.explanation,
                    })
            else:
                # ── Legacy scoring (original logic, unchanged) ────────────────
                query_lower = query.lower().strip()
                for cd in candidate_dicts:
                    bm25      = cd["_bm25_score"]
                    relevance = 1.0 / (1.0 + max(0.0, bm25))
                    domain    = cd["domain"]
                    clean_url = cd["url"]
                    title     = cd["title"]
                    title_lower = title.lower()

                    domain_core  = domain.split(".")[0] if "." in domain else domain
                    domain_boost = 0.0
                    if query_lower == domain_core or query_lower == domain:
                        domain_boost = 4.0
                    elif query_lower in domain_core:
                        domain_boost = 2.0
                    elif query_lower in domain:
                        domain_boost = 1.2

                    homepage_boost = 0.0
                    normalized_clean = clean_url.rstrip("/")
                    homepage_variants = {
                        f"https://{domain}", f"http://{domain}",
                        f"https://www.{domain}", f"http://www.{domain}"
                    }
                    if normalized_clean in homepage_variants:
                        homepage_boost = 2.5 if domain_boost > 0 else 0.8

                    title_boost = 0.0
                    if query_lower and title_lower.startswith(query_lower):
                        title_boost = 1.8
                    elif query_lower and query_lower in title_lower:
                        title_boost = 0.8

                    tld_boost     = 0.20 if any(domain.endswith(t) for t in [".uz", ".kz", ".kg", ".tj", ".tm"]) else 0.0
                    verified_boost = 0.35 if cd["is_verified"] else 0.0
                    final_score   = relevance + domain_boost + homepage_boost + title_boost + tld_boost + verified_boost
                    preview       = self._make_preview(cd["description"] or cd["content"], query)

                    results.append({
                        "url":             clean_url,
                        "title":           title,
                        "description":     cd["description"],
                        "content_preview": preview,
                        "domain":          domain,
                        "score":           round(final_score, 5),
                        "is_verified":     cd["is_verified"],
                        "fetched_at":      cd["fetched_at"],
                    })
                results.sort(key=lambda x: x["score"], reverse=True)

            # Paginate one deterministic ranked candidate pool. Paginating SQL
            # before reranking allowed the same document on adjacent pages.
            return {
                "status": "success", "query": query, "results": results,
                "total": len(results), "matched_total": total,
                "ranked_by": "tora" if _TORA_AVAILABLE else "legacy",
            }
        finally:
            con.close()

    @staticmethod
    def _make_preview(text: str, query: str, size: int = 250) -> str:
        text = normalize_text(text)
        if not text:
            return ""
        query_lower = normalize_text(query).lower()
        position = text.lower().find(query_lower) if query_lower else -1
        if position >= 0:
            start = max(0, position - 60)
            end = min(len(text), position + size - 60)
            preview = text[start:end]
            if start > 0:
                preview = "..." + preview
            if end < len(text):
                preview += "..."
            return preview
        return text[:size] + ("..." if len(text) > size else "")


# =====================================================================
# 5. CLI
# =====================================================================

def main():
    parser = argparse.ArgumentParser(description="TechnoGO Search Engine + Crawler + SQLite FTS5 + Auto Sync")
    sub = parser.add_subparsers(dest="command", required=True)

    crawl_p = sub.add_parser("crawl", help="Saytni skanerlash")
    crawl_p.add_argument("url", help="Boshlang'ich URL")
    crawl_p.add_argument("--depth", type=int, default=2, help="Maksimal chuqurlik")
    crawl_p.add_argument("--concurrency", type=int, default=30, help="Parallel so'rovlar")

    search_p = sub.add_parser("search", help="Qidiruv")
    search_p.add_argument("query", nargs="+", help="Qidiruv so'rovi")
    search_p.add_argument("--limit", type=int, default=10)
    search_p.add_argument("--offset", type=int, default=0)

    sync_p = sub.add_parser("sync", help="JSON + Crawler DB -> Search DB")
    sync_p.add_argument("--force", action="store_true", help="Majburiy sync")

    sub.add_parser("stats", help="Database stats")

    export_p = sub.add_parser("export", help="Search DB -> JSON")
    export_p.add_argument("--limit", type=int, default=1000)

    args = parser.parse_args()
    db = TechnoGODatabase()

    if args.command == "crawl":
        crawler = TechnoGOCrawler(
            start_url=args.url, db=db,
            max_concurrent_requests=args.concurrency, max_depth=args.depth
        )
        asyncio.run(crawler.run())

    elif args.command == "search":
        search_engine = TechnoGOSearchEngine(db)
        query_str = " ".join(args.query)
        data = search_engine.search(query_str, limit=args.limit, offset=args.offset)
        print("\n" + "=" * 70)
        print(f" TechnoGO SEARCH: '{query_str}'")
        print("=" * 70)
        if not data["results"]:
            print("\n[!] Natija topilmadi.")
            print("\nAvval crawler:")
            print("python technogo_engine.py crawl https://kun.uz")
        else:
            for index, item in enumerate(data["results"], args.offset + 1):
                check_mark = "✅ " if item.get("is_verified", False) else ""
                print(f"\n{index}. {check_mark}{item['title']}")
                print(f"   Score: {item['score']}")
                print(f"   Domain: {item['domain']}")
                print(f"   URL: {item['url']}")
                print(f"   Snippet: {item['content_preview']}")
        print(f"\nJami: {data['total']}")
        print(f"Ko'rsatilgan: {len(data['results'])}")

    elif args.command == "sync":
        print("=" * 70)
        print(" TechnoGO DATABASE SYNC")
        print("=" * 70)
        print("\n[1/2] JSON -> Search DB...")
        json_count = db._sync_from_json(force=args.force)
        print(f"[✓] JSON: {json_count} ta")
        print("\n[2/2] Crawler DB -> Search DB...")
        crawler_count = db._sync_from_crawler_db(force=args.force)
        print(f"[✓] Crawler DB: {crawler_count} ta")
        st = db.stats()
        print("\n" + "-" * 70)
        print(f"Search DB jami: {st['documents']}")
        print(f"FTS5 jami: {st['fts_documents']}")

    elif args.command == "export":
        print("[*] Search DB -> JSON...")
        count = db.export_json(limit=args.limit)
        print(f"[✓] {count} ta hujjat eksport qilindi.")
        print(f"[✓] JSON: {db.json_path}")

    elif args.command == "stats":
        st = db.stats()
        print("\n" + "=" * 70)
        print(" TechnoGO DATABASE STATS")
        print("=" * 70)
        print(f"Search DB documents: {st['documents']}")
        print(f"FTS5 documents:      {st['fts_documents']}")
        print(f"Domains:             {st['domains']}")
        print(f"Verified:            {st['verified']}")
        print(f"Pending:             {st['pending']}")
        print("\nSearch DB:")
        print(f"  {st['database_path']}")
        print(f"  Size: {st['search_db_size'] / 1024:.1f} KB")
        print("\nCrawler DB:")
        print(f"  {st['crawler_database_path']}")
        print(f"  Exists: {st['crawler_db_exists']}")
        if st["crawler_db_exists"]:
            print(f"  Size: {st['crawler_db_size'] / 1024:.1f} KB")
        print("\nJSON:")
        print(f"  {st['json_path']}")
        print(f"  Exists: {st['json_exists']}")
        if st["json_exists"]:
            print(f"  Size: {st['json_size'] / 1024:.1f} KB")


if __name__ == "__main__":
    main()
