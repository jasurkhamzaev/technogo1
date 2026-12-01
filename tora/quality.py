"""
tora.quality — Content quality model
======================================
A content-based quality score for a document.

Signals used (NO link counts, NO PageRank, NO domain allow-lists)
------------------------------------------------------------------
- Text length (word count)
- Information density (unique words / total words)
- Title quality (length, no generic filler)
- Heading structure
- Boilerplate ratio (navigation / cookie text)
- Spam probability (repetition, stuffing — see document_understanding)

All signals are normalised to [0, 1] and combined with fixed weights that
sum to 1.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from tora.document_understanding import DocumentUnderstanding
from tora.config import TORAConfig


@dataclass
class QualityScore:
    """Quality sub-scores for one document, each in [0, 1]."""
    length_score:      float = 0.0
    density_score:     float = 0.0
    title_score:       float = 0.0
    structure_score:   float = 0.0
    boilerplate_score: float = 0.0   # inverse of boilerplate ratio
    spam_score:        float = 0.0   # inverse of spam probability
    verified_bonus:    float = 0.0   # always 0.0; kept for API compatibility
    combined:          float = 0.0


_GENERIC_TITLE_RE = re.compile(
    r"^(untitled|no title|home|homepage|index|page \d+|error \d+|bosh sahifa|главная)$",
    re.IGNORECASE,
)


def _length_score(word_count: int) -> float:
    """
    Soft mapping from word count to a [0, 1] quality signal.

    -   0–29  words  → 0.0
    -  30–99  words  → linear 0.0 → 0.4
    - 100–499 words  → linear 0.4 → 0.9
    - 500+    words  → 0.9 → 1.0 (reached at 2 500 words)
    """
    if word_count < 30:
        return 0.0
    if word_count < 100:
        return 0.4 * (word_count - 30) / 70
    if word_count < 500:
        return 0.4 + 0.5 * (word_count - 100) / 400
    return min(0.9 + 0.1 * (word_count - 500) / 2000, 1.0)


def _density_score(unique_count: int, total_count: int) -> float:
    """
    Lexical richness (type-token ratio), length-corrected.

    Long texts naturally repeat words, so the ratio that counts as healthy
    falls from 0.6 for short texts towards 0.25 for very long ones.
    """
    if total_count == 0:
        return 0.0
    ttr = unique_count / total_count
    if ttr < 0.1:
        return 0.0
    healthy = max(0.25, 0.6 - 0.35 * min(total_count, 3000) / 3000)
    return min(ttr / healthy, 1.0)


def _title_quality(title: str) -> float:
    """
    Title quality in [0, 1].

    Penalises missing, very short, generic and all-caps titles; rewards a
    10–110 character title in normal case.
    """
    if not title:
        return 0.0
    if len(title) < 3:
        return 0.1
    if _GENERIC_TITLE_RE.match(title.strip()):
        return 0.1
    if title.isupper() and len(title) > 20:
        return 0.3
    length_ok = 0.5 if 10 <= len(title) <= 110 else 0.2
    mixed_case = 0.5 if (title[0].isupper() and not title.isupper()) else 0.2
    return length_ok + mixed_case


def _structure_score(heading_count: int) -> float:
    """0 headings → 0.0, 1 → 0.4, 2 → 0.7, then +0.1 each up to 1.0."""
    if heading_count == 0:
        return 0.0
    if heading_count == 1:
        return 0.4
    if heading_count == 2:
        return 0.7
    return min(0.7 + 0.1 * (heading_count - 2), 1.0)


class QualityScorer:
    """Computes a content-based quality score in [0, 1]."""

    # Hand-set weights (sum to 1.0); not yet tuned on labelled data.
    _W_LENGTH      = 0.30
    _W_DENSITY     = 0.20
    _W_TITLE       = 0.15
    _W_STRUCTURE   = 0.10
    _W_BOILERPLATE = 0.10
    _W_SPAM        = 0.15

    def __init__(self, config: Optional[TORAConfig] = None):
        self.cfg = config or TORAConfig()

    def score(self, doc: DocumentUnderstanding) -> QualityScore:
        length  = _length_score(doc.word_count)
        density = _density_score(doc.unique_word_count, doc.word_count)
        title   = _title_quality(doc.title)
        struct  = _structure_score(doc.heading_count)
        bp      = 1.0 - doc.boilerplate_ratio
        spam    = 1.0 - doc.spam_probability

        combined = (
            self._W_LENGTH      * length
            + self._W_DENSITY     * density
            + self._W_TITLE       * title
            + self._W_STRUCTURE   * struct
            + self._W_BOILERPLATE * bp
            + self._W_SPAM        * spam
        )

        return QualityScore(
            length_score      = length,
            density_score     = density,
            title_score       = title,
            structure_score   = struct,
            boilerplate_score = bp,
            spam_score        = spam,
            combined          = min(max(combined, 0.0), 1.0),
        )
