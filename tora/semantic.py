"""
tora.semantic — Semantic relevance scoring
==========================================
A pluggable similarity layer behind the ``SemanticEncoder`` interface, so
that TORA never depends on one specific model.

Encoders
--------
``HashedNgramEncoder``  (default, no dependencies)
    Represents text by the set of hashed character n-grams of its folded
    words.  It is *not* a neural embedding: it captures spelling variants,
    inflection, transliteration and typos (``Toshkent`` / ``Ташкент`` /
    ``toshkentda``), not synonyms or paraphrases.

``SentenceTransformerEncoder``  (optional)
    Wraps a multilingual sentence-transformers model.  Enable it by
    installing ``sentence-transformers`` and setting
    ``TECHNOGO_SEMANTIC_MODEL`` to a model name.

``NullSemanticEncoder``
    Disables the semantic signal.
"""

from __future__ import annotations

import math
import os
from abc import ABC, abstractmethod
from array import array
from functools import lru_cache
from dataclasses import dataclass
from typing import Any, List, Optional, TYPE_CHECKING

from tora.config import TORAConfig
from tora.text import char_ngrams, fold_tokens, stable_hash

if TYPE_CHECKING:
    from tora.query_understanding import QueryUnderstanding
    from tora.document_understanding import DocumentUnderstanding

Vector = List[float]

SEMANTIC_MODEL_ENV = "TECHNOGO_SEMANTIC_MODEL"
DOCUMENT_BODY_CHARS = 1500
"""Leading body characters represented in a document vector."""


# ─────────────────────────────────────────────────────────────────────────────
# Abstract encoder interface
# ─────────────────────────────────────────────────────────────────────────────

class SemanticEncoder(ABC):
    """Interface for query/document encoders.  Implementations must be thread-safe."""

    name = "abstract"

    @abstractmethod
    def encode_query(self, query: str) -> Any:
        """Encode a search query."""

    @abstractmethod
    def encode_document(self, text: str) -> Any:
        """Encode document text (title, headings and leading body)."""

    @abstractmethod
    def similarity(self, query_vector: Any, document_vector: Any) -> float:
        """Similarity in [0, 1]."""

    def serialize(self, vector: Any) -> Optional[bytes]:
        """Compact form for the index, or None if vectors are not storable."""
        return None

    def deserialize(self, blob: bytes) -> Any:
        raise NotImplementedError

    @staticmethod
    def cosine_similarity(a: Vector, b: Vector) -> float:
        """Cosine similarity of two dense vectors (0.0 if either is empty)."""
        if not a or not b or len(a) != len(b):
            return 0.0
        dot   = sum(x * y for x, y in zip(a, b))
        mag_a = math.sqrt(sum(x * x for x in a))
        mag_b = math.sqrt(sum(y * y for y in b))
        if mag_a == 0.0 or mag_b == 0.0:
            return 0.0
        return dot / (mag_a * mag_b)


class NullSemanticEncoder(SemanticEncoder):
    """No-op encoder: every similarity is 0.0 and the signal is ignored."""

    name = "none"

    def encode_query(self, query: str) -> Any:
        return None

    def encode_document(self, text: str) -> Any:
        return None

    def similarity(self, query_vector: Any, document_vector: Any) -> float:
        return 0.0

    def __repr__(self) -> str:
        return "NullSemanticEncoder()"


# ─────────────────────────────────────────────────────────────────────────────
# Hashed character n-gram encoder
# ─────────────────────────────────────────────────────────────────────────────

class HashedNgramEncoder(SemanticEncoder):
    """
    Sub-word similarity from hashed character n-grams.

    A document is the *set* of n-gram buckets of its text; a query is a
    weighted bag of buckets.  Similarity is the share of the query's n-gram
    mass found in the document (containment), which, unlike cosine, does not
    punish long documents.
    """

    name = "hashed-ngram"

    def __init__(self, buckets: int = 1 << 16, sizes: tuple[int, ...] = (3, 4)):
        if not 0 < buckets <= 1 << 16:
            raise ValueError("buckets must fit in 16 bits")
        self.buckets = buckets
        self.sizes = sizes

    def _bucket_ids(self, text: str) -> List[int]:
        return [stable_hash(g) % self.buckets for g in char_ngrams(fold_tokens(text), self.sizes)]

    def encode_query(self, query: str) -> dict[int, float]:
        counts: dict[int, float] = {}
        for bucket in self._bucket_ids(query):
            counts[bucket] = counts.get(bucket, 0.0) + 1.0
        total = sum(counts.values())
        return {b: c / total for b, c in counts.items()} if total else {}

    @lru_cache(maxsize=256)
    def encode_document(self, text: str) -> frozenset[int]:
        return frozenset(self._bucket_ids(text))

    def similarity(self, query_vector: Any, document_vector: Any) -> float:
        if not query_vector or not document_vector:
            return 0.0
        return sum(w for b, w in query_vector.items() if b in document_vector)

    def serialize(self, vector: Any) -> Optional[bytes]:
        return array("H", sorted(vector)).tobytes()

    def deserialize(self, blob: bytes) -> frozenset[int]:
        ids = array("H")
        ids.frombytes(blob)
        return frozenset(ids)

    def __repr__(self) -> str:
        return f"HashedNgramEncoder(buckets={self.buckets}, sizes={self.sizes})"


