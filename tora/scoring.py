"""
tora.scoring — TORA final scoring and ranking
=============================================
Orchestrates all component modules into a single ranking call.

Public API
----------
    from tora.scoring import TORA, ScoredDocument

    scored_docs = TORA().rank(query="O'zbekiston yangiliklar", documents=rows)
    for doc in scored_docs:
        print(doc.url, doc.score)
        print(doc.explanation)

Fusion
------
See ``tora.config.TORAConfig``.  In short: query-document evidence forms a
relevance value R, document-only evidence forms a prior P, and the prior is
gated by R so that a well-written, fresh, reliable page that does not
answer the query cannot outrank one that does.  Duplicate and spam
penalties scale the result down.  No link-graph signal of any kind is used.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from tora.config import TORAConfig
from tora.coverage import CoverageScore, CoverageScorer
from tora.diversity import diversify
from tora.document_understanding import (
    DUP_CANONICAL, DUP_EXACT, DUP_NEAR, DUP_SYNDICATED,
    DocumentUnderstanding, analyse_document,
)
from tora.freshness import FreshnessScorer, trusted_decay
from tora.language import UNKNOWN
from tora.lexical import LexicalScorer
from tora.matching import CorpusStats, MatchProfile, QueryUnit, build_profile, build_units
from tora.quality import QualityScorer, _length_score
from tora.query_understanding import QueryIntent, QueryUnderstanding, analyse_query
from tora.semantic import SemanticEncoder, SemanticScorer, build_encoder

# Words that say "I want a site" but are not part of its name.
_NAV_FILLER_PREFIXES = ("sayt", "site", "websit", "offici", "ofitsial", "rasmiy", "www")
NAV_NO_HOST_MATCH = 0.2
NEUTRAL_INTENT = 0.5


# ─────────────────────────────────────────────────────────────────────────────
# Result data class
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class ScoredDocument:
    """
    A ranked document with full scoring explanation.

    Attributes
    ----------
    url         : Document URL.
    score       : Final TORA score in [0, 1] (higher = more relevant).
    explanation : Per-component values in [0, 1] plus the fused parts
                  (``relevance``, ``prior``, ``prior_gate``) and penalties.
    raw         : Original raw dict from the database / caller.
    doc         : DocumentUnderstanding (parsed fields).
    """
    url:         str
    score:       float
    explanation: Dict[str, float]
    raw:         Dict[str, Any]                = field(default_factory=dict)
    doc:         Optional[DocumentUnderstanding] = None


# ─────────────────────────────────────────────────────────────────────────────
# Component helpers
# ─────────────────────────────────────────────────────────────────────────────

def _language_score(query_lang: str, doc_lang: str, config: TORAConfig) -> float:
    """
    Language-compatibility value in [0, 1].

    Same language → ``language_same_boost``; related language (e.g. Uzbek
    query, Kazakh document) → ``language_related_boost``; unrelated →
    ``language_different_penalty``; either side unidentified →
    ``language_unknown_score``.  Documents are never rejected by language.
    """
    if UNKNOWN in (query_lang, doc_lang) or not query_lang or not doc_lang:
        return config.language_unknown_score
    if query_lang == doc_lang:
        return config.language_same_boost
    if doc_lang in config.language_family.get(query_lang, []):
        return config.language_related_boost
    return config.language_different_penalty


def _coverage_score(
    query: QueryUnderstanding,
    doc: DocumentUnderstanding,
    stats: Optional[CorpusStats] = None,
) -> float:
    """Coverage value in [0, 1]; see ``tora.coverage``."""
    if not query.tokens:
        return 0.0
    return CoverageScorer().score(query, doc, build_profile(query, doc, stats)).combined


def _host_match(profile: MatchProfile) -> float:
    """Weighted share of the query's site-name words found in the host name."""
    host = profile.fields["host"]
    named = [(i, u) for i, u in enumerate(profile.units)
             if not u.token.startswith(_NAV_FILLER_PREFIXES)]
    total = sum(u.weight for _, u in named)
    if total <= 0:
        return 0.0
    return sum(u.weight for i, u in named if host.present(i)) / total


