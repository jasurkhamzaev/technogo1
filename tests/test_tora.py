"""
tests/test_tora.py — Unit tests for TORA modules
=================================================
Run with:
    pytest tests/test_tora.py -v
"""

from __future__ import annotations

import math
import pytest
from datetime import datetime, timezone

# ── Imports ───────────────────────────────────────────────────────────────────

from tora.query_understanding import (
    analyse_query, detect_language, tokenize,
    classify_intent, QueryIntent, estimate_freshness_need,
)
from tora.document_understanding import analyse_document, _boilerplate_ratio
from tora.quality import _length_score, _density_score, _title_quality, _structure_score
from tora.lexical import bm25_field, phrase_match_score, LexicalScorer
from tora.semantic import NullSemanticEncoder, SemanticScorer
from tora.quality import QualityScorer
from tora.freshness import exponential_decay, blended_freshness, FreshnessScorer
from tora.scoring import TORA, _coverage_score, _language_score, _intent_score
from tora.config import TORAConfig


# ─────────────────────────────────────────────────────────────────────────────
# Fixtures
# ─────────────────────────────────────────────────────────────────────────────

SAMPLE_DOC_ROW = {
    "url": "https://kun.uz/news/2025/01/01/sample",
    "domain": "kun.uz",
    "title": "O'zbekistonda inflyatsiya 2025-yilda kamaydi",
    "description": "Moliya vazirligi ma'lumotlariga ko'ra inflyatsiya darajasi 9% ga tushdi.",
    "content": (
        "O'zbekiston 2025-yilda inflyatsiya darajasi sezilarli kamaydi. "
        "Moliya vazirligi statistikasi bo'yicha yillik inflyatsiya 9 foizni tashkil etdi. "
        "Mutaxassislar bu ko'rsatkich mamlakatning iqtisodiy barqarorligi uchun ijobiy signal "
        "ekanligini ta'kidlamoqda. Markaziy bank asosiy stavkani o'zgartirmadi. "
        "Ekspertlar o'sish sur'atlarini yaxshi deb baholaydi."
    ),
    "is_verified": True,
    "fetched_at": "2025-06-15T10:00:00",
}

SPAM_DOC_ROW = {
    "url": "https://spam-site.example/page",
    "domain": "spam-site.example",
    "title": "Buy cheap cheap cheap",
    "description": "",
    "content": "buy buy buy cheap cheap cheap buy buy buy cheap cheap buy",
    "is_verified": False,
    "fetched_at": "2020-01-01T00:00:00",
}

GOOD_QUERY = "O'zbekiston inflyatsiya 2025"
NEWS_QUERY  = "bugungi yangiliklar"
NAV_QUERY   = "kun.uz sayt"


# ─────────────────────────────────────────────────────────────────────────────
# 1. Query Understanding
# ─────────────────────────────────────────────────────────────────────────────

class TestQueryUnderstanding:

    def test_detect_language_uzbek(self):
        assert detect_language("O'zbekiston inflyatsiya darajasi") == "uz"

    def test_detect_language_russian(self):
        lang = detect_language("инфляция в Узбекистане что это")
        assert lang == "ru"

    def test_detect_language_english(self):
        lang = detect_language("inflation in Uzbekistan 2025")
        assert lang == "en"

    def test_tokenize_basic(self):
        tokens = tokenize("O'zbekiston inflyatsiya 2025")
        # Tokens are script-folded: apostrophes are dropped so that
        # "O'zbekiston", "Ozbekiston" and "Ўзбекистон" are one term.
        assert "ozbekiston" in tokens
        assert "inflyatsiya" in tokens
        assert "2025" in tokens

    def test_tokenize_deduplication(self):
        tokens = tokenize("salom salom dunyo")
        assert tokens.count("salom") == 1

    def test_tokenize_removes_single_chars(self):
        tokens = tokenize("a b c hello")
        assert "a" not in tokens
        assert "hello" in tokens

    def test_intent_news(self):
        tokens = tokenize("bugungi yangiliklar")
        intent = classify_intent(tokens, "bugungi yangiliklar")
        assert intent == QueryIntent.NEWS

    def test_intent_navigational(self):
        tokens = tokenize("kun.uz sayt")
        intent = classify_intent(tokens, "kun.uz sayt")
        assert intent == QueryIntent.NAVIGATIONAL

    def test_intent_factual(self):
        tokens = tokenize("O'zbekiston poytaxti nima")
        intent = classify_intent(tokens, "O'zbekiston poytaxti nima")
        assert intent == QueryIntent.FACTUAL

    def test_freshness_need_news(self):
        qu = analyse_query("bugungi yangiliklar")
        assert qu.freshness_need >= 0.8

    def test_freshness_need_timeless(self):
        qu = analyse_query("Samarqand tarixi")
        assert qu.freshness_need <= 0.1

    def test_full_analyse_query(self):
        qu = analyse_query(GOOD_QUERY)
        assert qu.language == "uz"
        assert len(qu.tokens) > 0
        assert qu.intent == QueryIntent.INFORMATIONAL


