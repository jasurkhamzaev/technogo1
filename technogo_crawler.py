#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
TechnoGO Crawler v3.0
=====================

Maqsad:
- Depth-limitga bog'lanmagan frontier-based crawling
- robots.txt ni hurmat qilish
- Per-host rate limiting
- Priority queue / crawl importance
- Sitemap va oddiy HTML link discovery
- Multilingual content detection
- Uzbek/Turkic tillar uchun qo'shimcha signal
- URL canonicalization
- Content fingerprint/deduplication
- To'liq cleaned text saqlash
- JSONL storage
- Graceful retries + exponential backoff
- Crawl statistics

O'rnatish:
    pip install aiohttp beautifulsoup4

Ishga tushirish:
    python technogo_crawler_v3.py https://kun.uz https://gov.uz --max-pages 1000

Eslatma:
Bu crawler qidiruv tizimining crawler/indexer qatlamining MVP/v3 bazasi.
Production darajada keyin Redis/Kafka, PostgreSQL/ClickHouse,
distributed workers, JavaScript rendering, PDF parser va alohida
search index (OpenSearch/Elasticsearch/Lucene) qo'shiladi.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import ipaddress
import json
import logging
import random
import re
import socket
import time
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from html import unescape
from pathlib import Path
from typing import Optional
from urllib.parse import (
    parse_qsl,
    urlencode,
    urldefrag,
    urljoin,
    urlsplit,
    urlunsplit,
)
from urllib.robotparser import RobotFileParser

import aiohttp
from bs4 import BeautifulSoup
from xml.etree import ElementTree
from searchcore.network import PublicTCPConnector


# ============================================================
# CONFIG
# ============================================================

VERSION = "3.0.0"

DEFAULT_USER_AGENT = (
    "TechnoGOBot/3.0 "
    "(+https://technogo.lovable.app/; "
    "responsible-web-crawler)"
)

DEFAULT_OUTPUT = "technogo_index_v3.jsonl"
DEFAULT_STATS = "technogo_crawl_stats_v3.json"

LOG = logging.getLogger("technogo")


# ============================================================
# LANGUAGE SIGNALS
# ============================================================

LANGUAGE_MARKERS = {
    "uz": {
        "va", "uchun", "bilan", "ham", "bu", "bir", "emas", "yoki",
        "qilish", "qilingan", "haqida", "orqali", "uchun", "bo'yicha",
        "bo‘yicha", "yangilik", "davlat", "ta'lim", "ta’lim", "o'zbekiston",
        "o‘zbekiston", "kerak", "mumkin", "barcha", "shuningdek",
    },
    "kk": {
        "және", "үшін", "бұл", "бір", "емес", "туралы", "арқылы",
        "қазақстан", "жаңалық", "білім", "мемлекет",
    },
    "ky": {
        "жана", "үчүн", "бул", "бир", "эмес", "жөнүндө", "аркылуу",
        "кыргызстан", "билим", "мамлекет",
    },
    "tr": {
        "ve", "için", "bir", "bu", "değil", "hakkında", "aracılığıyla",
        "türkiye", "haber", "eğitim", "devlet",
    },
    "az": {
        "və", "üçün", "bir", "bu", "deyil", "haqqında", "vasitəsilə",
        "azərbaycan", "xəbər", "təhsil", "dövlət",
    },
    "tk": {
        "we", "üçin", "bir", "bu", "däl", "barada", "arkaly",
        "türkmenistan", "habar", "bilim", "döwlet",
    },
    "ru": {
        "и", "для", "это", "один", "не", "о", "через", "новости",
        "образование", "государство", "россия",
    },
    "en": {
        "the", "and", "for", "this", "that", "with", "from", "about",
        "news", "education", "government", "state",
    },
}

TURKIC_LANGS = {"uz", "kk", "ky", "tr", "az", "tk"}

# URL parametrlari: tracking va duplicate URL'larni kamaytirish.
DROP_QUERY_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "gclid", "fbclid", "yclid", "mc_cid", "mc_eid",
}

SKIP_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".ico", ".bmp",
    ".mp3", ".wav", ".ogg", ".mp4", ".avi", ".mkv", ".mov", ".webm",
    ".css", ".js", ".map", ".woff", ".woff2", ".ttf", ".eot",
    ".zip", ".rar", ".7z", ".tar", ".gz", ".exe", ".dmg", ".iso",
}

DOCUMENT_EXTENSIONS = {
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
}

