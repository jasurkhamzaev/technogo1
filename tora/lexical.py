"""
tora.lexical — Lexical relevance scoring
=========================================
Field-aware BM25 over folded tokens, plus word-order (phrase) evidence.

Each field score is normalised by the best score the query could reach in
that field, so it reads as "idf-weighted share of the query matched, with
term-frequency saturation" and stays in [0, 1) for any query length.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Optional

from tora.config import TORAConfig
from tora.document_understanding import DocumentUnderstanding
from tora.matching import CorpusStats, MatchProfile, build_profile
from tora.query_understanding import QueryUnderstanding
from tora.text import fold


# ─────────────────────────────────────────────────────────────────────────────
# Data class
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class LexicalScores:
    """All lexical relevance sub-scores for one query–document pair, in [0, 1]."""
    bm25_body:    float = 0.0
    bm25_title:   float = 0.0
    bm25_heading: float = 0.0
    bm25_description: float = 0.0
    bm25_host:    float = 0.0
    phrase_body:  float = 0.0
    phrase_title: float = 0.0
    phrase:       float = 0.0
    combined:     float = 0.0


# ─────────────────────────────────────────────────────────────────────────────
# BM25 helpers
# ─────────────────────────────────────────────────────────────────────────────

def _idf(df: int, N: int) -> float:
    """Smoothed IDF: ln((N - df + 0.5) / (df + 0.5) + 1)."""
    if N <= 0:
        return 1.0
    df = max(df, 1)
    return math.log((N - df + 0.5) / (df + 0.5) + 1)


def bm25_field(
    query_tokens: List[str],
    field_tokens: List[str],
    avgdl: float = 150.0,
    N: int = 10_000,
    k1: float = 1.5,
    b: float = 0.75,
    doc_freqs: Optional[Dict[str, int]] = None,
) -> float:
    """
    Classic (unnormalised) BM25 score of one field for exact token matches.

    ``doc_freqs`` maps term → document frequency; terms missing from it are
    treated as occurring in one document.
    """
    if not query_tokens or not field_tokens:
        return 0.0

    dl = len(field_tokens)
    score = 0.0
    for term in set(query_tokens):
        tf = field_tokens.count(term)
        if tf == 0:
            continue
        df = doc_freqs.get(term, 1) if doc_freqs else 1
        score += _idf(df, N) * (tf * (k1 + 1)) / (tf + k1 * (1 - b + b * dl / max(avgdl, 1)))
    return score


def phrase_match_score(raw_query: str, field_text: str) -> float:
    """1.0 if the query appears verbatim (after folding) in the text, else 0.0."""
    if not raw_query or not field_text:
        return 0.0
    query = " ".join(fold(raw_query).split())
    text = " ".join(fold(field_text).split())
    return 1.0 if query and query in text else 0.0


# ─────────────────────────────────────────────────────────────────────────────
# Main lexical scorer
# ─────────────────────────────────────────────────────────────────────────────

class LexicalScorer:
    """Computes all lexical sub-scores for a query–document pair."""

    def __init__(self, config: Optional[TORAConfig] = None):
        self.cfg = config or TORAConfig()

    def _field(self, profile: MatchProfile, name: str, avg_len: float) -> float:
        hits = profile.fields[name]
        if hits.length == 0:
            return 0.0
        k1, b = self.cfg.bm25_k1, self.cfg.bm25_b
        length_norm = k1 * (1 - b + b * hits.length / max(avg_len, 1.0))
        score = 0.0
        for i, unit in enumerate(profile.units):
            tf = profile.effective_tf(name, i, self.cfg.stem_match_weight)
            if tf > 0:
                score += unit.weight * tf / (tf + length_norm)
        return score

    def score(
        self,
        query: QueryUnderstanding,
        doc: DocumentUnderstanding,
        profile: Optional[MatchProfile] = None,
        stats: Optional[CorpusStats] = None,
    ) -> LexicalScores:
        stats = stats or CorpusStats()
        profile = profile or build_profile(query, doc, stats)
        if not profile.units:
            return LexicalScores()

        avg = stats.avg_len
        body        = self._field(profile, "body", avg["body"])
        title       = self._field(profile, "title", avg["title"])
        heading     = self._field(profile, "heading", avg["heading"])
        description = self._field(profile, "description", avg["description"])
        host        = self._field(profile, "host", avg["host"])

        phrase_title = profile.adjacency("title")
        phrase_body  = max(profile.adjacency("body"), profile.adjacency("description"),
                           profile.adjacency("heading"))
        phrase = max(phrase_title, 0.7 * phrase_body)

        cfg = self.cfg
        parts = (
            (cfg.lexical_weight, body), (cfg.title_weight, title),
            (cfg.heading_weight, heading), (cfg.description_weight, description),
            (cfg.host_weight, host), (cfg.phrase_weight, phrase),
        )
        total_weight = sum(w for w, _ in parts)
        combined = sum(w * v for w, v in parts) / total_weight if total_weight else 0.0

        return LexicalScores(
            bm25_body=body, bm25_title=title, bm25_heading=heading,
            bm25_description=description, bm25_host=host,
            phrase_body=phrase_body, phrase_title=phrase_title, phrase=phrase,
            combined=min(combined, 1.0),
        )
