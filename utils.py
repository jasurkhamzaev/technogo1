# -*- coding: utf-8 -*-
"""
TechnoGO Utils - Xavfsizlik, Filtrlash va Til Tahlili Moduli
------------------------------------------------------------
- filters.json dagi taqiqlangan so'zlar va domenlar asosida filtrlash
- Safe Search & URL xavfsizligi tekshiruvi
- Natijalarni saralash va tozalash
- Markaziy Osiyo va O'zbek tili aniqlash
"""

from __future__ import annotations

import html
import ipaddress
import json
import os
import re
import urllib.parse
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent
FILTERS_PATH = BASE_DIR / "filters.json"

# SSRF xavfsizligi uchun maxfiy/lokal tarmoqlar
PRIVATE_NETWORKS = [
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fe80::/10"),
    ipaddress.ip_network("fc00::/7"),
]

# O'zbek tili marker so'zlari
UZBEK_MARKER_WORDS = {
    "va", "bilan", "uchun", "haqida", "bo'lgan", "bo'ladi", "qilish",
    "kerak", "mumkin", "shu", "bu", "har", "bir", "esa", "ham", "yoki",
    "lekin", "chunki", "qachon", "qanday", "nima", "yana", "juda",
    "hamma", "boshqa", "yangi", "katta", "kichik", "yaxshi", "ko'p",
    "qiladi", "beradi", "oladi", "keladi", "ketadi", "turadi",
    "ko'radi", "aytadi", "biladi", "ishlaydi", "o'qiydi",
    "sahifa", "yangilik", "yangiliklar", "maqola", "xabar", "xabarlar",
    "ma'lumot", "axborot", "o'zbekiston", "toshkent", "respublika",
}

UZBEK_APOSTROPHE_PATTERN = re.compile(r"[oOgG]['\u2018\u2019\u02BB\u0060\u02BC]")
UZBEK_CYRILLIC_PATTERN = re.compile(r"[ўғқҳЎҒҚҲ]")
RUSSIAN_SPECIFIC_PATTERN = re.compile(r"[ыэъщцЫЭЪЩЦ]")


# =====================================================================
# 1. FILTERS YUKLASH VA TAYYORLASH
# =====================================================================

