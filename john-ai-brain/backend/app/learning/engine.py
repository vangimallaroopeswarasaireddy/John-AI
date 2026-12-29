"""Honest self-evaluation loop: feedback metrics, knowledge gaps, and JSONL export.

NOTE: Recording feedback and exporting JSONL datasets enables future LoRA/QLoRA fine-tuning;
it does NOT modify neural network weights automatically in-process.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from app.config import get_settings
from app.database.migrations import apply_v2_migrations
from app.database.sqlite import connect_db, init_schema


class LearningEngine:
    def _connect(self):
        conn = connect_db(get_settings().sqlite_path)
        init_schema(conn)
        apply_v2_migrations(conn)
        return conn

    def record_feedback(
        self,
        *,
        target_type: str,
        target_id: str,
        rating: int,
        comment: str = "",
    ) -> dict[str, Any]:
        if rating < 1 or rating > 5:
            raise ValueError("rating must be between 1 and 5.")
        fb_id = uuid.uuid4().hex[:16]
        now = datetime.now(timezone.utc).isoformat()
        conn = self._connect()
        try:
            conn.execute(
                "INSERT INTO feedback (id, target_type, target_id, rating, comment, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (fb_id, target_type[:40], target_id[:120], rating, comment.strip()[:1000], now),
            )
            conn.commit()
        finally:
            conn.close()

        # Automatically log low-rated responses as knowledge gaps for review
        if rating <= 2:
            self.record_knowledge_gap(
                query_or_topic=f"{target_type}:{target_id}",
                source="low_rating_feedback",
                details=comment.strip() or f"Low user rating ({rating}/5).",
            )

        return {
            "id": fb_id,
            "target_type": target_type,
            "target_id": target_id,
            "rating": rating,
            "comment": comment.strip(),
            "created_at": now,
        }

    def record_knowledge_gap(self, *, query_or_topic: str, source: str, details: str = "") -> dict[str, Any]:
        gap_id = uuid.uuid4().hex[:16]
        now = datetime.now(timezone.utc).isoformat()
        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT INTO knowledge_gaps (id, query_or_topic, source, status, details, created_at)
                VALUES (?, ?, ?, 'open', ?, ?)
                """,
                (gap_id, query_or_topic.strip()[:240], source[:60], details.strip()[:400], now),
            )
            conn.commit()
        finally:
            conn.close()
        return {
            "id": gap_id,
            "query_or_topic": query_or_topic.strip(),
            "source": source,
            "status": "open",
            "details": details.strip(),
            "created_at": now,
        }

    def list_knowledge_gaps(self, *, status: str | None = None, limit: int = 30) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            if status:
                rows = conn.execute(
                    "SELECT * FROM knowledge_gaps WHERE status = ? ORDER BY created_at DESC LIMIT ?",
                    (status, max(1, min(limit, 100))),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM knowledge_gaps ORDER BY created_at DESC LIMIT ?",
                    (max(1, min(limit, 100))),
                ).fetchall()
        finally:
            conn.close()
        return [dict(r) for r in rows]

    def resolve_gap(self, gap_id: str) -> bool:
        now = datetime.now(timezone.utc).isoformat()
        conn = self._connect()
        try:
            cur = conn.execute(
                "UPDATE knowledge_gaps SET status = 'resolved', resolved_at = ? WHERE id = ?",
                (now, gap_id),
            )
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()

    def feedback_history(self, limit: int = 40) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT * FROM feedback ORDER BY created_at DESC LIMIT ?",
                (max(1, min(limit, 200)),),
            ).fetchall()
        finally:
            conn.close()
        return [dict(r) for r in rows]

    def metrics(self) -> dict[str, Any]:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT COUNT(*) AS total, AVG(rating) AS avg_rating, SUM(CASE WHEN rating >= 4 THEN 1 ELSE 0 END) AS positive FROM feedback"
            ).fetchone()
            open_gaps = int(conn.execute("SELECT COUNT(*) FROM knowledge_gaps WHERE status = 'open'").fetchone()[0])
        finally:
            conn.close()
        total = int(row["total"] or 0)
        avg = round(float(row["avg_rating"]), 2) if row["avg_rating"] is not None else None
        positive = int(row["positive"] or 0)
        return {
            "total_feedback": total,
            "average_rating": avg,
            "positive_rate": round(positive / total, 4) if total else None,
            "open_knowledge_gaps": open_gaps,
            "weight_training_active": False,
            "note": (
                "Metrics drive prompt/routing evaluation, gap review, and consented JSONL export. "
                "Automatic live model-weight fine-tuning is intentionally not performed in-process."
            ),
        }

    def export_training_jsonl(self) -> str:
        """Export persisted conversation pairs as JSONL ready for external LoRA/QLoRA fine-tuning."""
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT conversation_id, role, content, model FROM messages ORDER BY conversation_id, created_at ASC"
            ).fetchall()
        finally:
            conn.close()

        lines: list[str] = []
        pending_user: str | None = None
        for r in rows:
            if r["role"] == "user":
                pending_user = r["content"]
            elif r["role"] == "assistant" and pending_user is not None:
                lines.append(
                    json.dumps(
                        {
                            "messages": [
                                {"role": "user", "content": pending_user},
                                {"role": "assistant", "content": r["content"]},
                            ],
                            "model": r["model"],
                        },
                        ensure_ascii=False,
                    )
                )
                pending_user = None
        return "\n".join(lines)


learning_engine = LearningEngine()