SKIP_HOSTS = {
    "youtube.com", "www.youtube.com",
    "facebook.com", "www.facebook.com",
    "instagram.com", "www.instagram.com",
    "tiktok.com", "www.tiktok.com",
    "twitter.com", "www.twitter.com",
    "x.com", "www.x.com",
}

# Juda ko'p crawler tuzog'iga olib keladigan query kalitlari.
BAD_QUERY_KEYS = {
    "session", "sid", "phpsessid", "sort", "filter", "price",
}


# ============================================================
# DATA MODELS
# ============================================================

@dataclass(order=True)
class FrontierItem:
    # PriorityQueue kichik sonni birinchi chiqaradi.
    priority: float
    seq: int
    url: str = field(compare=False)
    depth: int = field(compare=False, default=0)
    discovered_from: str = field(compare=False, default="")


@dataclass
class CrawlRecord:
    url: str
    canonical_url: str
    fetched_at: str
    status: int
    content_type: str
    language: str
    language_score: float
    title: str
    description: str
    h1: str
    text: str
    text_hash: str
    word_count: int
    content_score: float
    importance_score: float
    depth: int
    discovered_from: str
    links_count: int
    out_links: list[str]
    content_length: int


@dataclass
class CrawlStats:
    started_at: str = ""
    finished_at: str = ""
    fetched: int = 0
    stored: int = 0
    skipped: int = 0
    robots_blocked: int = 0
    duplicate_content: int = 0
    errors: int = 0
    status_2xx: int = 0
    status_3xx: int = 0
    status_4xx: int = 0
    status_5xx: int = 0
    discovered_urls: int = 0
    hosts: int = 0
    languages: dict = field(default_factory=dict)


# ============================================================
# UTILS
# ============================================================

def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()


def normalize_text(text: str) -> str:
    text = unescape(text)
    text = text.replace("\xa0", " ")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def tokenize(text: str) -> list[str]:
    return re.findall(r"[A-Za-zА-Яа-яЁёЎўҚқҒғҲҳЧчШшЪъІіҢңӘәӨөҮүҰұҚқ'’\-]+", text.lower())


def hostname_of(url: str) -> str:
    return (urlsplit(url).hostname or "").lower().rstrip(".")


def is_private_or_local_host(host: str) -> bool:
    if not host:
        return True

    if host in {"localhost", "localhost.localdomain"} or host.endswith(".local"):
        return True

    try:
        ip = ipaddress.ip_address(host)
        return (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
        )
    except ValueError:
        return False


def canonicalize_url(url: str, base_url: Optional[str] = None) -> Optional[str]:
    # Keep URL validation consistent with the index and connection guard.
    from searchcore.urls import canonicalize_url as canonicalize
    return canonicalize(url, base_url)


def _legacy_canonicalize_url(url: str, base_url: Optional[str] = None) -> Optional[str]:
    if base_url:
        url = urljoin(base_url, url)

    url, _ = urldefrag(url)
    url = url.strip()

    if not url:
        return None

    parts = urlsplit(url)

    if parts.scheme.lower() not in {"http", "https"}:
        return None

    host = (parts.hostname or "").lower()
    if not host or is_private_or_local_host(host):
        return None

    try:
        port = parts.port
    except ValueError:
        return None

    # Default portni olib tashlash.
    netloc = host
    if port and not ((parts.scheme == "http" and port == 80) or
                     (parts.scheme == "https" and port == 443)):
        netloc = f"{host}:{port}"

    path = parts.path or "/"
    path = re.sub(r"/{2,}", "/", path)

    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")

    # Tracking parametrlarini va ayrim xavfli query parametrlarini olib tashlash.
    query_items = []
    for key, value in parse_qsl(parts.query, keep_blank_values=True):
        key_l = key.lower()
        if key_l in DROP_QUERY_PARAMS:
            continue
        if key_l in BAD_QUERY_KEYS:
            continue
        query_items.append((key, value))

    query_items.sort()
    query = urlencode(query_items, doseq=True)

    return urlunsplit((
        parts.scheme.lower(),
        netloc,
        path,
        query,
        "",
    ))


def url_extension(url: str) -> str:
    path = urlsplit(url).path.lower()
    if "." not in path.rsplit("/", 1)[-1]:
        return ""
    return "." + path.rsplit(".", 1)[-1]


# ============================================================
# LANGUAGE DETECTOR
# ============================================================