def load_filters() -> tuple[set[str], list[str], list[str]]:
    """filters.json faylini xavfsiz yuklaydi."""
    banned_domains: set[str] = set()
    single_word_keywords: list[str] = []
    phrase_keywords: list[str] = []

    fallback_keywords = [
        "porn", "sex", "porno", "xxx", "xvideos", "sexvideo", "brazzers",
        "erotika", "seks", "порно", "секс", "эротика", "сиськи", "член",
        "1xbet", "mostbet", "melbet", "pin-up", "casino", "vulkan",
        "terror", "terrorizm", "isis", "isid", "bomb", "vzriv"
    ]
    fallback_domains = [
        "pornhub.com", "xvideos.com", "xnxx.com", "redtube.com",
        "brazzers.com", "1xbet.com", "mostbet.com", "melbet.com",
        "pin-up.bet", "vulcan.com"
    ]

    raw_keywords: list[str] = []
    raw_domains: list[str] = []

    if FILTERS_PATH.exists():
        try:
            with open(FILTERS_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                raw_keywords = data.get("keywords", [])
                raw_domains = data.get("domains", [])
        except Exception as e:
            print(f"[!] filters.json o'qishda ogohlantirish: {e}")

    if not raw_keywords:
        raw_keywords = fallback_keywords
    if not raw_domains:
        raw_domains = fallback_domains

    for d in raw_domains:
        clean_d = d.strip().lower()
        clean_d = re.sub(r"^https?://", "", clean_d).split("/")[0]
        if clean_d:
            banned_domains.add(clean_d)

    for k in raw_keywords:
        clean_k = k.strip().lower()
        if not clean_k:
            continue
        if " " in clean_k or "-" in clean_k:
            phrase_keywords.append(clean_k)
        else:
            single_word_keywords.append(clean_k)

    return banned_domains, single_word_keywords, phrase_keywords


BANNED_DOMAINS, _SINGLE_WORDS, BANNED_PHRASES = load_filters()

# Bitta so'zli kalitlar uchun qat'iy chegarali Regex (so'z ichidagi tasodifiy harflarga tegmaslik uchun)
if _SINGLE_WORDS:
    # Unicode harflar va raqamlar chegarasi (Lotin va Kirill to'liq qamrab olinadi)
    pattern = r"(?<![a-zA-Z0-9\u0400-\u04ff])(?:" + "|".join(re.escape(w) for w in _SINGLE_WORDS) + r")(?![a-zA-Z0-9\u0400-\u04ff])"
    BANNED_WORDS_REGEX = re.compile(pattern, re.IGNORECASE)
else:
    BANNED_WORDS_REGEX = None


# =====================================================================
# 2. XAVFSIZLIK VA FILTRLASH FUNKSIYALARI
# =====================================================================

def is_safe_url(url: str) -> bool:
    """
    URL taqiqlangan yoki xavfli domen/manzil emasligini tekshiradi.
    - filters.json dagi taqiqlangan domenlar (porn, stavka va h.k.)
    - SSRF va lokal IP manzillar
    - Tor / Darknet (.onion)
    """
    if not url or not isinstance(url, str):
        return False

    url_clean = url.strip()
    if len(url_clean) > 2048:
        return False

    try:
        parsed = urllib.parse.urlparse(url_clean)
        hostname = (parsed.hostname or "").lower().strip()
        if not hostname:
            return False

        # 1. Darknet / .onion
        if hostname.endswith(".onion") or ".onion." in hostname:
            return False

        # 2. Localhost va SSRF private tarmoqlar
        if hostname in {"localhost", "127.0.0.1", "0.0.0.0", "::1"}:
            return False
        try:
            ip = ipaddress.ip_address(hostname)
            for net in PRIVATE_NETWORKS:
                if ip in net:
                    return False
        except ValueError:
            pass

        # 3. filters.json dagi taqiqlangan domenlar
        for banned in BANNED_DOMAINS:
            if hostname == banned or hostname.endswith("." + banned):
                return False

        # 4. Asosiy xavfli kalit so'zlarni domenda tekshirish
        url_lower = url_clean.lower()
        suspicious_domain_tokens = ["pornhub", "xvideos", "brazzers", "1xbet", "mostbet", "melbet", "pin-up", "vulcan"]
        if any(token in hostname for token in suspicious_domain_tokens):
            return False

        return True
    except Exception:
        return False


def is_safe_content(text: str) -> bool:
    """
    Matnda taqiqlangan kontent (pornografiya, terrorizm, qimor, xakerlik)
    mavjud emasligini tekshiradi.
    """
    if not text or not isinstance(text, str):
        return True

    text_lower = text.lower()

    # 1. Ko'p so'zli iboralarni tekshirish (masalan: "mod apk", "skachat porn")
    for phrase in BANNED_PHRASES:
        if phrase in text_lower:
            return False

    # 2. Bitta so'zli kalit so'zlarni regex orqali chegaralangan holda tekshirish
    if BANNED_WORDS_REGEX and BANNED_WORDS_REGEX.search(text_lower):
        return False

    return True


def filter_search_results(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Qidiruv natijalari ro'yxatidan xavfsiz bo'lmagan natijalarni olib tashlaydi.
    """
    if not results or not isinstance(results, list):
        return []

    safe_results = []
    for r in results:
        if not isinstance(r, dict):
            continue

        url = r.get("url") or r.get("link") or ""
        title = r.get("title") or ""
        desc = r.get("description") or ""
        preview = r.get("content_preview") or r.get("snippet") or ""

        # URL xavfsiz bo'lishi shart
        if not is_safe_url(url):
            continue

        # Sarlavha xavfsiz bo'lishi shart
        if not is_safe_content(title):
            continue

        # Tavsif va preview xavfsiz bo'lishi shart
        if desc and not is_safe_content(desc):
            continue
        if preview and not is_safe_content(preview):
            continue

        safe_results.append(r)

    return safe_results


# =====================================================================
# 3. MATN VA TIL TAHLILI FUNKSIYALARI
# =====================================================================

def clean_html(text: str) -> str:
    """HTML teglar va ortiqcha bo'shliqlardan tozalash."""
    if not text or not isinstance(text, str):
        return ""
    # HTML entities dekodlash
    text = html.unescape(text)
    # Teglarni tozalash
    text = re.sub(r"<[^>]*>", " ", text)
    # Ko'p bo'shliqlarni bitta bo'shliqqa aylantirish
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def detect_language(text: str) -> str:
    """
    Matn tilini aniqlaydi: 'uz' (O'zbekcha), 'ru' (Ruscha), 'en' (Inglizcha).
    """
    if not text or not isinstance(text, str):
        return "uz"

    text_lower = text.lower()

    # O'zbekcha apostrofli harflar
    if UZBEK_APOSTROPHE_PATTERN.search(text):
        return "uz"

    # O'zbekcha o'ziga xos kirill harflari (ў, ғ, қ, ҳ)
    if UZBEK_CYRILLIC_PATTERN.search(text):
        return "uz"

    # O'zbekcha marker so'zlari
    words = set(re.findall(r"[a-zA-Z\u0400-\u04ff']+", text_lower))
    uz_matches = len(words.intersection(UZBEK_MARKER_WORDS))
    if uz_matches >= 2:
        return "uz"

    # Ruscha o'ziga xos harflar
    if RUSSIAN_SPECIFIC_PATTERN.search(text):
        return "ru"

    # Inglizcha umumiy so'zlar
    en_words = {"the", "and", "is", "in", "to", "of", "for", "with", "this", "that"}
    if len(words.intersection(en_words)) >= 3:
        return "en"

    # Agar kirill harflari ko'p bo'lsa -> ru
    cyr_count = len(re.findall(r"[\u0400-\u04ff]", text))
    lat_count = len(re.findall(r"[a-zA-Z]", text))
    if cyr_count > lat_count:
        return "ru"

    return "uz"


def is_central_asia_content(html_str: str, text: str, url: str = "") -> bool:
    """
    Kontent yoki sayt Markaziy Osiyo (O'zbekiston, Qozog'iston va h.k.)
    mintaqasiga tegishli yoki mos kelishini tekshiradi.
    """
    # 1. URL TLD tekshiruvi (.uz, .kz, .kg, .tj, .tm)
    if url:
        try:
            parsed = urllib.parse.urlparse(url)
            host = (parsed.hostname or "").lower()
            if any(host.endswith(tld) for tld in [".uz", ".kz", ".kg", ".tj", ".tm"]):
                return True
        except Exception:
            pass

    full_text = f"{text} {html_str}".lower()

    # 2. Markaziy Osiyo geografik va mazmuniy markerlari
    ca_keywords = [
        "o'zbekiston", "узбекистан", "toshkent", "ташкент", "samarqand", "самарканд",
        "buxoro", "бухара", "namangan", "наманган", "andijon", "андижан",
        "farg'ona", "фергана", "nukus", "нукус", "qoraqalpog'iston",
        "qozog'iston", "казахстан", "qirg'iziston", "кыргызстан",
        "tojikiston", "таджикистан", "turkmaniston", "туркменистан",
        "markaziy osiyo", "центральная азия", "central asia"
    ]
    if any(kw in full_text for kw in ca_keywords):
        return True

    # 3. O'zbek tili markerlari
    if detect_language(text) == "uz":
        return True

    return True