def _intent_score(
    query: QueryUnderstanding,
    doc: DocumentUnderstanding,
    profile: Optional[MatchProfile] = None,
    coverage: Optional[CoverageScore] = None,
    config: Optional[TORAConfig] = None,
) -> float:
    """
    How well the *kind* of document fits the query's intent, in [0, 1].

    NAVIGATIONAL   the host name matches the site named in the query, and
                   the page is close to the site root.
    NEWS           recently published (7-day half-life), discounted when
                   only a crawl date is known.
    FACTUAL        a passage holds the query's concepts together with figures.
    INFORMATIONAL  the document is substantial enough to inform.
    """
    cfg = config or TORAConfig()
    profile = profile or build_profile(query, doc)

    if query.intent == QueryIntent.NAVIGATIONAL:
        match = _host_match(profile)
        if match <= 0:
            return NAV_NO_HOST_MATCH
        return match * (0.5 + 0.5 / (1 + doc.path_depth))

    if query.intent == QueryIntent.NEWS:
        return trusted_decay(doc, cfg.news_half_life_days, cfg)

    if query.intent == QueryIntent.FACTUAL:
        coverage = coverage or CoverageScorer(cfg).score(query, doc, profile)
        return NEUTRAL_INTENT + (1 - NEUTRAL_INTENT) * max(coverage.answer, coverage.passage * 0.5)

    return NEUTRAL_INTENT + (1 - NEUTRAL_INTENT) * _length_score(doc.word_count)


def _compute_penalties(doc: DocumentUnderstanding, config: TORAConfig) -> Dict[str, float]:
    """Multiplicative score reductions for spam and for non-canonical duplicates."""
    factor = {
        DUP_CANONICAL: 0.0,
        DUP_EXACT: 1.0,
        DUP_NEAR: config.near_duplicate_factor,
        DUP_SYNDICATED: config.syndicated_factor,
    }.get(doc.dup_role, 0.0)
    return {
        "spam_penalty": config.spam_penalty_max * doc.spam_probability,
        "duplicate_penalty": config.duplicate_penalty * factor,
    }


def _weighted_mean(parts: Sequence[Tuple[float, float]]) -> float:
    total = sum(weight for weight, _ in parts)
    return sum(weight * value for weight, value in parts) / total if total > 0 else 0.0


# ─────────────────────────────────────────────────────────────────────────────
# TORA main class
# ─────────────────────────────────────────────────────────────────────────────

