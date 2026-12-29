"""Telugu (te), English (en), code-switching (te-en), and Roman Telugu (te-roman) intelligence."""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from app.config import get_settings
from app.database.migrations import apply_v2_migrations
from app.database.sqlite import connect_db, init_schema

LanguageCode = Literal["en", "te", "te-en", "te-roman"]

_TELUGU_RE = re.compile(r"[\u0C00-\u0C7F]")
_LATIN_RE = re.compile(r"[A-Za-z]")
_WORD_RE = re.compile(r"[a-zA-Z]+")

# Curated high-frequency Roman Telugu markers for lightweight transliteration detection
_ROMAN_TELUGU_MARKERS = frozenset(
    {
        "namaskaram", "namaste", "ela", "unnaru", "unnava", "bagunnara", "bagunna",
        "cheppu", "cheppandi", "cheyi", "cheyandi", "kavali", "vaddhu", "vaddu",
        "nenu", "meeru", "nuvvu", "naaku", "meeku", "manam", "entidi", "emi",
        "ekkada", "eppudu", "enduku", "dhanyavadalu", "telugu", "inka", "chudu",
        "rayi", "teruvu", "pani", "avasaram", "sari", "artham", "ainda", "kaadu",
        "avunu", "ledhu", "ledu", "vachindi", "pondi", "randi", "kurchondi",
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
    elif len(roman_hits) >= 2 or (len(roman_hits) == 1 and roman_hits[0] in {"namaskaram", "bagunnara", "dhanyavadalu", "cheppandi", "cheyandi"}):
        code = "te-roman"
        label = "Roman Telugu (Telugu in English letters)"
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


def bilingual_system_instruction(language: LanguageCode) -> str:
    if language == "te":
        return "Respond clearly and naturally in Telugu (తెలుగు). Keep technical identifiers and code accurate."
    if language == "te-en":
        return "Respond clearly using natural Telugu and English (code-mixed) matching the user's style."
    if language == "te-roman":
        return (
            "The user wrote Roman Telugu (Telugu in English letters). Understand the Telugu intent accurately; "
            "respond naturally in clear Telugu/English matching their preferred setting."
        )
    return "Respond clearly and concisely in English."


class LanguageStore:
    def _connect(self):
        conn = connect_db(get_settings().sqlite_path)
        init_schema(conn)
        apply_v2_migrations(conn)
        return conn

    def get_preference(self) -> str:
        conn = self._connect()
        try:
            row = conn.execute("SELECT value_json FROM settings WHERE key = 'preferred_language'").fetchone()
        finally:
            conn.close()
        if row:
            try:
                return str(json.loads(row["value_json"]))
            except Exception:
                pass
        return get_settings().default_language

    def set_preference(self, language: LanguageCode) -> dict[str, str]:
        now = datetime.now(timezone.utc).isoformat()
        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT INTO settings (key, value_json, updated_at)
                VALUES ('preferred_language', ?, ?)
                ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at
                """,
                (json.dumps(language), now),
            )
            conn.commit()
        finally:
            conn.close()
        return {"preferred_language": language, "updated_at": now}

    def learn_term(
        self,
        *,
        term: str,
        translation: str,
        source_lang: LanguageCode = "en",
        target_lang: LanguageCode = "te",
        notes: str = "",
    ) -> dict[str, Any]:
        if not term.strip() or not translation.strip():
            raise ValueError("Both term and translation are required.")
        entry_id = uuid.uuid4().hex[:16]
        now = datetime.now(timezone.utc).isoformat()
        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT INTO language_terms (id, source_lang, target_lang, term, translation, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (entry_id, source_lang, target_lang, term.strip(), translation.strip(), notes.strip(), now),
            )
            conn.commit()
        finally:
            conn.close()
        return {
            "id": entry_id,
            "source_lang": source_lang,
            "target_lang": target_lang,
            "term": term.strip(),
            "translation": translation.strip(),
            "notes": notes.strip(),
            "created_at": now,
        }

    def list_terms(self, *, query: str | None = None, language: str | None = None) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if query and query.strip():
            like = f"%{query.strip()}%"
            clauses.append("(term LIKE ? OR translation LIKE ? OR notes LIKE ?)")
            params.extend([like, like, like])
        if language and language in ("en", "te", "te-en", "te-roman"):
            clauses.append("(source_lang = ? OR target_lang = ?)")
            params.extend([language, language])
        sql = "SELECT * FROM language_terms"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY created_at DESC"
        conn = self._connect()
        try:
            rows = conn.execute(sql, params).fetchall()
        finally:
            conn.close()
        return [dict(r) for r in rows]

    def lookup_in_text(self, text: str) -> list[dict[str, Any]]:
        lower = text.lower()
        terms = self.list_terms()
        return [t for t in terms if t["term"].lower() in lower or t["translation"].lower() in lower][:10]

    def add_correction(
        self,
        *,
        language: LanguageCode,
        original_text: str,
        corrected_text: str,
        reason: str = "",
        approved: bool = True,
    ) -> dict[str, Any]:
        if not approved:
            raise PermissionError("Language corrections require explicit user approval.")
        if not original_text.strip() or not corrected_text.strip():
            raise ValueError("original_text and corrected_text are required.")
        corr_id = uuid.uuid4().hex[:16]
        now = datetime.now(timezone.utc).isoformat()
        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT INTO language_corrections (id, language, original_text, corrected_text, reason, approved, created_at)
                VALUES (?, ?, ?, ?, ?, 1, ?)
                """,
                (corr_id, language, original_text.strip(), corrected_text.strip(), reason.strip(), now),
            )
            conn.commit()
        finally:
            conn.close()
        return {
            "id": corr_id,
            "language": language,
            "original_text": original_text.strip(),
            "corrected_text": corrected_text.strip(),
            "reason": reason.strip(),
            "approved": True,
            "created_at": now,
        }

    def list_corrections(self, *, language: str | None = None, limit: int = 30) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            if language and language in ("en", "te", "te-en", "te-roman"):
                rows = conn.execute(
                    "SELECT * FROM language_corrections WHERE language = ? ORDER BY created_at DESC LIMIT ?",
                    (language, max(1, min(limit, 100))),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM language_corrections ORDER BY created_at DESC LIMIT ?",
                    (max(1, min(limit, 100)),),
                ).fetchall()
        finally:
            conn.close()
        return [dict(r) for r in rows]

    def delete_correction(self, correction_id: str) -> bool:
        conn = self._connect()
        try:
            cur = conn.execute("DELETE FROM language_corrections WHERE id = ?", (correction_id,))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


language_store = LanguageStore()