class LanguageDetector:
    def detect(self, text: str, html_lang: str = "", meta_lang: str = "") -> tuple[str, float]:
        sample = " ".join(tokenize(text[:12000]))
        words = sample.split()

        if len(words) < 8:
            return "unknown", 0.0

        signals = Counter()

        for lang, markers in LANGUAGE_MARKERS.items():
            signals[lang] = sum(1 for word in words if word in markers)

        # Unicode-specific signals.
        lower = text.lower()

        if re.search(r"[ўқғҳ]", lower):
            signals["uz"] += 4
        if re.search(r"[әіңғқөұү]", lower):
            signals["kk"] += 3
        if re.search(r"[ңөү]", lower):
            signals["ky"] += 2
        if re.search(r"[əıöüçşğ]", lower):
            signals["az"] += 2
        if re.search(r"[äöüň]", lower):
            signals["tk"] += 2

        # HTML lang kuchliroq signal.
        lang_hint = (html_lang or meta_lang or "").lower().split("-")[0].strip()
        if lang_hint in LANGUAGE_MARKERS:
            signals[lang_hint] += 8

        best_lang, best_score = signals.most_common(1)[0] if signals else ("unknown", 0)

        if best_score <= 0:
            return "unknown", 0.0

        confidence = min(1.0, best_score / max(8, min(len(words), 80)))
        return best_lang, round(confidence, 4)


# ============================================================
# ROBOTS MANAGER
# ============================================================

class RobotsManager:
    """
    Har host uchun robots.txt ni cache qiladi.

    Muhim:
    - robots.txt topilmasa: crawl davom etadi.
    - 403/401 yoki network error: konservativ ravishda bloklaydi.
    - Crawl-delay bo'lsa, host delay sifatida ishlatiladi.
    """

    def __init__(
        self,
        session: aiohttp.ClientSession,
        user_agent: str,
        cache_ttl: int = 3600,
    ):
        self.session = session
        self.user_agent = user_agent
        self.cache_ttl = cache_ttl
        self.cache: dict[str, tuple[float, Optional[RobotFileParser], float]] = {}
        self.locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def get_policy(self, url: str) -> tuple[Optional[RobotFileParser], float]:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        now = time.monotonic()

        cached = self.cache.get(origin)
        if cached and now - cached[0] < self.cache_ttl:
            return cached[1], cached[2]

        async with self.locks[origin]:
            cached = self.cache.get(origin)
            if cached and now - cached[0] < self.cache_ttl:
                return cached[1], cached[2]

            robots_url = f"{origin}/robots.txt"
            parser = RobotFileParser()
            delay = 0.0

            try:
                timeout = aiohttp.ClientTimeout(total=15)
                async with self.session.get(
                    robots_url,
                    timeout=timeout,
                    allow_redirects=True,
                ) as response:
                    if response.status in {401, 403}:
                        self.cache[origin] = (now, None, 60.0)
                        return None, 60.0

                    if response.status == 404:
                        parser.parse(["User-agent: *", "Disallow:"])
                        self.cache[origin] = (now, parser, 0.0)
                        return parser, 0.0

                    if response.status >= 400:
                        # Noma'lum server xatosida ehtiyotkor bo'lamiz.
                        self.cache[origin] = (now, None, 10.0)
                        return None, 10.0

                    body = await response.content.read(512 * 1024 + 1)
                    if len(body) > 512 * 1024:
                        self.cache[origin] = (now, None, 10.0)
                        return None, 10.0
                    raw = body.decode(response.charset or "utf-8", errors="replace")
                    parser.set_url(robots_url)
                    parser.parse(raw.splitlines())

                    d = parser.crawl_delay(self.user_agent)
                    if d is None:
                        d = parser.crawl_delay("*")

                    if d is not None:
                        delay = max(0.0, float(d))

                    self.cache[origin] = (now, parser, delay)
                    return parser, delay

            except Exception as exc:
                LOG.debug("robots.txt error %s: %s", robots_url, exc)
                self.cache[origin] = (now, None, 10.0)
                return None, 10.0

    async def can_fetch(self, url: str) -> tuple[bool, float]:
        parser, delay = await self.get_policy(url)

        # None => robots server xatosi/403; conservative block.
        if parser is None:
            return False, delay

        try:
            allowed = parser.can_fetch(self.user_agent, url)
        except Exception:
            allowed = False

        return allowed, delay


# ============================================================
# PER-HOST RATE LIMITER
# ============================================================