class TORA:
    """
    TechnoGO Original Relevance Algorithm.

    Parameters
    ----------
    config : TORAConfig, optional
    encoder : SemanticEncoder, optional
        Defaults to ``tora.semantic.build_encoder()``.
    """

    def __init__(
        self,
        config:  Optional[TORAConfig]  = None,
        encoder: Optional[SemanticEncoder] = None,
    ):
        self.cfg = config or TORAConfig()
        self.encoder = encoder or build_encoder()

        self._lexical   = LexicalScorer(self.cfg)
        self._semantic  = SemanticScorer(self.encoder, self.cfg)
        self._coverage  = CoverageScorer(self.cfg)
        self._quality   = QualityScorer(self.cfg)
        self._freshness = FreshnessScorer(self.cfg)

    # ── Core scoring ──────────────────────────────────────────────────────────

    def score_one(
        self,
        query: QueryUnderstanding,
        doc:   DocumentUnderstanding,
        stats: Optional[CorpusStats] = None,
        units: Optional[List[QueryUnit]] = None,
    ) -> ScoredDocument:
        """Compute the TORA score and explanation for one query–document pair."""
        cfg = self.cfg
        profile = build_profile(query, doc, stats, units)

        lex  = self._lexical.score(query, doc, profile, stats)
        sem  = self._semantic.score(query, doc)
        cov  = self._coverage.score(query, doc, profile)
        qual = self._quality.score(doc)
        frs  = self._freshness.score(query, doc)

        intent = _intent_score(query, doc, profile, cov, cfg)
        lang   = _language_score(query.language, doc.language, cfg)
        pens   = _compute_penalties(doc, cfg)
        reliability = (doc.source_reliability if doc.source_reliability is not None
                       else cfg.unknown_reliability)

        relevance_parts = [
            (cfg.lexical_weight, lex.bm25_body),
            (cfg.title_weight, lex.bm25_title),
            (cfg.heading_weight, lex.bm25_heading),
            (cfg.description_weight, lex.bm25_description),
            (cfg.host_weight, lex.bm25_host),
            (cfg.phrase_weight, lex.phrase),
            (cfg.coverage_weight, cov.combined),
            (cfg.intent_weight, intent),
        ]
        if self._semantic.enabled:
            relevance_parts.append((cfg.semantic_weight, sem.similarity))
        if cov.has_entities:
            relevance_parts.append((cfg.entity_weight, cov.entity))
        relevance = _weighted_mean(relevance_parts)

        prior = _weighted_mean([
            (cfg.quality_weight, qual.combined),
            (cfg.language_weight, lang),
            (cfg.freshness_weight * (1.0 + 2.0 * frs.freshness_need), frs.freshness_score),
            (cfg.source_reliability_weight, reliability),
        ])

        gate = min(1.0, relevance / cfg.prior_gate_knee) if cfg.prior_gate_knee > 0 else 1.0
        fused = (1.0 - cfg.prior_share) * relevance + cfg.prior_share * prior * gate
        final = fused * (1.0 - pens["duplicate_penalty"]) * (1.0 - pens["spam_penalty"])
        final = max(round(final, 6), 0.0)

        explanation: Dict[str, float] = {
            "lexical":            round(lex.combined, 4),
            "bm25_body":          round(lex.bm25_body, 4),
            "bm25_title":         round(lex.bm25_title, 4),
            "title":              round(lex.bm25_title, 4),
            "heading":            round(lex.bm25_heading, 4),
            "phrase":             round(lex.phrase, 4),
            "phrase_title":       round(lex.phrase_title, 4),
            "semantic":           round(sem.similarity, 4),
            "semantic_sim":       round(sem.similarity, 4),
            "coverage":           round(cov.combined, 4),
            "coverage_concept":   round(cov.concept, 4),
            "coverage_passage":   round(cov.passage, 4),
            "entity":             round(cov.entity, 4),
            "intent":             round(intent, 4),
            "language":           round(lang, 4),
            "quality":            round(qual.combined, 4),
            "freshness":          round(frs.freshness_score, 4),
            "age_days":           round(frs.age_days, 1),
            "source_reliability": round(reliability, 4),
            "relevance":          round(relevance, 4),
            "prior":              round(prior, 4),
            "prior_gate":         round(gate, 4),
            "spam_penalty":       round(pens["spam_penalty"], 4),
            "duplicate_penalty":  round(pens["duplicate_penalty"], 4),
        }

        return ScoredDocument(url=doc.url, score=final, explanation=explanation, doc=doc)

    # ── Batch ranking ─────────────────────────────────────────────────────────

    def rank(
        self,
        query: Union[str, QueryUnderstanding],
        documents: List[Union[Dict[str, Any], DocumentUnderstanding]],
        *,
        limit: int = 0,
        diversify: bool = True,
        stats: Optional[CorpusStats] = None,
    ) -> List[ScoredDocument]:
        """
        Rank candidate documents against a query.

        Parameters
        ----------
        query : str or QueryUnderstanding
        documents : list
            Record dicts (see ``analyse_document``) or DocumentUnderstanding.
        limit : int
            Maximum number of results to return.  0 = no limit.
        diversify : bool
            Apply ``tora.diversity.diversify`` after sorting by score.
        stats : CorpusStats, optional
            Collection statistics; without them all query terms weigh the same.
        """
        qu = analyse_query(query) if isinstance(query, str) else query
        units = build_units(qu, stats)

        scored: List[ScoredDocument] = []
        for raw in documents:
            if isinstance(raw, DocumentUnderstanding):
                du, raw_dict = raw, {}
            else:
                du, raw_dict = analyse_document(raw), raw
            sd = self.score_one(qu, du, stats, units)
            sd.raw = raw_dict
            scored.append(sd)

        scored.sort(key=lambda s: s.score, reverse=True)

        if diversify:
            scored = self._diversify(scored)

        if limit > 0:
            scored = scored[:limit]

        return scored

    # ── Diversity ─────────────────────────────────────────────────────────────

    def _diversify(self, scored: List[ScoredDocument]) -> List[ScoredDocument]:
        return diversify(scored, self.cfg)
