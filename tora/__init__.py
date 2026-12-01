"""
tora — TechnoGO Original Relevance Algorithm
============================================
Modular, PageRank-free ranking framework for TechnoGO search engine.

Public API
----------
    from tora.scoring import TORA, ScoredDocument

    scored = TORA().rank(query="O'zbekiston yangiliklar", documents=candidates)
    for doc in scored:
        print(doc.url, doc.score, doc.explanation)
"""

from tora.scoring import TORA, ScoredDocument  # noqa: F401

__all__ = ["TORA", "ScoredDocument"]
__version__ = "1.0.0"