class HostRateLimiter:
    def __init__(self, default_delay: float = 0.75):
        self.default_delay = default_delay
        self.last_request: dict[str, float] = {}
        self.locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def wait(self, host: str, robots_delay: float = 0.0):
        delay = max(self.default_delay, robots_delay)

        async with self.locks[host]:
            now = time.monotonic()
            last = self.last_request.get(host, 0.0)
            remaining = delay - (now - last)

            if remaining > 0:
                await asyncio.sleep(remaining)

            # Kichik jitter bir xil vaqtda requestlar yuborilishining oldini oladi.
            await asyncio.sleep(random.uniform(0.05, 0.20))
            self.last_request[host] = time.monotonic()


# ============================================================
# HTML PARSER
# ============================================================

class HTMLParser:
    REMOVE_TAGS = {
        "script", "style", "noscript", "svg", "canvas", "iframe",
        "nav", "footer", "header", "aside", "form", "template",
    }

    def extract(self, html: str, base_url: str) -> dict:
        soup = BeautifulSoup(html, "html.parser")

        for tag in soup.find_all(self.REMOVE_TAGS):
            tag.decompose()

        title = normalize_text(soup.title.get_text(" ", strip=True)) if soup.title else ""

        h1_tag = soup.find("h1")
        h1 = normalize_text(h1_tag.get_text(" ", strip=True)) if h1_tag else ""

        description = ""
        meta_desc = soup.find("meta", attrs={"name": re.compile("^description$", re.I)})
        if meta_desc:
            description = normalize_text(meta_desc.get("content", ""))

        html_lang = ""
        if soup.html:
            html_lang = (soup.html.get("lang") or "").strip()

        meta_lang = ""
        meta_content_lang = soup.find("meta", attrs={"http-equiv": re.compile("^content-language$", re.I)})
        if meta_content_lang:
            meta_lang = (meta_content_lang.get("content") or "").strip()

        # Asosiy kontentni topishga harakat.
        main = (
            soup.find("main")
            or soup.find("article")
            or soup.find(attrs={"role": "main"})
            or soup.body
            or soup
        )

        text = normalize_text(main.get_text(" ", strip=True))

        # Linklar.
        links = set()
        for a in soup.find_all("a", href=True):
            href = canonicalize_url(a.get("href", ""), base_url)
            if href:
                links.add(href)

        canonical = ""
        canonical_tag = soup.find("link", rel=lambda x: x and "canonical" in x)
        if canonical_tag and canonical_tag.get("href"):
            c = canonicalize_url(canonical_tag["href"], base_url)
            if c:
                canonical = c

        return {
            "title": title,
            "h1": h1,
            "description": description,
            "text": text,
            "links": sorted(links),
            "html_lang": html_lang,
            "meta_lang": meta_lang,
            "canonical": canonical,
        }


# ============================================================
# CRAWLER
# ============================================================