# ─────────────────────────────────────────────────────────────────────────────
# 2. Document Understanding
# ─────────────────────────────────────────────────────────────────────────────

class TestDocumentUnderstanding:

    def test_analyse_sample_doc(self):
        du = analyse_document(SAMPLE_DOC_ROW)
        assert du.url == SAMPLE_DOC_ROW["url"]
        assert du.language == "uz"
        assert du.word_count > 0
        assert du.spam_probability < 0.5

    def test_spam_doc_detection(self):
        du = analyse_document(SPAM_DOC_ROW)
        assert du.spam_probability > 0.3

    def test_length_score(self):
        assert _length_score(0) == 0.0
        assert _length_score(20) == 0.0
        assert 0.0 < _length_score(60) < 0.4
        assert _length_score(300) > 0.4
        assert _length_score(1000) > 0.9

    def test_density_score(self):
        assert _density_score(0, 0) == 0.0
        assert _density_score(5, 100) < 0.5   # low diversity
        assert _density_score(70, 100) > 0.8  # high diversity

    def test_title_quality_generic(self):
        score = _title_quality("Home")
        assert score < 0.5

    def test_title_quality_good(self):
        score = _title_quality("O'zbekistonda inflyatsiya 2025-yilda kamaydi")
        assert score >= 0.5

    def test_structure_score(self):
        assert _structure_score(0) == 0.0
        assert _structure_score(1) == 0.4
        assert _structure_score(3) > 0.7

    def test_boilerplate_ratio(self):
        clean = "This is a great article about Uzbekistan economy"
        bp_heavy = "copyright all rights reserved subscribe privacy policy cookie"
        assert _boilerplate_ratio(clean) < 0.1
        assert _boilerplate_ratio(bp_heavy) > 0.3

    def test_age_days_positive(self):
        du = analyse_document(SAMPLE_DOC_ROW)
        assert du.age_days >= 0.0


# ─────────────────────────────────────────────────────────────────────────────
# 3. Lexical Scoring
# ─────────────────────────────────────────────────────────────────────────────

class TestLexical:

    def test_bm25_zero_for_missing_term(self):
        score = bm25_field(["missing"], ["hello", "world"])
        assert score == 0.0

    def test_bm25_positive_for_matching_term(self):
        score = bm25_field(["inflyatsiya"], ["inflyatsiya", "o'zbekiston", "2025"])
        assert score > 0

    def test_bm25_higher_for_more_matches(self):
        s1 = bm25_field(["a"], ["a", "b", "c"])
        s2 = bm25_field(["a"], ["a", "a", "a", "b", "c"])
        # BM25 saturates; s2 should be >= s1
        assert s2 >= s1

    def test_phrase_match_exact(self):
        assert phrase_match_score("O'zbekiston inflyatsiya", "O'zbekiston inflyatsiya 2025 statistika") == 1.0

    def test_phrase_match_no_match(self):
        assert phrase_match_score("bugungi yangiliklar", "iqtisodiy ko'rsatkichlar") == 0.0

    def test_lexical_scorer_good_doc(self):
        scorer = LexicalScorer()
        qu = analyse_query(GOOD_QUERY)
        du = analyse_document(SAMPLE_DOC_ROW)
        scores = scorer.score(qu, du)
        assert scores.combined > 0.0
        assert 0.0 <= scores.combined <= 1.0

    def test_lexical_scorer_spam_doc_lower(self):
        scorer = LexicalScorer()
        qu  = analyse_query(GOOD_QUERY)
        du_good = analyse_document(SAMPLE_DOC_ROW)
        du_spam = analyse_document(SPAM_DOC_ROW)
        good_score = scorer.score(qu, du_good).combined
        spam_score = scorer.score(qu, du_spam).combined
        assert good_score >= spam_score


