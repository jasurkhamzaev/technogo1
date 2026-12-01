"""
tora.query_understanding — Query analysis module
=================================================
Parses and enriches a raw search query before it is matched against the index.

Components
----------
* Language detection  — what language is the query written in?
* Tokenisation        — folded (script-independent) token list.
* Intent classifier   — navigational / informational / news / factual.
* Entity extractor    — proper nouns, dates, numbers.
* Query expansion     — stems used as prefix patterns for inflected forms.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import List

from tora.language import UNKNOWN, detect_language as _detect_language
from tora.text import fold, fold_tokens, stem


# ─────────────────────────────────────────────────────────────────────────────
# Constants
# ─────────────────────────────────────────────────────────────────────────────

def _roots(*words: str) -> tuple[str, ...]:
    return tuple(sorted({fold(w) for w in words}))


# Folded word roots; a query token matches when it starts with a root.
_NEWS_ROOTS = _roots(
    "yangilik", "xabar", "bugun", "kecha", "hozir", "so'nggi",
    "news", "today", "yesterday", "latest", "breaking",
    "новост", "сегодня", "сейчас", "последн", "вчера",
    "haber", "bugün", "xəbər", "жаңалық", "жаңылык", "бүгін", "бүгүн", "habar",
)
_NAV_ROOTS = _roots(
    "sayt", "site", "website", "сайт", "official", "официальн", "rasmiy",
    "login", "kirish", "homepage",
)
# Question words are matched exactly: as prefixes they would collide with
# ordinary words ("kim" / "kimyo", "how" / "however").
_FACT_WORDS = frozenset(_roots(
    "nima", "kim", "qachon", "qanday", "necha", "qancha", "qayerda", "nega",
    "what", "who", "when", "how", "where", "why",
    "что", "кто", "когда", "где", "сколько", "почему", "как",
    "nedir", "kimdir", "nerede", "kaç", "қанша", "қашан", "канча", "качан",
))
_TIMELESS_ROOTS = _roots(
    "tarix", "history", "historic", "истори", "klassik", "classic",
    "definition", "ta'rif", "tarih", "тарых", "тарих",
)

_HOST_RE = re.compile(r"\b((?:[a-z0-9-]+\.)+[a-z]{2,})\b", re.IGNORECASE)
_NUMBER_RE = re.compile(r"\d+")


def _has_root(tokens: List[str], roots: tuple[str, ...]) -> bool:
    return any(token.startswith(roots) for token in tokens)


# ─────────────────────────────────────────────────────────────────────────────
# Data classes
# ─────────────────────────────────────────────────────────────────────────────

class QueryIntent(str, Enum):
    """Coarse intent classification for a search query."""
    NAVIGATIONAL  = "navigational"   # User wants a specific URL / domain
    INFORMATIONAL = "informational"  # General knowledge need
    NEWS          = "news"           # Fresh / time-sensitive information
    FACTUAL       = "factual"        # Looking for a specific fact / answer


@dataclass
class QueryUnderstanding:
    """
    Fully analysed query ready for retrieval and ranking.

    Attributes
    ----------
    raw_query      : Original, unmodified query string.
    language       : ISO 639-1 language code, or ``und`` when unknown.
    tokens         : Folded tokens (duplicates removed, order kept).
    intent         : Coarse intent classification.
    entities       : Detected entities (proper nouns, dates, numbers).
    expanded_tokens: Stem of each token, aligned with ``tokens``.
    freshness_need : 0.0 (timeless) … 1.0 (extremely time-sensitive).
    host_hint      : Host name written in the query (``kun.uz``), if any.
    """
    raw_query:       str
    language:        str                   = UNKNOWN
    tokens:          List[str]             = field(default_factory=list)
    intent:          QueryIntent           = QueryIntent.INFORMATIONAL
    entities:        List[str]             = field(default_factory=list)
    expanded_tokens: List[str]             = field(default_factory=list)
    freshness_need:  float                 = 0.2
    language_confidence: float             = 0.0
    host_hint:       str                   = ""

    @property
    def stems(self) -> List[str]:
        """Stem per token; falls back to the tokens for hand-built queries."""
        if len(self.expanded_tokens) == len(self.tokens):
            return self.expanded_tokens
        return [stem(t) for t in self.tokens]

    @property
    def numbers(self) -> List[str]:
        return [t for t in self.tokens if t.isdigit()]


# ─────────────────────────────────────────────────────────────────────────────
# Core functions
# ─────────────────────────────────────────────────────────────────────────────

def detect_language(text: str) -> str:
    """Language code of *text* (``und`` when there is no evidence)."""
    return _detect_language(text)[0]


def tokenize(text: str) -> List[str]:
    """
    Return a deduplicated list of folded tokens (see ``tora.text.fold``).

    Single-character tokens are dropped unless they are digits.
    """
    seen: set[str] = set()
    tokens: List[str] = []
    for token in fold_tokens(text):
        if (len(token) >= 2 or token.isdigit()) and token not in seen:
            seen.add(token)
            tokens.append(token)
    return tokens


def classify_intent(tokens: List[str], raw_query: str) -> QueryIntent:
    """
    Classify the query into one of four coarse intent categories.

    Rule-based; replace with a trained classifier once labelled data exists.
    """
    if _HOST_RE.search(raw_query) or _has_root(tokens, _NAV_ROOTS):
        return QueryIntent.NAVIGATIONAL
    if _has_root(tokens, _NEWS_ROOTS):
        return QueryIntent.NEWS
    if _FACT_WORDS.intersection(tokens) or raw_query.rstrip().endswith("?"):
        return QueryIntent.FACTUAL
    return QueryIntent.INFORMATIONAL


def extract_entities(text: str) -> List[str]:
    """
    Lightweight entity extractor.

    Extracts capitalised word sequences (likely proper nouns), years and
    full dates.  Returns a deduplicated list in order of appearance.
    """
    entities: List[str] = re.findall(
        r"[A-ZА-ЯЁЎҚҒҲӘІҢӨҮҰ][\w'\u02bb\u2018\u2019]+(?:\s[A-ZА-ЯЁЎҚҒҲӘІҢӨҮҰ][\w'\u02bb\u2018\u2019]+)*",
        text,
    )
    entities.extend(re.findall(r"\b(?:19|20)\d{2}\b", text))
    entities.extend(re.findall(r"\b\d{1,2}[.\-/]\d{1,2}[.\-/]\d{2,4}\b", text))

    seen: set[str] = set()
    unique: List[str] = []
    for entity in entities:
        if entity not in seen:
            seen.add(entity)
            unique.append(entity)
    return unique


def expand_query(tokens: List[str], language: str) -> List[str]:
    """
    Return the stem of every token, aligned with *tokens*.

    Stems act as prefix patterns, so ``iqtisodiyoti`` also retrieves
    ``iqtisodiyot`` and ``iqtisodiyotini``.  Synonym expansion is not
    implemented.
    """
    return [stem(token) for token in tokens]


def estimate_freshness_need(intent: QueryIntent, tokens: List[str]) -> float:
    """
    Return a 0.0–1.0 score representing how time-sensitive the query is.

    0.0  → timeless (history, science, biographies)
    1.0  → extremely time-sensitive (breaking news, "today", "now")
    """
    if intent == QueryIntent.NEWS:
        return 0.9
    if _has_root(tokens, _TIMELESS_ROOTS):
        return 0.05
    if intent == QueryIntent.NAVIGATIONAL:
        return 0.1
    if intent == QueryIntent.FACTUAL:
        return 0.3
    return 0.2


# ─────────────────────────────────────────────────────────────────────────────
# Main entry point
# ─────────────────────────────────────────────────────────────────────────────

def analyse_query(raw_query: str) -> QueryUnderstanding:
    """Full query analysis pipeline."""
    language, confidence = _detect_language(raw_query)
    tokens   = tokenize(raw_query)
    intent   = classify_intent(tokens, raw_query)
    host     = _HOST_RE.search(raw_query)

    return QueryUnderstanding(
        raw_query           = raw_query,
        language            = language,
        language_confidence = confidence,
        tokens              = tokens,
        intent              = intent,
        entities            = extract_entities(raw_query),
        expanded_tokens     = expand_query(tokens, language),
        freshness_need      = estimate_freshness_need(intent, tokens),
        host_hint           = host.group(1).lower().removeprefix("www.") if host else "",
    )
