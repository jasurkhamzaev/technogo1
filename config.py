import os
from pathlib import Path
from dotenv import load_dotenv

# .env faylni yuklash
load_dotenv(dotenv_path=Path(__file__).parent / ".env")

# =============================================================================
# TECHNOGO SEARCH ENGINE - CONFIG v3.0
# =============================================================================

BOT_NAME = "TechnoGO Search Engine"
VERSION = "3.0.0"

# -----------------------------------------------------------------------------
# Crawler & Indexer sozlamalari
# -----------------------------------------------------------------------------
MAX_CONCURRENT_REQUESTS = int(os.getenv("MAX_CONCURRENT_REQUESTS", 40))
MAX_DEPTH = int(os.getenv("MAX_DEPTH", 2))
FETCH_TIMEOUT = int(os.getenv("FETCH_TIMEOUT", 15))
ROBOTS_TIMEOUT = int(os.getenv("ROBOTS_TIMEOUT", 8))

# Real-time monitoring (sekund)
MONITOR_INTERVAL = int(os.getenv("MONITOR_INTERVAL", 300))

# -----------------------------------------------------------------------------
# User-Agent
# -----------------------------------------------------------------------------
USER_AGENTS = [
    "TechnoGOBot/3.0 (+https://technogo.lovable.app/; responsible web crawler)",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 TechnoGO/3.0"
]

# -----------------------------------------------------------------------------
# Debug
# -----------------------------------------------------------------------------
DEBUG = os.getenv("DEBUG", "False").lower() in ("true", "1", "yes")

# -----------------------------------------------------------------------------
# Ma'lumotlar bazasi va fayllar yo'llari
# -----------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent

DB_PATH = os.getenv("TECHNOGO_DB_PATH", str(BASE_DIR / "technogo_search.db"))
CRAWLER_DB_PATH = os.getenv("TECHNOGO_CRAWLER_DB_PATH", str(BASE_DIR / "technogo_crawler.db"))
INDEX_JSON_PATH = os.getenv("TECHNOGO_JSON_PATH", str(BASE_DIR / "technogo_index.json"))
JSONL_PATH = os.getenv("TECHNOGO_JSONL_PATH", str(BASE_DIR / "technogo_index_v3.jsonl"))

# Eski nomlar bilan moslik (agar kerak bo'lsa)
JSON_PATH = INDEX_JSON_PATH

# -----------------------------------------------------------------------------
# Qidiruv sozlamalari
# -----------------------------------------------------------------------------
DEFAULT_SEARCH_LIMIT = 20
MAX_SEARCH_LIMIT = 100

# -----------------------------------------------------------------------------
# Verified domenlar (rasmiy va ishonchli manbalar)
# -----------------------------------------------------------------------------
VERIFIED_DOMAINS = [
    ".gov.uz",
    ".edu.uz",
    ".gov.kz",
    ".gov.kg",
    "kun.uz",
    "daryo.uz",
    "gazeta.uz",
    "review.uz",
    "qalampir.uz",
    "president.uz",
    "gov.uz",
    "xs.uz",
    "uza.uz",
]

# -----------------------------------------------------------------------------
# Olib tashlangan (endi ishlatilmaydi)
# -----------------------------------------------------------------------------
# SERPAPI_KEY
# SEARCH_ENGINE_ID