# ─────────────────────────────────────────────────────────────────────────────
# SentenceTransformer encoder (optional dependency)
# ─────────────────────────────────────────────────────────────────────────────

class SentenceTransformerEncoder(SemanticEncoder):
    """Multilingual sentence embedding via ``sentence-transformers``."""

    name = "sentence-transformer"

    def __init__(
        self,
        model_name: str = "paraphrase-multilingual-MiniLM-L12-v2",
        max_seq_length: int = 256,
    ):
        try:
            from sentence_transformers import SentenceTransformer  # type: ignore
        except ImportError as exc:
            raise ImportError(
                "sentence-transformers is not installed. "
                "Run:  pip install sentence-transformers"
            ) from exc

        self._model = SentenceTransformer(model_name)
        self._model.max_seq_length = max_seq_length

    def _encode(self, text: str) -> Vector:
        if not text:
            return []
        return self._model.encode(text, normalize_embeddings=True, show_progress_bar=False).tolist()

    def encode_query(self, query: str) -> Vector:
        return self._encode(query)

    def encode_document(self, text: str) -> Vector:
        return self._encode(text)

    def similarity(self, query_vector: Any, document_vector: Any) -> float:
        return max(0.0, self.cosine_similarity(query_vector, document_vector))

    def serialize(self, vector: Any) -> Optional[bytes]:
        return array("f", vector).tobytes()

    def deserialize(self, blob: bytes) -> Vector:
        values = array("f")
        values.frombytes(blob)
        return values.tolist()

    def __repr__(self) -> str:
        return f"SentenceTransformerEncoder(model={self._model!r})"


# ─────────────────────────────────────────────────────────────────────────────
# Factory
# ─────────────────────────────────────────────────────────────────────────────

def build_encoder(
    model_name: Optional[str] = None,
    *,
    require_semantic: bool = False,
) -> SemanticEncoder:
    """
    Return the configured encoder.

    A sentence-transformers model is loaded only when one is named, either
    by *model_name* or by the ``TECHNOGO_SEMANTIC_MODEL`` environment
    variable; otherwise the dependency-free ``HashedNgramEncoder`` is used.
    With ``require_semantic=True`` a missing neural model is an error.
    """
    name = model_name or os.getenv(SEMANTIC_MODEL_ENV, "").strip()
    if name:
        return SentenceTransformerEncoder(name)
    if require_semantic:
        raise ImportError(f"No neural encoder configured; set {SEMANTIC_MODEL_ENV}.")
    return HashedNgramEncoder()


def document_text(title: str, headings: List[str], description: str, body: str) -> str:
    """The text an encoder sees for a document."""
    return " ".join((title, " ".join(headings), description, body[:DOCUMENT_BODY_CHARS]))


# ─────────────────────────────────────────────────────────────────────────────
# Semantic scorer
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class SemanticScore:
    """Semantic sub-score for one query–document pair."""
    similarity:  float = 0.0   # encoder similarity in [0, 1]
    combined:    float = 0.0   # same value; 0.0 when the encoder is disabled


class SemanticScorer:
    """Scores query-document similarity with the configured encoder."""

    QUERY_CACHE_SIZE = 256

    def __init__(
        self,
        encoder: Optional[SemanticEncoder] = None,
        config:  Optional[TORAConfig]      = None,
    ):
        self.encoder = encoder or NullSemanticEncoder()
        self.cfg     = config or TORAConfig()
        self._query_cache: dict[str, Any] = {}

    @property
    def enabled(self) -> bool:
        return not isinstance(self.encoder, NullSemanticEncoder)

    def _encode_query(self, raw_query: str) -> Any:
        cached = self._query_cache.get(raw_query)
        if cached is None:
            if len(self._query_cache) >= self.QUERY_CACHE_SIZE:
                self._query_cache.clear()
            cached = self._query_cache[raw_query] = self.encoder.encode_query(raw_query)
        return cached

    def score(
        self,
        query: "QueryUnderstanding",
        doc:   "DocumentUnderstanding",
    ) -> SemanticScore:
        if not self.enabled:
            return SemanticScore()
        doc_vector = doc.vector
        if isinstance(doc_vector, (bytes, memoryview)):
            doc_vector = self.encoder.deserialize(bytes(doc_vector))
        elif doc_vector is None:
            doc_vector = self.encoder.encode_document(
                document_text(doc.title, doc.headings, doc.description, doc.body)
            )
        sim = self.encoder.similarity(self._encode_query(query.raw_query), doc_vector)
        sim = max(0.0, min(sim, 1.0))
        return SemanticScore(similarity=sim, combined=sim)