class TechnoGOCrawler:
    def __init__(
        self,
        seeds: list[str],
        output: str = DEFAULT_OUTPUT,
        max_pages: int = 1000,
        concurrency: int = 20,
        per_host_concurrency: int = 2,
        default_delay: float = 0.75,
        max_retries: int = 3,
        max_response_bytes: int = 8 * 1024 * 1024,
        min_text_chars: int = 180,
        max_url_length: int = 2048,
        user_agent: str = DEFAULT_USER_AGENT,
        allow_documents: bool = False,
    ):
        self.seeds = [
            c for u in seeds
            if (c := canonicalize_url(u))
        ]

        self.output = Path(output)
        self.max_pages = max_pages
        self.concurrency = max(1, concurrency)
        self.per_host_concurrency = max(1, per_host_concurrency)
        self.default_delay = max(0.0, default_delay)
        self.max_retries = max(1, max_retries)
        self.max_response_bytes = max_response_bytes
        self.min_text_chars = min_text_chars
        self.max_url_length = max_url_length
        self.user_agent = user_agent
        self.allow_documents = allow_documents

        self.frontier: asyncio.PriorityQueue[FrontierItem] = asyncio.PriorityQueue()
        self.enqueued: set[str] = set()
        self.visited: set[str] = set()
        self.content_hashes: set[str] = set()

        self.seq = 0
        self.active_tasks: set[asyncio.Task] = set()

        self.stats = CrawlStats()
        self.host_counts = Counter()

        self.lang_detector = LanguageDetector()
        self.parser = HTMLParser()

        self.session: Optional[aiohttp.ClientSession] = None
        self.robots: Optional[RobotsManager] = None
        self.rate_limiter = HostRateLimiter(self.default_delay)

        self.host_semaphores: defaultdict[str, asyncio.Semaphore] = defaultdict(
            lambda: asyncio.Semaphore(self.per_host_concurrency)
        )

        self.write_lock = asyncio.Lock()

        # Priority signal uchun seed hostlari.
        self.seed_hosts = {hostname_of(u) for u in self.seeds}

    # --------------------------------------------------------
    # URL / FRONTIER
    # --------------------------------------------------------

    def should_skip_url(self, url: str) -> bool:
        if len(url) > self.max_url_length:
            return True

        host = hostname_of(url)
        if not host:
            return True

        if host in SKIP_HOSTS:
            return True

        ext = url_extension(url)

        if ext in SKIP_EXTENSIONS:
            return True

        if ext in DOCUMENT_EXTENSIONS and not self.allow_documents:
            return True

        return False

    def score_url(self, url: str, depth: int, source: str = "") -> float:
        """
        Past priority = oldinroq crawl qilinadi.

        Signal:
        - seed host
        - shallow path
        - informative URL words
        - HTTPS
        - news/article/date-like URL
        - juda uzun/query-heavy URL uchun penalty
        """
        parts = urlsplit(url)
        host = parts.hostname or ""
        path = parts.path.lower()

        score = 50.0

        if host in self.seed_hosts:
            score -= 10

        if parts.scheme == "https":
            score -= 3

        score += min(depth * 4.0, 40.0)

        if any(k in path for k in (
            "/news", "/yangilik", "/maqola", "/article", "/blog",
            "/post", "/uz", "/ozbekiston", "/o%27zbekiston",
        )):
            score -= 8

        if any(k in path for k in (
            "login", "logout", "register", "search", "cart",
            "wp-admin", "admin", "tag/", "author/",
        )):
            score += 25

        query_count = len(parse_qsl(parts.query, keep_blank_values=True))
        score += query_count * 4

        if len(path) > 180:
            score += 8

        if source:
            score -= 1

        return score

    async def enqueue(
        self,
        url: str,
        depth: int = 0,
        discovered_from: str = "",
        force: bool = False,
    ):
        canonical = canonicalize_url(url, discovered_from or None)
        if not canonical:
            return

        if self.should_skip_url(canonical):
            self.stats.skipped += 1
            return

        if canonical in self.visited or canonical in self.enqueued:
            return

        if not force and len(self.enqueued) >= self.max_pages * 20:
            # Frontierni cheksiz o'sib ketishidan himoya.
            return

        self.seq += 1
        item = FrontierItem(
            priority=self.score_url(canonical, depth, discovered_from),
            seq=self.seq,
            url=canonical,
            depth=depth,
            discovered_from=discovered_from,
        )

        self.enqueued.add(canonical)
        self.stats.discovered_urls += 1
        await self.frontier.put(item)

    # --------------------------------------------------------
    # FETCH
    # --------------------------------------------------------

    async def fetch(self, url: str) -> Optional[tuple[int, str, str]]:
        assert self.session is not None
        assert self.robots is not None

        host = hostname_of(url)

        allowed, robots_delay = await self.robots.can_fetch(url)
        if not allowed:
            self.stats.robots_blocked += 1
            return None

        await self.rate_limiter.wait(host, robots_delay)

        sem = self.host_semaphores[host]

        async with sem:
            for attempt in range(1, self.max_retries + 1):
                try:
                    timeout = aiohttp.ClientTimeout(
                        total=30,
                        connect=10,
                        sock_read=25,
                    )

                    async with self.session.get(
                        url,
                        timeout=timeout,
                        allow_redirects=True,
                        max_redirects=5,
                    ) as response:

                        status = response.status
                        content_type = (
                            response.headers.get("Content-Type", "")
                            .split(";", 1)[0]
                            .strip()
                            .lower()
                        )

                        if 200 <= status < 300:
                            self.stats.status_2xx += 1
                        elif 300 <= status < 400:
                            self.stats.status_3xx += 1
                        elif 400 <= status < 500:
                            self.stats.status_4xx += 1
                        elif status >= 500:
                            self.stats.status_5xx += 1

                        if status in {429, 500, 502, 503, 504}:
                            if attempt < self.max_retries:
                                retry_after = response.headers.get("Retry-After")
                                try:
                                    wait_s = float(retry_after)
                                except (TypeError, ValueError):
                                    wait_s = min(30.0, 2 ** attempt)

                                await asyncio.sleep(wait_s + random.uniform(0, 0.5))
                                continue

                        if status < 200 or status >= 300:
                            return None

                        if content_type not in {
                            "text/html",
                            "application/xhtml+xml",
                            "application/xml",
                            "text/xml",
                        }:
                            if not (
                                self.allow_documents
                                and content_type == "application/pdf"
                            ):
                                return None

                        # Content-Length bo'lsa oldindan tekshiramiz.
                        content_length = response.headers.get("Content-Length")
                        if content_length:
                            try:
                                if int(content_length) > self.max_response_bytes:
                                    return None
                            except ValueError:
                                pass

                        body = bytearray()

                        async for chunk in response.content.iter_chunked(64 * 1024):
                            body.extend(chunk)
                            if len(body) > self.max_response_bytes:
                                return None

                        # aiohttp charsetni o'zi topishga harakat qiladi.
                        text = body.decode(
                            response.charset or "utf-8",
                            errors="replace",
                        )

                        final_url = canonicalize_url(str(response.url)) or url

                        return status, content_type, text

                except (
                    asyncio.TimeoutError,
                    aiohttp.ClientError,
                    UnicodeError,
                ) as exc:
                    if attempt >= self.max_retries:
                        LOG.debug("fetch failed %s: %s", url, exc)
                        self.stats.errors += 1
                        return None

                    await asyncio.sleep(
                        min(20.0, 2 ** attempt) + random.uniform(0, 0.5)
                    )

                except Exception as exc:
                    LOG.debug("unexpected fetch error %s: %s", url, exc)
                    self.stats.errors += 1
                    return None

        return None

    # --------------------------------------------------------
    # CONTENT QUALITY
    # --------------------------------------------------------

    def content_score(
        self,
        title: str,
        description: str,
        text: str,
        language: str,
        links_count: int,
    ) -> float:
        words = tokenize(text)
        wc = len(words)

        score = 0.0

        if title:
            score += 15
        if description:
            score += 8
        if wc >= 100:
            score += 15
        if wc >= 300:
            score += 15
        if wc >= 800:
            score += 15
        if language != "unknown":
            score += 12
        if language in TURKIC_LANGS:
            score += 10
        if links_count < 200:
            score += 5

        # Juda ko'p takroriy tokenlar spam signal bo'lishi mumkin.
        if wc:
            common = Counter(words).most_common(5)
            repetition = sum(c for _, c in common) / wc
            if repetition > 0.20:
                score -= 20

        return max(0.0, min(100.0, round(score, 2)))

    def importance_score(
        self,
        url: str,
        title: str,
        language: str,
        depth: int,
        content_score: float,
    ) -> float:
        score = content_score * 0.55

        host = hostname_of(url)
        path = urlsplit(url).path.lower()

        if host in self.seed_hosts:
            score += 15

        if language in TURKIC_LANGS:
            score += 10

        if title:
            score += 5

        if any(k in path for k in (
            "/news/", "/news", "/yangilik", "/maqola", "/article",
            "/education", "/ta-lim", "/ilm", "/technology", "/tech",
        )):
            score += 7

        score -= min(depth * 2, 20)

        return max(0.0, min(100.0, round(score, 2)))

    # --------------------------------------------------------
    # SITEMAP
    # --------------------------------------------------------

    async def discover_sitemaps(self, seed_url: str) -> list[str]:
        assert self.session is not None
        assert self.robots is not None

        parts = urlsplit(seed_url)
        origin = f"{parts.scheme}://{parts.netloc}"

        parser, _ = await self.robots.get_policy(seed_url)

        sitemaps = set()

        if parser:
            try:
                for sm in parser.site_maps() or []:
                    c = canonicalize_url(sm)
                    if c:
                        sitemaps.add(c)
            except Exception:
                pass

        # Robots sitemap bo'lmasa ham standart pathlarni tekshirish.
        sitemaps.add(f"{origin}/sitemap.xml")
        sitemaps.add(f"{origin}/sitemap_index.xml")

        return sorted(sitemaps)

    async def read_sitemap(self, sitemap_url: str) -> list[str]:
        assert self.session is not None

        try:
            timeout = aiohttp.ClientTimeout(total=20)
            async with self.session.get(
                sitemap_url,
                timeout=timeout,
                allow_redirects=True,
                max_redirects=5,
            ) as response:
                if response.status != 200:
                    return []

                body = bytearray()
                async for chunk in response.content.iter_chunked(64 * 1024):
                    body.extend(chunk)
                    if len(body) > self.max_response_bytes:
                        return []
                raw = bytes(body)

        except Exception:
            return []

        urls = set()
        try:
            root = ElementTree.fromstring(raw)
        except ElementTree.ParseError:
            LOG.warning("Invalid sitemap XML: %s", sitemap_url)
            return []
        for loc in root.iter():
            if loc.tag.rsplit('}', 1)[-1] == 'loc':
                c = canonicalize_url(normalize_text(loc.text or ''))
                if c:
                    urls.add(c)

        return sorted(urls)

    # --------------------------------------------------------
    # STORAGE
    # --------------------------------------------------------

    async def write_record(self, record: CrawlRecord):
        async with self.write_lock:
            with self.output.open("a", encoding="utf-8") as f:
                f.write(json.dumps(asdict(record), ensure_ascii=False) + "\n")

    # --------------------------------------------------------
    # WORKER
    # --------------------------------------------------------

    async def worker(self, worker_id: int):
        assert self.session is not None

        while True:
            try:
                item = await asyncio.wait_for(self.frontier.get(), timeout=2.0)
            except asyncio.TimeoutError:
                if self.frontier.empty() and not self.active_tasks:
                    return
                continue

            try:
                if len(self.visited) >= self.max_pages:
                    continue

                if item.url in self.visited:
                    continue

                self.visited.add(item.url)
                self.stats.fetched += 1
                self.host_counts[hostname_of(item.url)] += 1

                result = await self.fetch(item.url)
                if not result:
                    continue

                status, content_type, raw = result

                # PDF hozircha storagega qo'yiladi, parsing alohida pipeline uchun.
                if content_type == "application/pdf":
                    record = CrawlRecord(
                        url=item.url,
                        canonical_url=item.url,
                        fetched_at=utc_now(),
                        status=status,
                        content_type=content_type,
                        language="unknown",
                        language_score=0.0,
                        title="",
                        description="",
                        h1="",
                        text="",
                        text_hash=sha256_text(raw[:100000]),
                        word_count=0,
                        content_score=0.0,
                        importance_score=0.0,
                        depth=item.depth,
                        discovered_from=item.discovered_from,
                        links_count=0,
                        out_links=[],
                        content_length=len(raw.encode("utf-8", errors="ignore")),
                    )
                    await self.write_record(record)
                    self.stats.stored += 1
                    continue

                info = self.parser.extract(raw, item.url)

                canonical = info["canonical"] or item.url
                text = info["text"]

                if len(text) < self.min_text_chars:
                    continue

                language, language_score = self.lang_detector.detect(
                    text,
                    info["html_lang"],
                    info["meta_lang"],
                )

                text_hash = sha256_text(text)

                if text_hash in self.content_hashes:
                    self.stats.duplicate_content += 1
                else:
                    self.content_hashes.add(text_hash)

                    c_score = self.content_score(
                        info["title"],
                        info["description"],
                        text,
                        language,
                        len(info["links"]),
                    )

                    i_score = self.importance_score(
                        canonical,
                        info["title"],
                        language,
                        item.depth,
                        c_score,
                    )

                    record = CrawlRecord(
                        url=item.url,
                        canonical_url=canonical,
                        fetched_at=utc_now(),
                        status=status,
                        content_type=content_type,
                        language=language,
                        language_score=language_score,
                        title=info["title"],
                        description=info["description"],
                        h1=info["h1"],
                        text=text,
                        text_hash=text_hash,
                        word_count=len(tokenize(text)),
                        content_score=c_score,
                        importance_score=i_score,
                        depth=item.depth,
                        discovered_from=item.discovered_from,
                        links_count=len(info["links"]),
                        out_links=info["links"][:500],
                        content_length=len(text),
                    )

                    await self.write_record(record)
                    self.stats.stored += 1

                    self.stats.languages[language] = (
                        self.stats.languages.get(language, 0) + 1
                    )

                # Depth limit yo'q.
                # Lekin URL graph cheksiz o'sib ketmasligi uchun global frontier
                # va max_pages/max frontier cap ishlaydi.
                for link in info["links"]:
                    if len(self.visited) + self.frontier.qsize() >= self.max_pages * 20:
                        break

                    await self.enqueue(
                        link,
                        depth=item.depth + 1,
                        discovered_from=canonical,
                    )

            except Exception as exc:
                self.stats.errors += 1
                LOG.exception("worker %s error on %s: %s", worker_id, item.url, exc)
            finally:
                self.frontier.task_done()

    # --------------------------------------------------------
    # RUN
    # --------------------------------------------------------

    async def run(self):
        self.stats.started_at = utc_now()

        self.output.parent.mkdir(parents=True, exist_ok=True)

        connector = PublicTCPConnector(
            limit=self.concurrency,
            limit_per_host=self.per_host_concurrency,
            ttl_dns_cache=300,
            enable_cleanup_closed=True,
        )

        headers = {
            "User-Agent": self.user_agent,
            "Accept": (
                "text/html,application/xhtml+xml,application/xml;q=0.9,"
                "text/plain;q=0.8,*/*;q=0.5"
            ),
            "Accept-Language": "uz, tr, kk, ky, az, tk, ru, en;q=0.8",
        }

        timeout = aiohttp.ClientTimeout(
            total=30,
            connect=10,
            sock_read=25,
        )

        async with aiohttp.ClientSession(
            connector=connector,
            headers=headers,
            timeout=timeout,
        ) as session:
            self.session = session
            self.robots = RobotsManager(
                session,
                self.user_agent,
            )

            # 1) Seeds
            for seed in self.seeds:
                await self.enqueue(seed, depth=0, force=True)

            # 2) Sitemap discovery
            for seed in self.seeds:
                try:
                    sitemaps = await self.discover_sitemaps(seed)

                    for sitemap in sitemaps:
                        urls = await self.read_sitemap(sitemap)

                        for u in urls[: min(5000, self.max_pages * 5)]:
                            await self.enqueue(
                                u,
                                depth=0,
                                discovered_from=sitemap,
                            )
                except Exception as exc:
                    LOG.debug("sitemap discovery failed %s: %s", seed, exc)

            LOG.info(
                "TechnoGO Crawler v%s: %d seed/frontier URLs",
                VERSION,
                self.frontier.qsize(),
            )

            workers = [
                asyncio.create_task(self.worker(i))
                for i in range(self.concurrency)
            ]

            # Workerlar frontierni tugatadi.
            await self.frontier.join()

            # Qolganlarni to'xtatish.
            for task in workers:
                task.cancel()

            await asyncio.gather(*workers, return_exceptions=True)

        self.stats.finished_at = utc_now()
        self.stats.hosts = len(self.host_counts)

        self.output.with_suffix('.stats.json').write_text(
            json.dumps(asdict(self.stats), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        LOG.info(
            "DONE fetched=%d stored=%d errors=%d robots_blocked=%d duplicates=%d hosts=%d",
            self.stats.fetched,
            self.stats.stored,
            self.stats.errors,
            self.stats.robots_blocked,
            self.stats.duplicate_content,
            self.stats.hosts,
        )


# ============================================================
# CLI
# ============================================================

def parse_args():
    parser = argparse.ArgumentParser(
        description="TechnoGO Crawler v3.0"
    )

    parser.add_argument(
        "urls",
        nargs="+",
        help="Boshlang'ich URL'lar",
    )

    parser.add_argument(
        "--max-pages",
        type=int,
        default=1000,
        help="Maksimal saqlanadigan/crawl qilinadigan sahifalar",
    )

    parser.add_argument(
        "--concurrency",
        type=int,
        default=20,
        help="Global parallel requestlar soni",
    )

    parser.add_argument(
        "--per-host",
        type=int,
        default=2,
        help="Har host uchun parallel requestlar",
    )

    parser.add_argument(
        "--delay",
        type=float,
        default=0.75,
        help="Robots delay bo'lmasa ishlatiladigan minimal host delay",
    )

    parser.add_argument(
        "--output",
        default=DEFAULT_OUTPUT,
        help="JSONL chiqish fayli",
    )

    parser.add_argument(
        "--min-text",
        type=int,
        default=180,
        help="Indexga kirishi uchun minimal text belgilar soni",
    )

    parser.add_argument(
        "--allow-documents",
        action="store_true",
        help="PDF/DOC va boshqa document URLlarini frontierga qo'shish",
    )

    parser.add_argument(
        "--debug",
        action="store_true",
        help="Debug log",
    )

    return parser.parse_args()


async def async_main():
    args = parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )

    crawler = TechnoGOCrawler(
        seeds=args.urls,
        output=args.output,
        max_pages=max(1, args.max_pages),
        concurrency=max(1, args.concurrency),
        per_host_concurrency=max(1, args.per_host),
        default_delay=max(0.0, args.delay),
        min_text_chars=max(0, args.min_text),
        allow_documents=args.allow_documents,
    )

    await crawler.run()


if __name__ == "__main__":
    try:
        asyncio.run(async_main())
    except KeyboardInterrupt:
        print("\nTechnoGO Crawler to'xtatildi.")
