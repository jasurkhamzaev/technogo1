"""
tora.document_understanding — Document analysis module
======================================================
Turns a document record into the structured form TORA scores.

A record may come straight from a crawler (raw text only) or from the
TechnoGO index, which stores the expensive parts precomputed (folded text,
language, quality features, duplicate role).  Precomputed values are used
when present; everything else is derived here, so both paths produce the
same ``DocumentUnderstanding``.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import urlsplit

from tora.language import UNKNOWN, detect_language
from tora.query_understanding import extract_entities
from tora.text import fold_tokens, tokens_of_folded


# ─────────────────────────────────────────────────────────────────────────────
# Regex helpers
# ─────────────────────────────────────────────────────────────────────────────

_BOILERPLATE_RE  = re.compile(
    r"(copyright|all rights reserved|cookie|privacy policy|terms of service"
    r"|©|\bads?\b|advertisement|subscribe|follow us|share this)",
    re.IGNORECASE,
)

# The same word four or more times in a row (keyword stuffing).
_REPEATED_PHRASE_RE = re.compile(r"\b(\w{3,})\b(?:\W+\1\b){3,}", re.IGNORECASE)

_ISO_DATE_RE   = re.compile(r"\b((?:19|20)\d{2})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2}))?")
_HUMAN_DATE_RE = re.compile(r"\b(\d{1,2})[./](\d{1,2})[./]((?:19|20)\d{2})\b")
_URL_DATE_RE   = re.compile(r"/((?:19|20)\d{2})/(\d{1,2})/(\d{1,2})(?:/|$)")

# Body text beyond this many tokens does not change ranking decisions enough
# to justify the per-query cost of scanning it.
MAX_BODY_TOKENS = 4000
DATE_SCAN_CHARS = 400
MIN_WORDS_FOR_REPETITION = 8
MIN_UNIX_TIMESTAMP = 100_000_000   # 1973-03-03
EARLIEST_PLAUSIBLE_YEAR = 1995

DUP_CANONICAL = "canonical"
DUP_EXACT = "exact_duplicate"
DUP_NEAR = "near_duplicate"
DUP_SYNDICATED = "syndicated"


# ─────────────────────────────────────────────────────────────────────────────
# Data class
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class DocumentUnderstanding:
    """Structured representation of a document ready for TORA scoring."""
    # ── Identity ──────────────────────────────────────────────────────────────
    url:         str
    domain:      str                   = ""
    is_verified: bool                  = False

    # ── Language ──────────────────────────────────────────────────────────────
    language: str = UNKNOWN
    language_confidence: float = 0.0

    # ── Text fields ───────────────────────────────────────────────────────────
    title:       str            = ""
    description: str            = ""
    body:        str            = ""
    headings:    List[str]      = field(default_factory=list)
    entities:    List[str]      = field(default_factory=list)

    # ── Folded tokens per field (with repeats, in order) ──────────────────────
    title_tokens:       List[str] = field(default_factory=list)
    heading_tokens:     List[str] = field(default_factory=list)
    description_tokens: List[str] = field(default_factory=list)
    body_tokens:        List[str] = field(default_factory=list)
    host_tokens:        List[str] = field(default_factory=list)

    # ── Quality signals ───────────────────────────────────────────────────────
    word_count:         int   = 0
    unique_word_count:  int   = 0
    heading_count:      int   = 0
    boilerplate_ratio:  float = 0.0   # 0.0 = clean, 1.0 = all boilerplate
    top_token_share:    float = 0.0   # share of the single most frequent word
    repeated_phrase:    bool  = False
    spam_probability:   float = 0.0   # 0.0 = clean, 1.0 = likely spam
    source_reliability: Optional[float] = None   # None = not measured

    # ── Duplicates ────────────────────────────────────────────────────────────
    dup_cluster: Optional[int] = None
    dup_role:    str = DUP_CANONICAL

    # ── Freshness ─────────────────────────────────────────────────────────────
    fetched_at:       Optional[datetime] = None
    published_at:     Optional[datetime] = None
    age_days:         float = 9999.0   # days since publication, else since fetch
    age_is_published: bool  = False    # False → age_days is only a crawl date

    # ── Semantic ──────────────────────────────────────────────────────────────
    vector: Any = None   # precomputed encoder output, if the index stored one

    @property
    def path_depth(self) -> int:
        return len([p for p in urlsplit(self.url).path.split("/") if p])


# ─────────────────────────────────────────────────────────────────────────────
# Helper functions
# ─────────────────────────────────────────────────────────────────────────────

def parse_datetime(raw: Any) -> Optional[datetime]:
    """Parse ISO-8601 strings and Unix timestamps into an aware UTC datetime."""
    if raw is None or raw == "":
        return None
    if isinstance(raw, datetime):
        return raw if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
    text = str(raw).strip()
    try:
        seconds = float(text)
    except ValueError:
        seconds = None
    if seconds is not None:
        # Bare numbers below this are years or counters, not Unix timestamps.
        if seconds < MIN_UNIX_TIMESTAMP:
            return None
        try:
            return datetime.fromtimestamp(seconds, tz=timezone.utc)
        except (OverflowError, OSError):
            return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _plausible_date(year: int, month: int, day: int, now: datetime) -> Optional[datetime]:
    try:
        candidate = datetime(year, month, day, tzinfo=timezone.utc)
    except ValueError:
        return None
    if year < EARLIEST_PLAUSIBLE_YEAR or candidate > now + timedelta(days=1):
        return None
    return candidate


def extract_published_at(url: str, text: str, now: Optional[datetime] = None) -> Optional[datetime]:
    """
    Best-effort publication date from the URL path or the start of the text.

    News sites commonly encode the date in the URL (``/2026/08/29/``) or print
    it right under the headline (``4.05.2021 20:59``).  Dates in the future or
    before ``EARLIEST_PLAUSIBLE_YEAR`` are rejected.
    """
    now = now or datetime.now(timezone.utc)
    match = _URL_DATE_RE.search(url)
    if match:
        found = _plausible_date(int(match[1]), int(match[2]), int(match[3]), now)
        if found:
            return found
    head = text[:DATE_SCAN_CHARS]
    match = _ISO_DATE_RE.search(head)
    if match:
        found = _plausible_date(int(match[1]), int(match[2]), int(match[3]), now)
        if found:
            return found
    match = _HUMAN_DATE_RE.search(head)
    if match:
        return _plausible_date(int(match[3]), int(match[2]), int(match[1]), now)
    return None


def host_labels(url: str, domain: str = "") -> List[str]:
    """Folded host name labels without ``www`` (``www.kun.uz`` → ``[kun, uz]``)."""
    host = (domain or urlsplit(url).hostname or "").lower()
    return [label for label in fold_tokens(host.replace(".", " ")) if label != "www"]


def _boilerplate_ratio(text: str) -> float:
    """Fraction of words that look like boilerplate / navigation text."""
    words = text.split() if text else []
    if not words:
        return 0.0
    bp_count = sum(1 for w in words if _BOILERPLATE_RE.search(w))
    return min(bp_count / len(words), 1.0)


def top_token_share(tokens: List[str]) -> float:
    """Share of all words taken by the single most frequent word."""
    if len(tokens) < MIN_WORDS_FOR_REPETITION:
        return 0.0
    return Counter(tokens).most_common(1)[0][1] / len(tokens)


def _spam_score(text: str, title: str, boilerplate_ratio: float, top_share: float = 0.0) -> float:
    """
    Heuristic spam probability in [0, 1].

    Signals: very short content, boilerplate-heavy text, the same word
    repeated back to back, and one word dominating the whole document.
    """
    score = 0.0
    if len(text.split()) < 30:
        score += 0.3
    if boilerplate_ratio > 0.3:
        score += 0.3
    if _REPEATED_PHRASE_RE.search(text[:20000]):
        score += 0.3
    if top_share > 0.15:
        score += min(0.4, top_share)
    return min(score, 1.0)


def _as_list(value: Any) -> List[str]:
    if not value:
        return []
    if isinstance(value, (list, tuple)):
        return [str(v) for v in value if v]
    try:
        parsed = json.loads(value)
    except (TypeError, ValueError):
        return [str(value)]
    return [str(v) for v in parsed if v] if isinstance(parsed, list) else []


# ─────────────────────────────────────────────────────────────────────────────
# Main entry point
# ─────────────────────────────────────────────────────────────────────────────

def analyse_document(raw: Dict[str, Any]) -> DocumentUnderstanding:
    """
    Build a DocumentUnderstanding from a record dictionary.

    Required keys: none (missing text fields default to empty).  Recognised
    keys: ``url, domain, title, description, content, headings, fetched_at,
    published_at, language`` plus the precomputed index fields
    ``folded_title, folded_headings, folded_description, folded_content,
    word_count, unique_word_count, boilerplate_ratio, top_token_share,
    spam_probability, source_reliability, dup_cluster, dup_role, vector``.
    """
    url         = str(raw.get("url", "") or "")
    domain      = str(raw.get("domain", "") or "") or (urlsplit(url).hostname or "")
    title       = str(raw.get("title", "") or "")
    description = str(raw.get("description", "") or "")
    body        = str(raw.get("content", "") or "")
    headings    = _as_list(raw.get("headings"))

    def tokens(folded_key: str, text: str) -> List[str]:
        folded = raw.get(folded_key)
        return tokens_of_folded(folded) if folded is not None else fold_tokens(text)

    title_tokens       = tokens("folded_title", title)
    heading_tokens     = tokens("folded_headings", " ".join(headings))
    description_tokens = tokens("folded_description", description)
    body_tokens        = tokens("folded_content", body)[:MAX_BODY_TOKENS]

    language = raw.get("language")
    confidence = float(raw.get("language_confidence") or 0.0)
    if not language:
        language, confidence = detect_language(f"{title} {description} {body[:2000]}")

    word_count = raw.get("word_count")
    if word_count is None:
        word_count = len(body.split())
    unique_word_count = raw.get("unique_word_count")
    if unique_word_count is None:
        unique_word_count = len({w.lower() for w in body.split()})
    bp_ratio = raw.get("boilerplate_ratio")
    if bp_ratio is None:
        bp_ratio = _boilerplate_ratio(body)
    top_share = raw.get("top_token_share")
    if top_share is None:
        top_share = top_token_share(body_tokens)
    spam_prob = raw.get("spam_probability")
    if spam_prob is None:
        spam_prob = _spam_score(body, title, bp_ratio, top_share)

    now = datetime.now(timezone.utc)
    fetched_at   = parse_datetime(raw.get("fetched_at"))
    published_at = parse_datetime(raw.get("published_at")) or extract_published_at(url, body, now)
    reference    = published_at or fetched_at
    age_days     = max((now - reference).total_seconds() / 86400.0, 0.0) if reference else 9999.0

    reliability = raw.get("source_reliability")

    return DocumentUnderstanding(
        url                 = url,
        domain              = domain,
        is_verified         = bool(raw.get("is_verified", False)),
        language            = str(language),
        language_confidence = confidence,
        title               = title,
        description         = description,
        body                = body,
        headings            = headings,
        entities            = extract_entities(f"{title} {description}"),
        title_tokens        = title_tokens,
        heading_tokens      = heading_tokens,
        description_tokens  = description_tokens,
        body_tokens         = body_tokens,
        host_tokens         = host_labels(url, domain),
        word_count          = int(word_count),
        unique_word_count   = int(unique_word_count),
        heading_count       = len(headings),
        boilerplate_ratio   = float(bp_ratio),
        top_token_share     = float(top_share),
        repeated_phrase     = bool(_REPEATED_PHRASE_RE.search(body[:20000])),
        spam_probability    = float(spam_prob),
        source_reliability  = float(reliability) if reliability is not None else None,
        dup_cluster         = raw.get("dup_cluster"),
        dup_role            = str(raw.get("dup_role") or DUP_CANONICAL),
        fetched_at          = fetched_at,
        published_at        = published_at,
        age_days            = age_days,
        age_is_published    = published_at is not None,
        vector              = raw.get("vector"),
    )
