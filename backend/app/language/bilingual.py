"""Telugu (te), English (en), code-switching (te-en), and Roman Telugu (te-roman) intelligence.

Ported cleanly from john-ai-brain into the unified JOHN AI backend (SQLAlchemy, user-scoped).
Does not assume Romanized Telugu has a single standardized spelling.
"""

from __future__ import annotations

import re
from typing import Any, Literal

LanguageCode = Literal["en", "te", "te-en", "te-roman"]
LanguagePreference = Literal["auto", "en", "te", "te-en", "te-roman"]

SUPPORTED_LANGUAGES: list[dict[str, str]] = [
    {"code": "auto", "label": "Auto-Detect"},
    {"code": "en", "label": "English"},
    {"code": "te", "label": "తెలుగు (Telugu)"},
    {"code": "te-en", "label": "Telugu + English"},
    {"code": "te-roman", "label": "Roman Telugu"},
]

_TELUGU_RE = re.compile(r"[\u0C00-\u0C7F]")
_LATIN_RE = re.compile(r"[A-Za-z]")
_WORD_RE = re.compile(r"[a-zA-Z]+")

# Curated high-frequency Roman Telugu markers across common spelling variants
_ROMAN_TELUGU_MARKERS = frozenset(
    {
        "namaskaram", "namaste", "ela", "unnaru", "unnava", "unnadu", "unnavu",
        "bagunnara", "bagunna", "baagunna", "baagunnara", "cheppu", "cheppandi",
        "cheyi", "cheyandi", "cheyyi", "cheyyandi", "kavali", "kaavali", "vaddhu",
        "vaddu", "nenu", "meeru", "nuvvu", "naaku", "naku", "meeku", "manam",
        "entidi", "emi", "emiti", "ekkada", "eppudu", "enduku", "dhanyavadalu",
        "dhanyavaadalu", "telugu", "inka", "chudu", "chudandi", "rayi", "raayi",
        "teruvu", "pani", "avasaram", "sari", "artham", "ainda", "ayyinda",
        "kaadu", "kadu", "avunu", "ledhu", "ledu", "vachindi", "pondi", "randi",
        "kurchondi", "thelustunda", "telusa", "telusu", "gurinchi", "kuda",
        "kooda", "ippudu", "repu", "ninna", "malli", "manchi", "chala", "chaala",
    }
)

_STRONG_SINGLE_MARKERS = frozenset(
    {
        "namaskaram", "bagunnara", "baagunnara", "dhanyavadalu",
        "dhanyavaadalu", "cheppandi", "cheyandi", "cheyyandi", "chudandi",
    }
)


def detect_language(text: str) -> dict[str, Any]:
    """Detect English, Telugu script, Telugu-English code-mixed, or Roman Telugu text."""
    has_te = bool(_TELUGU_RE.search(text))
    has_en = bool(_LATIN_RE.search(text))
    tokens = {w.lower() for w in _WORD_RE.findall(text)}
    roman_hits = sorted(tokens & _ROMAN_TELUGU_MARKERS)

    if has_te and has_en:
        code: LanguageCode = "te-en"
        label = "Telugu + English (code-mixed)"
    elif has_te:
        code = "te"
        label = "Telugu (తెలుగు)"
    elif len(roman_hits) >= 2 or (len(roman_hits) == 1 and roman_hits[0] in _STRONG_SINGLE_MARKERS):
        code = "te-roman"
        label = "Roman Telugu"
    else:
        code = "en"
        label = "English"

    return {
        "language": code,
        "label": label,
        "has_telugu_script": has_te,
        "has_latin_script": has_en,
        "roman_telugu_markers": roman_hits,
    }


def resolve_language(text: str, preference: str | None = "auto") -> dict[str, Any]:
    """Resolve effective response language from input detection and user preference."""
    detected = detect_language(text)
    pref = (preference or "auto").strip().lower()
    if pref in ("en", "te", "te-en", "te-roman"):
        return {
            **detected,
            "response_language": pref,
            "source": "user_preference",
        }
    return {
        **detected,
        "response_language": detected["language"],
        "source": "auto_detected",
    }


def bilingual_system_instruction(language: str) -> str:
    if language == "te":
        return (
            "Respond clearly and naturally in everyday spoken Telugu (సహజమైన వాడుక తెలుగు), "
            "the way a helpful friend speaks in real conversation — avoid overly formal or bookish phrasing. "
            "Keep technical identifiers, filenames, commands, and code blocks accurate in English. "
            "Prioritize factual accuracy: never guess or invent results, and say clearly if something is unverified."
        )
    if language == "te-en":
        return (
            "Respond naturally using everyday Telugu and English (code-mixed Tenglish/Telugu), "
            "matching the user's conversational tone. Keep code, commands, and technical terms accurate in English. "
            "Prioritize factual accuracy: never guess or fabricate tool output."
        )
    if language == "te-roman":
        return (
            "The user communicated in Romanized Telugu (Telugu written in English letters, spelling may vary). "
            "Understand the Telugu intent accurately and reply in natural, everyday conversational Roman Telugu "
            "with accurate English technical terms. Prioritize accuracy and admit clearly when something is unverified."
        )
    return (
        "Respond clearly, naturally, and concisely in English. "
        "Prioritize factual accuracy: never fabricate facts or unverified tool results."
    )
