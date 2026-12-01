"""Document processing: raw crawled page → index record."""

from __future__ import annotations

import hashlib
import re
from array import array
from dataclasses import dataclass, field
from typing import Any, List, Optional

from tora.document_understanding import (
    _boilerplate_ratio, _spam_score, extract_published_at, host_labels,
    parse_datetime, top_token_share,
)
from tora.language import SUPPORTED, UNKNOWN, detect_language
from tora.semantic import SemanticEncoder, document_text
from tora.text import fold, stable_hash, tokens_of_folded

from searchcore.urls import canonicalize_url, hostname_of

MAX_CONTENT_CHARS = 100_000
MAX_TITLE_CHARS = 500
MAX_DESCRIPTION_CHARS = 2_000
MAX_HEADINGS = 40
LANGUAGE_SAMPLE_CHARS = 4_000

SKETCH_SIZE = 16
SHINGLE_WORDS = 3
MIN_TOKENS_FOR_SKETCH = 30

_SPACE_RE = re.compile(r"\s+")


@dataclass
class RawPage:
    """A fetched page as produced by any crawler."""
    url: str
    title: str = ""
    description: str = ""
    content: str = ""
    headings: List[str] = field(default_factory=list)
    canonical_url: str = ""
    fetched_at: Any = None
    published_at: Any = None
    language_hint: str = ""
    source: str = ""


@dataclass
class IndexDocument:
    url: str
    canonical_url: str
    domain: str
    title: str
    description: str
    headings: List[str]
    content: str
    folded_title: str
    folded_headings: str
    folded_description: str
    folded_content: str
    folded_host: str
    language: str
    language_confidence: float
    content_hash: str
    sketch: Optional[bytes]
    published_at: Optional[str]
    fetched_at: Optional[str]
    title_len: int
    heading_len: int
    description_len: int
    body_len: int
    word_count: int
    unique_word_count: int
    boilerplate_ratio: float
    top_token_share: float
    spam_probability: float
    vector: Optional[bytes]
    source: str


def _clean(text: Any, limit: int) -> str:
    return _SPACE_RE.sub(" ", str(text or "")).strip()[:limit]


def content_sketch(tokens: List[str]) -> Optional[bytes]:
    """
    Bottom-k sketch of the document's word shingles for near-duplicate detection.

    The k smallest shingle hashes are a uniform sample of the shingle set, so
    two sketches estimate the Jaccard resemblance of the full texts.
    """
    if len(tokens) < MIN_TOKENS_FOR_SKETCH:
        return None
    hashes = [stable_hash(t) for t in tokens]
    shingles = {
        ((hashes[i] * 1_000_003 + hashes[i + 1]) * 1_000_003 + hashes[i + 2]) & 0xFFFFFFFF
        for i in range(len(hashes) - SHINGLE_WORDS + 1)
    }
    return array("I", sorted(shingles)[:SKETCH_SIZE]).tobytes()


def sketch_values(blob: Optional[bytes]) -> List[int]:
    if not blob:
        return []
    values = array("I")
    values.frombytes(blob)
    return list(values)


def sketch_resemblance(a: List[int], b: List[int]) -> float:
    """Jaccard estimate from two bottom-k sketches."""
    if not a or not b:
        return 0.0
    k = min(len(a), len(b))
    smallest = sorted(set(a) | set(b))[:k]
    common = set(a) & set(b)
    return sum(1 for value in smallest if value in common) / k


def process_page(page: RawPage, encoder: Optional[SemanticEncoder] = None) -> Optional[IndexDocument]:
    """
    Turn a raw page into an index record, or None if it cannot be indexed
    (unusable URL, or neither a title nor any text).
    """
    url = canonicalize_url(page.url)
    if not url:
        return None
    title = _clean(page.title, MAX_TITLE_CHARS)
    description = _clean(page.description, MAX_DESCRIPTION_CHARS)
    content = _clean(page.content, MAX_CONTENT_CHARS)
    if not title and not content:
        return None
    headings = [h for h in (_clean(h, MAX_TITLE_CHARS) for h in page.headings[:MAX_HEADINGS]) if h]
    domain = hostname_of(url)

    folded_title = fold(title)
    folded_headings = fold(" . ".join(headings))
    folded_description = fold(description)
    folded_content = fold(content)
    body_tokens = tokens_of_folded(folded_content)

    language, confidence = detect_language(f"{title} {description} {content[:LANGUAGE_SAMPLE_CHARS]}")
    hint = (page.language_hint or "").lower().split("-")[0]
    if language == UNKNOWN and hint in SUPPORTED:
        language, confidence = hint, 0.3

    if body_tokens:
        content_hash = hashlib.sha256(" ".join(body_tokens).encode("utf-8")).hexdigest()
    else:
        content_hash = hashlib.sha256(f"empty:{url}".encode("utf-8")).hexdigest()

    words = content.split()
    bp_ratio = _boilerplate_ratio(content)
    top_share = top_token_share(body_tokens)

    published = parse_datetime(page.published_at) or extract_published_at(url, content)
    fetched = parse_datetime(page.fetched_at)

    vector = None
    if encoder is not None:
        vector = encoder.serialize(encoder.encode_document(
            document_text(title, headings, description, content)))

    return IndexDocument(
        url=url,
        canonical_url=canonicalize_url(page.canonical_url) or url,
        domain=domain,
        title=title,
        description=description,
        headings=headings,
        content=content,
        folded_title=folded_title,
        folded_headings=folded_headings,
        folded_description=folded_description,
        folded_content=folded_content,
        folded_host=" ".join(host_labels(url, domain)),
        language=language,
        language_confidence=confidence,
        content_hash=content_hash,
        sketch=content_sketch(body_tokens),
        published_at=published.isoformat() if published else None,
        fetched_at=fetched.isoformat() if fetched else None,
        title_len=len(tokens_of_folded(folded_title)),
        heading_len=len(tokens_of_folded(folded_headings)),
        description_len=len(tokens_of_folded(folded_description)),
        body_len=len(body_tokens),
        word_count=len(words),
        unique_word_count=len({w.lower() for w in words}),
        boilerplate_ratio=bp_ratio,
        top_token_share=top_share,
        spam_probability=_spam_score(content, title, bp_ratio, top_share),
        vector=vector,
        source=page.source,
    )
