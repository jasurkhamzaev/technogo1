"""
tora.text — shared text normalisation for indexing and querying
===============================================================
Everything that must behave identically at index time and at query time
lives here: script folding, tokenisation, light stemming and character
n-grams.

Folding
-------
TechnoGO's target languages are written in several scripts (Uzbek alone is
written in both Latin and Cyrillic).  ``fold`` maps text to one canonical
lower-case Latin form so that ``Ўзбекистон``, ``O‘zbekiston`` and
``ozbekiston`` become the same token, and ``Узбекистан`` matches
``Uzbekistan``.  It is a matching key, not a linguistically exact
transliteration.
"""

from __future__ import annotations

import re
import unicodedata
import zlib
from functools import lru_cache
from typing import Dict, Iterable, List

APOSTROPHES = "'\u02bb\u02bc\u2018\u2019`\u00b4\u02b9\u02c8"

_CYRILLIC_TO_LATIN: Dict[str, str] = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo",
    "ж": "j", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
    "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
    "ф": "f", "х": "x", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "",
    "ы": "i", "ь": "", "э": "e", "ю": "yu", "я": "ya",
    # Uzbek / Tajik
    "ў": "o", "қ": "q", "ғ": "g", "ҳ": "h", "ӣ": "i", "ӯ": "u", "ҷ": "j",
    # Kazakh / Kyrgyz
    "ә": "a", "і": "i", "ң": "n", "ө": "o", "ү": "u", "ұ": "u", "һ": "h",
    # Ukrainian / Belarusian leftovers
    "є": "e", "ї": "i", "ґ": "g",
}

_LATIN_SPECIAL: Dict[str, str] = {
    "ç": "ch", "ş": "sh", "ğ": "g", "ı": "i", "ə": "a", "ň": "n",
    "ý": "y", "ž": "j", "ß": "ss", "æ": "ae", "ø": "o", "đ": "d", "ł": "l",
}

_FOLD_TABLE = {ord(k): v for k, v in {**_CYRILLIC_TO_LATIN, **_LATIN_SPECIAL}.items()}
_FOLD_TABLE.update({ord(ch): "" for ch in APOSTROPHES})

_TOKEN_RE = re.compile(r"[^\W_]+")


def fold(text: str) -> str:
    """Return the canonical lower-case, single-script matching form of *text*."""
    if not text:
        return ""
    text = text.lower().translate(_FOLD_TABLE)
    if text.isascii():
        return text
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def fold_tokens(text: str) -> List[str]:
    """Folded tokens of *text*, in order, with repeats (for term frequencies)."""
    return _TOKEN_RE.findall(fold(text))


def tokens_of_folded(folded: str) -> List[str]:
    """Tokenise text that is already folded (e.g. read back from the index)."""
    return _TOKEN_RE.findall(folded)


# Suffixes are in folded form.  Turkic case/plural/possessive endings and the
# most frequent Russian inflections; ordered longest-first at import time.
_SUFFIXES = sorted({
    "larining", "larimiz", "laringiz", "larini", "lariga", "larida", "laridan",
    "larning", "lardan", "larga", "larda", "larni", "lari", "lar",
    "ining", "idagi", "idan", "ini", "iga", "ida",
    "sining", "sidan", "sini", "siga", "sida",
    "ning", "dagi", "dan", "ga", "da", "ni", "si",
    "ler", "leri", "nin", "nyn", "din", "den", "de", "ge",
    "iyami", "yami", "ami", "iyax", "yax", "ax",
    "ogo", "ego", "omu", "emu", "imi", "ix", "iy", "oy", "aya", "oe", "ie",
    "iya", "ii", "iyu", "iey", "ov", "ev", "om", "em",
    "ya", "yu", "a", "i", "e", "u", "o", "y", "s",
}, key=len, reverse=True)

MIN_STEM_LENGTH = 4


@lru_cache(maxsize=50_000)
def stem(token: str) -> str:
    """
    Conservative suffix stripper for folded tokens.

    Removes at most one inflectional ending and never shortens a word below
    ``MIN_STEM_LENGTH`` characters, so the result is safe to use as a prefix
    pattern (``iqtisodiyoti`` → ``iqtisodiyot``, ``inflyatsii`` → ``inflyats``).
    Tokens containing digits are returned unchanged.
    """
    if len(token) <= MIN_STEM_LENGTH or not token.isalpha():
        return token
    for suffix in _SUFFIXES:
        if token.endswith(suffix) and len(token) - len(suffix) >= MIN_STEM_LENGTH:
            return token[: -len(suffix)]
    return token


def char_ngrams(tokens: Iterable[str], sizes: tuple[int, ...] = (3, 4)) -> List[str]:
    """Boundary-marked character n-grams of each token (``<uzb``, ``ist>`` …)."""
    grams: List[str] = []
    for token in tokens:
        marked = f"<{token}>"
        for size in sizes:
            if len(marked) < size:
                continue
            grams.extend(marked[i:i + size] for i in range(len(marked) - size + 1))
    return grams


@lru_cache(maxsize=32768)
def stable_hash(text: str) -> int:
    """Process-independent 32-bit hash (Python's ``hash`` is salted per run)."""
    return zlib.crc32(text.encode("utf-8"))
