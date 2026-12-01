"""
tora.matching — where and how query terms occur in a document
=============================================================
Lexical scoring and coverage both need the same facts: which query terms
occur in which field, how often, in which form (exact or inflected) and at
which positions.  ``MatchProfile`` computes them once per query-document
pair.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence

from tora.document_understanding import DocumentUnderstanding
from tora.query_understanding import QueryUnderstanding
from tora.text import MIN_STEM_LENGTH

FIELDS = ("title", "heading", "description", "body", "host")

_DEFAULT_AVG_LEN = {"title": 9.0, "heading": 25.0, "description": 22.0, "body": 450.0, "host": 2.0}


@dataclass
class CorpusStats:
    """
    Collection statistics needed for IDF and length normalisation.

    ``doc_freq(token, stem)`` returns the number of documents containing the
    term in any form.  With ``n_docs == 0`` (no index available) every term
    gets the same weight.
    """
    n_docs: int = 0
    avg_len: Dict[str, float] = field(default_factory=lambda: dict(_DEFAULT_AVG_LEN))
    doc_freq: Optional[Callable[[str, str], int]] = None

    def idf(self, token: str, stem: str) -> float:
        if self.n_docs <= 0 or self.doc_freq is None:
            return 1.0
        df = min(max(self.doc_freq(token, stem), 0), self.n_docs)
        return math.log(1.0 + (self.n_docs - df + 0.5) / (df + 0.5))


@dataclass
class QueryUnit:
    """One query concept: its surface token, stem and normalised IDF weight."""
    token: str
    stem: str
    weight: float

    @property
    def allows_inflection(self) -> bool:
        return self.token.isalpha() and len(self.stem) >= MIN_STEM_LENGTH

    def match(self, candidate: str) -> int:
        """2 = exact form, 1 = inflected form, 0 = no match."""
        if candidate == self.token:
            return 2
        if self.allows_inflection and candidate.startswith(self.stem):
            return 1
        return 0


@dataclass
class FieldHits:
    """Occurrences of each query unit in one field."""
    length: int
    exact: List[int]
    inflected: List[int]
    positions: List[List[int]]

    def present(self, unit_index: int) -> bool:
        return bool(self.exact[unit_index] or self.inflected[unit_index])


@dataclass
class MatchProfile:
    units: List[QueryUnit]
    fields: Dict[str, FieldHits]

    def effective_tf(self, field_name: str, unit_index: int, stem_weight: float) -> float:
        hits = self.fields[field_name]
        return hits.exact[unit_index] + stem_weight * hits.inflected[unit_index]

    def adjacency(self, field_name: str) -> float:
        """
        Share of neighbouring query-word pairs that are also neighbours, in
        the same order, in the field.  For one-word queries: 1.0 if the word
        occurs in its exact form.
        """
        hits = self.fields[field_name]
        if not self.units:
            return 0.0
        if len(self.units) == 1:
            return 1.0 if hits.exact[0] else 0.0
        found = 0
        for i in range(len(self.units) - 1):
            following = set(hits.positions[i + 1])
            if any(p + 1 in following for p in hits.positions[i]):
                found += 1
        return found / (len(self.units) - 1)


def build_units(query: QueryUnderstanding, stats: Optional[CorpusStats] = None) -> List[QueryUnit]:
    stats = stats or CorpusStats()
    raw = [(t, s, stats.idf(t, s)) for t, s in zip(query.tokens, query.stems)]
    total = sum(idf for _, _, idf in raw)
    if total <= 0:
        return [QueryUnit(t, s, 1.0 / len(raw)) for t, s, _ in raw]
    return [QueryUnit(t, s, idf / total) for t, s, idf in raw]


def _field_hits(units: Sequence[QueryUnit], tokens: Sequence[str]) -> FieldHits:
    n = len(units)
    exact, inflected = [0] * n, [0] * n
    positions: List[List[int]] = [[] for _ in range(n)]
    matched: Dict[str, List[tuple[int, int]]] = {}
    for candidate, count in Counter(tokens).items():
        kinds = [(i, kind) for i, unit in enumerate(units) if (kind := unit.match(candidate))]
        if not kinds:
            continue
        matched[candidate] = kinds
        for i, kind in kinds:
            if kind == 2:
                exact[i] += count
            else:
                inflected[i] += count
    if matched:
        for position, candidate in enumerate(tokens):
            for i, _ in matched.get(candidate, ()):
                positions[i].append(position)
    return FieldHits(len(tokens), exact, inflected, positions)


def build_profile(
    query: QueryUnderstanding,
    doc: DocumentUnderstanding,
    stats: Optional[CorpusStats] = None,
    units: Optional[List[QueryUnit]] = None,
) -> MatchProfile:
    units = units if units is not None else build_units(query, stats)
    tokens_by_field = {
        "title": doc.title_tokens,
        "heading": doc.heading_tokens,
        "description": doc.description_tokens,
        "body": doc.body_tokens,
        "host": doc.host_tokens,
    }
    return MatchProfile(units, {name: _field_hits(units, tokens_by_field[name]) for name in FIELDS})