# ─────────────────────────────────────────────────────────────────────────────
# 4. Semantic Scoring (NullEncoder)
# ─────────────────────────────────────────────────────────────────────────────

class TestSemantic:

    def test_null_encoder_returns_zero(self):
        scorer = SemanticScorer(NullSemanticEncoder())
        qu = analyse_query(GOOD_QUERY)
        du = analyse_document(SAMPLE_DOC_ROW)
        result = scorer.score(qu, du)
        assert result.similarity == 0.0
        assert result.combined   == 0.0

    def test_cosine_similarity_identical(self):
        from tora.semantic import SemanticEncoder
        a = [1.0, 0.0, 0.0]
        assert SemanticEncoder.cosine_similarity(a, a) == pytest.approx(1.0)

    def test_cosine_similarity_orthogonal(self):
        from tora.semantic import SemanticEncoder
        a = [1.0, 0.0]
        b = [0.0, 1.0]
        assert SemanticEncoder.cosine_similarity(a, b) == pytest.approx(0.0)


# ─────────────────────────────────────────────────────────────────────────────
# 5. Quality Scoring
# ─────────────────────────────────────────────────────────────────────────────

class TestQuality:

    def test_good_doc_higher_quality(self):
        scorer = QualityScorer()
        q_good = scorer.score(analyse_document(SAMPLE_DOC_ROW))
        q_spam = scorer.score(analyse_document(SPAM_DOC_ROW))
        assert q_good.combined > q_spam.combined

    def test_quality_in_range(self):
        scorer = QualityScorer()
        q = scorer.score(analyse_document(SAMPLE_DOC_ROW))
        assert 0.0 <= q.combined <= 1.0

    def test_verified_domain_receives_bonus(self):
        scorer = QualityScorer()
        du_verified = analyse_document(SAMPLE_DOC_ROW)   # is_verified = True
        du_unverified = analyse_document({**SAMPLE_DOC_ROW, "is_verified": False})
        assert scorer.score(du_verified).combined >= scorer.score(du_unverified).combined


# ─────────────────────────────────────────────────────────────────────────────
# 6. Freshness
# ─────────────────────────────────────────────────────────────────────────────

class TestFreshness:

    def test_decay_new_document(self):
        assert exponential_decay(0) == pytest.approx(1.0)

    def test_decay_half_life(self):
        assert exponential_decay(90, half_life_days=90) == pytest.approx(0.5)

    def test_decay_old_document(self):
        assert exponential_decay(3650) < 0.01  # ~10 years old

    def test_blended_timeless_always_1(self):
        # freshness_need = 0 → always 1.0 regardless of age
        assert blended_freshness(3000, freshness_need=0.0) == pytest.approx(1.0)

    def test_blended_news_old_doc_penalised(self):
        # freshness_need = 1.0, old doc → close to decay value
        old_score = blended_freshness(365, freshness_need=1.0)
        assert old_score < 0.5

    def test_freshness_scorer_news_query_prefers_fresh(self):
        scorer = FreshnessScorer()
        qu_news = analyse_query("bugungi yangiliklar")

        # The URL carries no date, so the crawl date is the only age evidence.
        undated = {**SAMPLE_DOC_ROW, "url": "https://kun.uz/news/sample"}
        fresh_doc = {**undated, "fetched_at": datetime.now(timezone.utc).isoformat()}
        old_doc   = {**undated, "fetched_at": "2018-01-01T00:00:00"}

        score_fresh = scorer.score(qu_news, analyse_document(fresh_doc)).combined
        score_old   = scorer.score(qu_news, analyse_document(old_doc)).combined
        assert score_fresh > score_old


