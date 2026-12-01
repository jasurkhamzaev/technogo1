"""
Run TORA tests without pytest — direct import and assertion checks.
Run this script from the TechnoGO bot directory:
    python scratch_test_tora.py
"""
import sys
import os
import traceback

# Make sure we run from the project root
ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def run_all_tests() -> tuple[int, int, list[str]]:
    passed = 0
    failed = 0
    errors: list[str] = []

    def ok(name: str):
        nonlocal passed
        passed += 1
        print(f"  ✓ {name}")

    def fail(name: str, reason: Exception | str):
        nonlocal failed
        failed += 1
        msg = f"  ✗ {name}: {reason}"
        errors.append(msg)
        print(msg)

    print("\n" + "=" * 60)
    print("  TORA Module Quick Sanity Check")
    print("=" * 60)

    # ── 1. Imports ───────────────────────────────────────────────────────────
    print("\n[1] Imports")
    try:
        from tora.config import TORAConfig
        ok("tora.config imported")
    except Exception as e:
        fail("tora.config import", e)

    try:
        from tora.query_understanding import analyse_query, detect_language, tokenize, QueryIntent
        ok("tora.query_understanding imported")
    except Exception as e:
        fail("tora.query_understanding import", e)

    try:
        from tora.document_understanding import analyse_document
        ok("tora.document_understanding imported")
    except Exception as e:
        fail("tora.document_understanding import", e)

    try:
        from tora.lexical import bm25_field, LexicalScorer
        ok("tora.lexical imported")
    except Exception as e:
        fail("tora.lexical import", e)

    try:
        from tora.semantic import NullSemanticEncoder, SemanticScorer
        ok("tora.semantic imported")
    except Exception as e:
        fail("tora.semantic import", e)

    try:
        from tora.quality import QualityScorer
        ok("tora.quality imported")
    except Exception as e:
        fail("tora.quality import", e)

    try:
        from tora.freshness import FreshnessScorer, exponential_decay
        ok("tora.freshness imported")
    except Exception as e:
        fail("tora.freshness import", e)

    try:
        from tora.scoring import TORA, ScoredDocument
        ok("tora.scoring imported")
    except Exception as e:
        fail("tora.scoring import", e)
        traceback.print_exc()

    # ── 2. Query Understanding ───────────────────────────────────────────────
    print("\n[2] Query Understanding")
    try:
        lang = detect_language("O'zbekiston inflyatsiya darajasi")
        assert lang == "uz", f"Expected 'uz', got '{lang}'"
        ok("detect_language Uzbek")
    except Exception as e:
        fail("detect_language Uzbek", e)

    try:
        tokens = tokenize("O'zbekiston inflyatsiya 2025")
        assert "o'zbekiston" in tokens
        assert "2025" in tokens
        ok("tokenize basic")
    except Exception as e:
        fail("tokenize basic", e)

    try:
        qu = analyse_query("bugungi yangiliklar")
        assert qu.freshness_need >= 0.8, f"freshness_need={qu.freshness_need}"
        assert qu.intent == QueryIntent.NEWS
        ok("news query freshness & intent")
    except Exception as e:
        fail("news query", e)

    try:
        qu = analyse_query("Samarqand tarixi")
        assert qu.freshness_need <= 0.1, f"freshness_need={qu.freshness_need}"
        ok("timeless query freshness")
    except Exception as e:
        fail("timeless query", e)

    # ── 3. Document Understanding ────────────────────────────────────────────
    print("\n[3] Document Understanding")
    GOOD_ROW = {
        "url": "https://kun.uz/news/sample",
        "domain": "kun.uz",
        "title": "O'zbekistonda inflyatsiya 2025-yilda kamaydi",
        "description": "Moliya vazirligi ma'lumotlariga ko'ra inflyatsiya 9% ga tushdi.",
        "content": (
            "O'zbekiston 2025-yilda inflyatsiya darajasi sezilarli kamaydi. "
            "Moliya vazirligi statistikasi bo'yicha yillik inflyatsiya 9 foizni tashkil etdi. "
            "Mutaxassislar bu mamlakatning iqtisodiy barqarorligi uchun ijobiy signal deydi. "
            "Markaziy bank asosiy stavkani o'zgartirmadi."
        ),
        "is_verified": True,
        "fetched_at": "2025-06-15T10:00:00",
    }
    SPAM_ROW = {
        "url": "https://spam.example/page",
        "domain": "spam.example",
        "title": "Buy cheap cheap cheap",
        "description": "",
        "content": "buy buy buy cheap cheap cheap buy buy buy cheap cheap buy",
        "is_verified": False,
        "fetched_at": "2020-01-01T00:00:00",
    }
    try:
        du = analyse_document(GOOD_ROW)
        assert du.word_count > 0
        assert du.language == "uz"
        ok("good doc analysis")
    except Exception as e:
        fail("good doc analysis", e)

    try:
        du_spam = analyse_document(SPAM_ROW)
        assert du_spam.spam_probability > 0.3, f"spam_prob={du_spam.spam_probability}"
        ok("spam doc detected")
    except Exception as e:
        fail("spam doc detection", e)

    # ── 4. Lexical ───────────────────────────────────────────────────────────
    print("\n[4] Lexical Scoring")
    try:
        s = bm25_field(["inflyatsiya"], ["inflyatsiya", "o'zbekiston", "2025"])
        assert s > 0, f"BM25 = {s}"
        ok("BM25 positive match")
    except Exception as e:
        fail("BM25 positive match", e)

    try:
        s = bm25_field(["missing"], ["hello", "world"])
        assert s == 0.0
        ok("BM25 zero for missing term")
    except Exception as e:
        fail("BM25 zero miss", e)

    try:
        scorer = LexicalScorer()
        qu = analyse_query("O'zbekiston inflyatsiya 2025")
        du = analyse_document(GOOD_ROW)
        scores = scorer.score(qu, du)
        assert scores.combined > 0, f"combined={scores.combined}"
        assert 0 <= scores.combined <= 1, f"out of range: {scores.combined}"
        ok("LexicalScorer combined score")
    except Exception as e:
        fail("LexicalScorer", e)

    # ── 5. Freshness ─────────────────────────────────────────────────────────
    print("\n[5] Freshness")
    try:
        assert abs(exponential_decay(0) - 1.0) < 1e-9
        assert abs(exponential_decay(90, 90) - 0.5) < 1e-6
        ok("exponential_decay values")
    except Exception as e:
        fail("exponential_decay", e)

    # ── 6. Quality ───────────────────────────────────────────────────────────
    print("\n[6] Quality")
    try:
        scorer = QualityScorer()
        q_good = scorer.score(analyse_document(GOOD_ROW))
        q_spam = scorer.score(analyse_document(SPAM_ROW))
        assert q_good.combined > q_spam.combined, \
            f"good={q_good.combined:.4f} spam={q_spam.combined:.4f}"
        ok("good doc > spam doc quality")
    except Exception as e:
        fail("quality comparison", e)

    # ── 7. Full TORA ─────────────────────────────────────────────────────────
    print("\n[7] Full TORA Ranking")
    try:
        tora = TORA()
        results = tora.rank("O'zbekiston inflyatsiya 2025", [SPAM_ROW, GOOD_ROW])
        assert len(results) == 2
        assert results[0].score >= results[1].score
        ok("results sorted descending")
    except Exception as e:
        fail("results sorted", e)
        traceback.print_exc()

    try:
        tora = TORA()
        results = tora.rank("O'zbekiston inflyatsiya 2025", [SPAM_ROW, GOOD_ROW])
        assert results[0].url == GOOD_ROW["url"], \
            f"Top result is {results[0].url}, expected {GOOD_ROW['url']}"
        ok("good doc ranks above spam")
    except Exception as e:
        fail("good > spam ranking", e)

    try:
        # Keyword stuffing adversarial test
        stuffed = {
            "url": "https://stuffed.example/page",
            "domain": "stuffed.example",
            "title": "inflyatsiya inflyatsiya inflyatsiya",
            "description": "inflyatsiya " * 20,
            "content": "inflyatsiya " * 50,
            "is_verified": False,
            "fetched_at": "2025-01-01T00:00:00",
        }
        tora = TORA()
        results = tora.rank("O'zbekiston inflyatsiya 2025", [stuffed, GOOD_ROW])
        assert results[0].url == GOOD_ROW["url"], \
            f"Keyword stuffing won! Top={results[0].url}"
        ok("keyword stuffing rejected")
    except Exception as e:
        fail("keyword stuffing test", e)

    try:
        tora = TORA()
        results = tora.rank("O'zbekiston inflyatsiya", [GOOD_ROW])
        exp = results[0].explanation
        for key in ("lexical", "semantic", "coverage", "quality", "freshness",
                    "spam_penalty", "duplicate_penalty"):
            assert key in exp, f"Missing key: {key}"
        ok("explanation keys present")
    except Exception as e:
        fail("explanation keys", e)

    # ── Summary ──────────────────────────────────────────────────────────────
    print("\n" + "=" * 60)
    print(f"  Result: {passed} passed, {failed} failed")
    if errors:
        print("\nFailed tests:")
        for err in errors:
            print(err)
    print("=" * 60)
    return passed, failed, errors


if __name__ == "__main__":
    p, f, errs = run_all_tests()
    sys.exit(0 if f == 0 else 1)
