"""
tora.language — language identification for TechnoGO's priority languages
==========================================================================
Dependency-free detector for Uzbek (Latin and Cyrillic), Kazakh, Kyrgyz,
Turkish, Azerbaijani, Turkmen, Russian and English.

Evidence combined per language:

* function-word hits (strongest signal on running text),
* letters that only some alphabets contain (``ў`` → Uzbek, ``ə`` → Azerbaijani),
* for very short Latin strings, typical Uzbek orthography (``o'``, ``g'``).

The detector returns ``UNKNOWN`` instead of guessing when there is no
evidence; rankers must treat that as "no language preference".
"""

from __future__ import annotations

import re
from typing import Dict, Tuple

UNKNOWN = "und"
SUPPORTED = ("uz", "kk", "ky", "tr", "az", "tk", "ru", "en")
TURKIC = frozenset({"uz", "kk", "ky", "tr", "az", "tk"})

_WORD_RE = re.compile(r"[^\W\d_]+(?:['\u02bb\u02bc\u2018\u2019`][^\W\d_]+)*")
_APOS_RE = re.compile(r"['\u02bb\u02bc\u2018\u2019`]")

_STOPWORDS: Dict[str, frozenset] = {
    "uz": frozenset({
        "va", "bilan", "uchun", "ham", "bu", "bir", "emas", "yoki", "lekin",
        "bo'lgan", "bo'ladi", "bo'yicha", "haqida", "qilish", "kerak", "mumkin",
        "esa", "shu", "har", "deb", "edi", "uning", "ular", "biz", "yil",
        "ва", "билан", "учун", "ҳам", "бу", "бир", "эмас", "ёки", "лекин",
        "бўлган", "бўлади", "бўйича", "ҳақида", "қилиш", "керак", "мумкин",
        "эса", "шу", "ҳар", "деб", "эди", "унинг", "улар", "йил",
    }),
    "kk": frozenset({
        "және", "үшін", "бұл", "бір", "емес", "туралы", "мен", "деп", "болып",
        "бойынша", "арқылы", "немесе", "жыл", "ол", "осы", "бар", "жоқ", "қазақстан",
    }),
    "ky": frozenset({
        "жана", "үчүн", "бул", "бир", "эмес", "менен", "боюнча", "жөнүндө",
        "аркылуу", "же", "жыл", "ал", "ушул", "деген", "болуп", "кыргызстан",
        "кыргыз", "ошондой",
    }),
    "tr": frozenset({
        "ve", "bir", "bu", "için", "ile", "de", "da", "olarak", "daha", "çok",
        "değil", "gibi", "ama", "veya", "hakkında", "olan", "kadar", "sonra", "türkiye",
    }),
    "az": frozenset({
        "və", "bir", "bu", "üçün", "ilə", "də", "da", "olan", "deyil", "haqqında",
        "kimi", "amma", "sonra", "daha", "çox", "azərbaycan", "edir",
    }),
    "tk": frozenset({
        "we", "bir", "bu", "üçin", "bilen", "hem", "däl", "barada", "ýa", "ýaly",
        "soň", "has", "köp", "türkmenistan", "türkmenistanyň", "edýär",
    }),
    "ru": frozenset({
        "и", "в", "на", "не", "что", "это", "как", "по", "для", "из", "от",
        "при", "о", "с", "к", "за", "или", "но", "его", "их", "был", "году", "также",
    }),
    "en": frozenset({
        "the", "and", "of", "to", "in", "is", "for", "on", "with", "that",
        "this", "are", "was", "by", "from", "as", "at", "it", "what", "how",
    }),
}

# (regex, {language: weight}) — letters that discriminate between alphabets.
_CHAR_EVIDENCE = [
    (re.compile(r"[ў]"), {"uz": 3.0}),
    (re.compile(r"[ҳ]"), {"uz": 2.0}),
    (re.compile(r"[қғ]"), {"uz": 1.0, "kk": 1.0}),
    (re.compile(r"[әұі]"), {"kk": 3.0}),
    (re.compile(r"[ңөү]"), {"ky": 1.5, "kk": 1.0}),
    (re.compile(r"[ыэщ]"), {"ru": 1.0, "ky": 0.3, "kk": 0.3}),
    (re.compile(r"[ə]"), {"az": 3.0}),
    (re.compile(r"[ığ]"), {"tr": 1.5, "az": 1.0}),
    (re.compile(r"[ňýž]"), {"tk": 3.0}),
    (re.compile(r"[ä]"), {"tk": 1.5}),
    (re.compile(r"[çşöü]"), {"tr": 0.7, "az": 0.6, "tk": 0.6}),
    (re.compile(r"\b\w*[og]['\u02bb\u02bc\u2018\u2019`]\w+"), {"uz": 3.0}),
]

_CYRILLIC_RE = re.compile(r"[\u0400-\u04ff]")
_LATIN_RE = re.compile(r"[a-z\u00c0-\u024f\u0259]")
_UZ_LATIN_HINT_RE = re.compile(r"\b\w+(?:ning|larni|lari|yoti|iston|dagi)\b|q(?!u)")


def detect_language(text: str) -> Tuple[str, float]:
    """
    Identify the language of *text*.

    Returns ``(code, confidence)`` where *code* is one of ``SUPPORTED`` or
    ``UNKNOWN`` and *confidence* is in [0, 1].
    """
    if not text:
        return UNKNOWN, 0.0
    lower = text[:12000].lower()
    cyrillic = len(_CYRILLIC_RE.findall(lower))
    latin = len(_LATIN_RE.findall(lower))
    if cyrillic + latin == 0:
        return UNKNOWN, 0.0
    is_cyrillic = cyrillic >= latin
    candidates = ("uz", "kk", "ky", "ru") if is_cyrillic else ("uz", "tr", "az", "tk", "en")

    words = [_APOS_RE.sub("'", w) for w in _WORD_RE.findall(lower)]
    if not words:
        return UNKNOWN, 0.0

    scores: Dict[str, float] = {lang: 0.0 for lang in candidates}
    for word in words:
        for lang in candidates:
            if word in _STOPWORDS[lang]:
                scores[lang] += 1.0
    for pattern, weights in _CHAR_EVIDENCE:
        hits = len(pattern.findall(lower))
        if hits:
            for lang, weight in weights.items():
                if lang in scores:
                    scores[lang] += weight * min(hits, 5)

    if is_cyrillic:
        # Plain Cyrillic with no distinguishing letters is Russian by default.
        scores["ru"] += 0.5
    elif _UZ_LATIN_HINT_RE.search(lower):
        scores["uz"] += 0.6

    best = max(scores, key=lambda lang: scores[lang])
    best_score = scores[best]
    if best_score <= 0:
        return UNKNOWN, 0.0
    total = sum(scores.values())
    margin = best_score / total if total else 0.0
    evidence = min(1.0, best_score / max(3.0, min(len(words), 60) * 0.25))
    return best, round(margin * evidence, 4)
