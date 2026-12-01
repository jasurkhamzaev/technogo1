"""
tora.coverage — Query-document coverage
=======================================
Estimates how much of the user's information need a document covers, as
opposed to how many query words it contains.

Four kinds of evidence are combined:

concept    Each query concept is weighted by its rarity (IDF).  A concept in
           the title counts in full, in a heading or the description a bit
           less, and in the body according to how often it recurs, so a
           single passing mention earns half credit.  Inflected forms earn
           slightly less than exact forms.

passage    The best body passage (a sliding window) or the title: the
           weighted share of concepts that occur *together*.  Scattered
           mentions of unrelated query words score low here.

entity     Numbers and years from the query must actually be present.

answer     For factual queries and queries containing numbers: does the best
           passage carry figures of its own (statistics, dates, amounts)?

Finally the score is reduced in proportion to the weight of concepts that
are missing altogether.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from tora.config import TORAConfig
from tora.document_understanding import DocumentUnderstanding
from tora.matching import MatchProfile
from tora.query_understanding import QueryIntent, QueryUnderstanding

FIELD_SUPPORT = {"title": 1.0, "heading": 0.9, "description": 0.8}
INFLECTED_CREDIT = 0.85
BODY_MAX_SUPPORT = 0.9

CONCEPT_SHARE, PASSAGE_SHARE, ENTITY_SHARE, ANSWER_SHARE = 0.45, 0.35, 0.10, 0.10


@dataclass
class CoverageScore:
    concept: float = 0.0
    passage: float = 0.0
    entity:  float = 0.0
    answer:  float = 0.0
    missing: float = 0.0     # idf weight of query concepts absent from the document
    has_entities: bool = False
    combined: float = 0.0


def _concept_support(profile: MatchProfile, i: int) -> float:
    best = 0.0
    for name, support in FIELD_SUPPORT.items():
        hits = profile.fields[name]
        if hits.exact[i]:
            best = max(best, support)
        elif hits.inflected[i]:
            best = max(best, support * INFLECTED_CREDIT)
    body = profile.fields["body"]
    tf = body.exact[i] + INFLECTED_CREDIT * body.inflected[i]
    if tf:
        best = max(best, BODY_MAX_SUPPORT * tf / (tf + 0.8))
    return best


def _best_window(profile: MatchProfile, window: int) -> tuple[float, int]:
    """Largest weighted share of units inside one body window, and its start."""
    body = profile.fields["body"]
    events = sorted((p, i) for i, positions in enumerate(body.positions) for p in positions)
    if not events:
        return 0.0, 0
    weights = [u.weight for u in profile.units]
    counts = [0] * len(weights)
    best, best_start, current, left = 0.0, events[0][0], 0.0, 0
    for position, unit in events:
        if counts[unit] == 0:
            current += weights[unit]
        counts[unit] += 1
        while events[left][0] <= position - window:
            dropped = events[left][1]
            counts[dropped] -= 1
            if counts[dropped] == 0:
                current -= weights[dropped]
            left += 1
        if current > best + 1e-12:
            best, best_start = current, events[left][0]
    return best, best_start


class CoverageScorer:
    def __init__(self, config: Optional[TORAConfig] = None):
        self.cfg = config or TORAConfig()

    def score(
        self,
        query: QueryUnderstanding,
        doc: DocumentUnderstanding,
        profile: MatchProfile,
    ) -> CoverageScore:
        units = profile.units
        if not units:
            return CoverageScore()

        supports = [_concept_support(profile, i) for i in range(len(units))]
        concept = sum(u.weight * s for u, s in zip(units, supports))
        missing = sum(u.weight for u, s in zip(units, supports) if s == 0.0)

        window = self.cfg.passage_window
        body_passage, start = _best_window(profile, window)
        title_passage = sum(u.weight for i, u in enumerate(units) if profile.fields["title"].present(i))
        passage = max(body_passage, title_passage)

        numbers: List[str] = query.numbers
        entity = 0.0
        if numbers:
            index = {u.token: i for i, u in enumerate(units)}
            entity = sum(1 for n in numbers if supports[index[n]] > 0) / len(numbers)

        answer = 0.0
        wants_figures = bool(numbers) or query.intent == QueryIntent.FACTUAL
        if wants_figures and body_passage > 0:
            passage_tokens = doc.body_tokens[start:start + window]
            asked = set(numbers)
            if any(t.isdigit() and t not in asked for t in passage_tokens):
                answer = body_passage

        if numbers and wants_figures:
            raw = (CONCEPT_SHARE * concept + PASSAGE_SHARE * passage
                   + ENTITY_SHARE * entity + ANSWER_SHARE * answer)
        elif wants_figures:
            raw = ((CONCEPT_SHARE + ENTITY_SHARE / 2) * concept
                   + (PASSAGE_SHARE + ENTITY_SHARE / 2) * passage + ANSWER_SHARE * answer)
        else:
            scale = CONCEPT_SHARE + PASSAGE_SHARE
            raw = (CONCEPT_SHARE * concept + PASSAGE_SHARE * passage) / scale

        combined = raw * (1.0 - self.cfg.coverage_missing_penalty * missing)
        return CoverageScore(
            concept=concept, passage=passage, entity=entity, answer=answer,
            missing=missing, has_entities=bool(numbers),
            combined=max(0.0, min(combined, 1.0)),
        )
