"""
tora.freshness — Query-dependent freshness model
=================================================
Freshness is not applied uniformly.  A query like "today's news" demands
very fresh results, while "history of Samarkand" should not penalise older
documents.

Algorithm
---------
1. Decay the document's age exponentially: ``2^(-age_days / half_life)``.
2. Discount the decay by how much the age can be trusted.  A publication
   date is trusted fully; a crawl date only says the page existed then, so
   it is mixed with a neutral prior; no date at all gives the prior.
3. Blend with the query's freshness need (0–1):
       freshness = (1 - need) + need * decay
   so a timeless query gives every document 1.0 and freshness stops
   affecting the order.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

from tora.document_understanding import DocumentUnderstanding
from tora.query_understanding import QueryUnderstanding
from tora.config import TORAConfig

UNKNOWN_AGE_DAYS = 9000.0


@dataclass
class FreshnessScore:
    """Freshness sub-score for one query–document pair."""
    age_days:        float = 0.0
    decay:           float = 1.0   # trust-adjusted decay
    freshness_need:  float = 0.2
    freshness_score: float = 1.0   # blended score [0, 1]
    combined:        float = 0.0   # same as freshness_score


def exponential_decay(age_days: float, half_life_days: float = 90.0) -> float:
    """Return 2^(-age / half_life): 1.0 for a new document, 0.5 after one half-life."""
    if half_life_days <= 0:
        return 1.0
    return math.pow(2.0, -age_days / half_life_days)


def blended_freshness(
    age_days: float,
    freshness_need: float,
    half_life_days: float = 90.0,
) -> float:
    """Blend the raw decay with the query's freshness need; result in [0, 1]."""
    freshness_need = max(0.0, min(freshness_need, 1.0))
    decay = exponential_decay(age_days, half_life_days)
    return (1.0 - freshness_need) + freshness_need * decay


def trusted_decay(doc: DocumentUnderstanding, half_life_days: float, cfg: TORAConfig) -> float:
    """Decay of the document's age, discounted by how reliable that age is."""
    if doc.age_days >= UNKNOWN_AGE_DAYS:
        return cfg.unknown_age_prior
    decay = exponential_decay(doc.age_days, half_life_days)
    if doc.age_is_published:
        return decay
    trust = cfg.crawl_date_confidence
    return trust * decay + (1.0 - trust) * cfg.unknown_age_prior


class FreshnessScorer:
    """Computes the query-dependent freshness value in [0, 1]."""

    def __init__(self, config: Optional[TORAConfig] = None):
        self.cfg = config or TORAConfig()

    def score(
        self,
        query: QueryUnderstanding,
        doc: DocumentUnderstanding,
    ) -> FreshnessScore:
        need  = max(0.0, min(query.freshness_need, 1.0))
        decay = trusted_decay(doc, self.cfg.freshness_half_life_days, self.cfg)
        value = (1.0 - need) + need * decay

        return FreshnessScore(
            age_days        = doc.age_days,
            decay           = decay,
            freshness_need  = need,
            freshness_score = value,
            combined        = value,
        )
