"""
tora.diversity — Result diversification
=======================================
Greedy re-ordering that keeps the first page from filling up with copies of
one document or with one source.

At each position the candidate with the highest *adjusted* score is taken:

    adjusted = score * (1 - similarity_strength * redundancy)
                     * (1 - domain_strength * crowding)

redundancy  1.0 for a member of a duplicate cluster that is already shown,
            otherwise the highest title-word overlap (Jaccard) with any
            result already shown.
crowding    n / (n + max_results_per_domain) where n is the number of
            results already shown from the same domain: a graded preference
            for other sources, not a "one result per domain" rule.

Nothing is dropped; documents are only re-ordered.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Set

from tora.config import TORAConfig
from tora.text import stem


def _title_terms(tokens: Sequence[str]) -> Set[str]:
    return {stem(t) for t in tokens if len(t) > 2}


def _jaccard(a: Set[str], b: Set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def diversify(scored: List, config: Optional[TORAConfig] = None) -> List:
    """
    Re-order *scored* (``ScoredDocument`` list, best first) for diversity.

    Only the first ``config.diversity_depth`` positions are diversified.
    """
    cfg = config or TORAConfig()
    if len(scored) < 2:
        return list(scored)

    remaining = list(scored)
    terms = {id(sd): _title_terms(sd.doc.title_tokens) if sd.doc else set() for sd in remaining}
    redundancy: Dict[int, float] = {id(sd): 0.0 for sd in remaining}
    domain_counts: Dict[str, int] = {}
    shown_clusters: Set[int] = set()
    result: List = []

    def adjusted(sd) -> float:
        doc = sd.doc
        if doc is None:
            return sd.score
        similar = redundancy[id(sd)]
        if doc.dup_cluster is not None and doc.dup_cluster in shown_clusters:
            similar = 1.0
        shown = domain_counts.get(doc.domain, 0)
        crowding = shown / (shown + max(cfg.max_results_per_domain, 1))
        return (sd.score
                * (1.0 - cfg.diversity_similarity_strength * similar)
                * (1.0 - cfg.diversity_domain_strength * crowding))

    while remaining and len(result) < cfg.diversity_depth:
        best = max(remaining, key=adjusted)
        remaining.remove(best)
        result.append(best)
        if best.doc is None:
            continue
        domain_counts[best.doc.domain] = domain_counts.get(best.doc.domain, 0) + 1
        if best.doc.dup_cluster is not None:
            shown_clusters.add(best.doc.dup_cluster)
        best_terms = terms[id(best)]
        for sd in remaining:
            overlap = _jaccard(best_terms, terms[id(sd)])
            if overlap > redundancy[id(sd)]:
                redundancy[id(sd)] = overlap

    return result + remaining
