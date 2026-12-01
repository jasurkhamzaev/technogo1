"""
tora.config — TORA configuration
================================
All scoring weights and thresholds are centralised here so they can be
overridden without touching algorithm code.

Usage
-----
    from tora.config import TORAConfig
    cfg = TORAConfig()                    # defaults
    cfg = TORAConfig(coverage_weight=0.3) # override

The defaults are hand-set starting points, not tuned values: there is no
labelled relevance data yet.  Tune them with ``python manage.py eval``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict


@dataclass
class TORAConfig:
    """
    TORA fuses two groups of evidence:

    relevance R  — query-document evidence (weighted mean, each in [0, 1]):
        body / title / heading / description / host BM25, phrase, semantic,
        coverage, intent, entity

    prior P      — document-only evidence (weighted mean, each in [0, 1]):
        quality, freshness, language, source reliability

        TORA = ((1 - prior_share) * R + prior_share * P * gate(R))
               * (1 - duplicate_penalty) * (1 - spam_penalty)

    ``gate(R) = min(1, R / prior_gate_knee)`` keeps document-only evidence
    from lifting a document the query does not support.
    """

    # ── Relevance weights ────────────────────────────────────────────────────
    lexical_weight: float = 0.20
    """BM25-style body match."""

    title_weight: float = 0.16
    heading_weight: float = 0.06
    description_weight: float = 0.05
    host_weight: float = 0.04
    """Query terms found in the host name (``daryo`` → daryo.uz)."""

    phrase_weight: float = 0.08
    """Query words appearing next to each other, in order."""

    semantic_weight: float = 0.10
    """Encoder similarity; ignored when no encoder is available."""

    coverage_weight: float = 0.22
    """How much of the information need the document covers."""

    intent_weight: float = 0.06
    entity_weight: float = 0.03
    """Query entities/numbers present; ignored for queries without any."""

    # ── Prior weights ────────────────────────────────────────────────────────
    quality_weight: float = 0.35
    language_weight: float = 0.30
    freshness_weight: float = 0.20
    """Scaled up to 3x by the query's freshness need."""

    source_reliability_weight: float = 0.15

    prior_share: float = 0.25
    """Share of the final score that document-only evidence can contribute."""

    prior_gate_knee: float = 0.35
    """Relevance at which document-only evidence counts in full."""

    # ── Penalties ────────────────────────────────────────────────────────────
    duplicate_penalty: float = 0.25
    """Score reduction for an exact duplicate of a canonical document."""

    near_duplicate_factor: float = 0.6
    syndicated_factor: float = 0.4
    """Fractions of ``duplicate_penalty`` for near duplicates / syndication."""

    spam_penalty_max: float = 0.30
    """Maximum score reduction applied to likely-spam documents."""

    # ── BM25 hyperparameters ─────────────────────────────────────────────────
    bm25_k1: float = 1.5
    bm25_b: float = 0.75

    stem_match_weight: float = 0.6
    """Term-frequency credit for an inflected form relative to an exact match."""

    # ── Coverage ─────────────────────────────────────────────────────────────
    passage_window: int = 30
    """Body tokens per passage when looking for an answer-bearing passage."""

    coverage_missing_penalty: float = 0.5
    """Reduction per unit of (idf-weighted) query concept that is absent."""

    # ── Language ─────────────────────────────────────────────────────────────
    language_same_boost: float = 1.0
    language_related_boost: float = 0.7
    language_different_penalty: float = 0.3
    """Cross-lingual retrieval stays possible; this is a preference only."""

    language_unknown_score: float = 0.6
    """Used when the query or document language could not be identified."""

    # ── Freshness ────────────────────────────────────────────────────────────
    freshness_half_life_days: float = 90.0
    news_half_life_days: float = 7.0
    unknown_age_prior: float = 0.5
    """Decay assumed for documents with no usable date."""

    crawl_date_confidence: float = 0.5
    """Trust in a crawl date as a stand-in for a publication date."""

    # ── Source reliability ───────────────────────────────────────────────────
    verified_domain_boost: float = 0.0
    """Deprecated; domain allow-lists are not a ranking signal."""

    unknown_reliability: float = 0.5

    # ── Diversity ────────────────────────────────────────────────────────────
    max_results_per_domain: int = 3
    """Results from one domain after which crowding counts at half strength."""

    diversity_domain_strength: float = 0.15
    diversity_similarity_strength: float = 0.5
    diversity_depth: int = 50
    """Positions that are diversified; the tail stays in score order."""

    # ── Language families ────────────────────────────────────────────────────
    language_family: Dict[str, list] = field(default_factory=lambda: {
        "uz": ["kk", "ky", "tr", "az", "tk"],
        "kk": ["uz", "ky", "tr", "az", "tk"],
        "ky": ["uz", "kk", "tr", "az", "tk"],
        "tr": ["az", "uz", "kk", "ky", "tk"],
        "az": ["tr", "uz", "kk", "ky", "tk"],
        "tk": ["uz", "kk", "ky", "tr", "az"],
        "ru": ["uk", "be"],
    })
    """Related languages that receive ``language_related_boost``."""