# ─────────────────────────────────────────────────────────────────────────────
# 7. TORA Full Integration
# ─────────────────────────────────────────────────────────────────────────────

class TestTORA:

    def test_tora_returns_sorted_results(self):
        tora = TORA()
        rows = [SAMPLE_DOC_ROW, SPAM_DOC_ROW]
        results = tora.rank(GOOD_QUERY, rows)
        assert len(results) == 2
        assert results[0].score >= results[1].score

    def test_tora_good_doc_beats_spam(self):
        tora = TORA()
        results = tora.rank(GOOD_QUERY, [SPAM_DOC_ROW, SAMPLE_DOC_ROW])
        assert results[0].url == SAMPLE_DOC_ROW["url"]

    def test_tora_scores_non_negative(self):
        tora = TORA()
        for res in tora.rank(GOOD_QUERY, [SAMPLE_DOC_ROW, SPAM_DOC_ROW]):
            assert res.score >= 0.0

    def test_tora_explanation_has_required_keys(self):
        tora    = TORA()
        results = tora.rank(GOOD_QUERY, [SAMPLE_DOC_ROW])
        exp     = results[0].explanation
        for key in ("lexical", "semantic", "coverage", "quality", "freshness",
                    "spam_penalty", "duplicate_penalty"):
            assert key in exp, f"Missing explanation key: {key}"

    def test_tora_keyword_stuffing_not_ranked_first(self):
        """
        A document that repeats the query keyword 50 times but provides no
        useful content should NOT outrank a quality informational document.
        """
        stuffed = {
            "url": "https://stuffed.example/page",
            "domain": "stuffed.example",
            "title": "inflyatsiya inflyatsiya inflyatsiya",
            "description": "inflyatsiya " * 20,
            "content": "inflyatsiya " * 50,
            "is_verified": False,
            "fetched_at": "2025-01-01T00:00:00",
        }
        tora    = TORA()
        results = tora.rank(GOOD_QUERY, [stuffed, SAMPLE_DOC_ROW])
        assert results[0].url == SAMPLE_DOC_ROW["url"], (
            "Keyword-stuffed doc should not outrank a quality document"
        )

    def test_tora_domain_diversity(self):
        cap = 2
        cfg = TORAConfig(max_results_per_domain=cap)
        tora = TORA(config=cfg)
        same_domain_docs = [
            {**SAMPLE_DOC_ROW, "url": f"https://kun.uz/article/{i}"}
            for i in range(5)
        ]
        results = tora.rank(GOOD_QUERY, same_domain_docs, diversify=True)
        # First 'cap' results should be from kun.uz, rest pushed to end
        domain_counts: dict = {}
        for r in results[:cap]:
            d = r.doc.domain if r.doc else ""
            domain_counts[d] = domain_counts.get(d, 0) + 1
        for d, cnt in domain_counts.items():
            assert cnt <= cap

    def test_tora_language_score(self):
        cfg = TORAConfig()
        # Same language
        assert _language_score("uz", "uz", cfg) == cfg.language_same_boost
        # Related language
        assert _language_score("uz", "kk", cfg) == cfg.language_related_boost
        # Unrelated language
        assert _language_score("uz", "zh", cfg) == cfg.language_different_penalty

    def test_coverage_score_full_match(self):
        qu = analyse_query("inflyatsiya o'zbekiston 2025")
        du = analyse_document(SAMPLE_DOC_ROW)
        score = _coverage_score(qu, du)
        assert score > 0.5

    def test_coverage_score_empty_query(self):
        from tora.query_understanding import QueryUnderstanding
        empty_qu = QueryUnderstanding(raw_query="", tokens=[])
        du = analyse_document(SAMPLE_DOC_ROW)
        assert _coverage_score(empty_qu, du) == 0.0
