"""Controlled dataset management, deduplication, LoRA/QLoRA recipe generation, versioning, approval, and rollback.

IMPORTANT: Never simulates fake training progress or loss curves. Actual weight fine-tuning
must be executed offline/externally using approved datasets and deployed ONLY after human approval.
"""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any

from app.config import get_settings
from app.database.migrations import apply_v2_migrations
from app.database.sqlite import connect_db, init_schema

_SECRET_RE = re.compile(
    r"(\bsk-[A-Za-z0-9_\-]{12,}\b|\bAIza[0-9A-Za-z_\-]{20,}\b|\b(?:password|api[_\s-]?key|access[_\s-]?token|secret)\s*[:=]\s*\S+)",
    re.I,
)


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sample_hash(prompt: str, completion: str) -> str:
    payload = f"{prompt.strip()}\n---\n{completion.strip()}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


class TrainingManager:
    def _connect(self):
        conn = connect_db(get_settings().sqlite_path)
        init_schema(conn)
        apply_v2_migrations(conn)
        return conn

    def create_dataset(
        self,
        *,
        name: str,
        languages: str = "en,te",
        description: str = "",
        consented: bool = True,
    ) -> dict[str, Any]:
        if not consented:
            raise PermissionError("Training datasets require explicit user consent (consented=true).")
        ds_id = uuid.uuid4().hex[:16]
        now = _utcnow()
        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT INTO training_datasets (id, name, languages, description, consented, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, 1, 'approved', ?, ?)
                """,
                (ds_id, name.strip()[:120], languages.strip()[:60], description.strip()[:400], now, now),
            )
            conn.commit()
        finally:
            conn.close()
        return {
            "id": ds_id,
            "name": name.strip(),
            "languages": languages.strip(),
            "description": description.strip(),
            "consented": True,
            "status": "approved",
            "sample_count": 0,
            "created_at": now,
        }

    def list_datasets(self) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            rows = conn.execute(
                """
                SELECT d.*, COUNT(s.id) AS sample_count
                FROM training_datasets d
                LEFT JOIN training_samples s ON s.dataset_id = d.id
                GROUP BY d.id
                ORDER BY d.created_at DESC
                """
            ).fetchall()
        finally:
            conn.close()
        return [{**dict(r), "consented": bool(r["consented"])} for r in rows]

    def delete_dataset(self, dataset_id: str) -> bool:
        conn = self._connect()
        try:
            cur = conn.execute("DELETE FROM training_datasets WHERE id = ?", (dataset_id,))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()

    def add_sample(
        self,
        dataset_id: str,
        *,
        language: str,
        prompt: str,
        completion: str,
        approved: bool = True,
    ) -> dict[str, Any]:
        if not approved:
            raise PermissionError("Training samples require explicit approval.")
        p, c = prompt.strip(), completion.strip()
        if not p or not c:
            raise ValueError("Both prompt and completion are required.")
        if _SECRET_RE.search(p) or _SECRET_RE.search(c):
            raise ValueError("Training sample rejected: detected possible credential or API key.")

        h = _sample_hash(p, c)
        now = _utcnow()
        sid = uuid.uuid4().hex[:16]
        conn = self._connect()
        try:
            ds = conn.execute("SELECT id FROM training_datasets WHERE id = ?", (dataset_id,)).fetchone()
            if ds is None:
                raise KeyError("Dataset not found.")
            existing = conn.execute(
                "SELECT id FROM training_samples WHERE dataset_id = ? AND content_hash = ?",
                (dataset_id, h),
            ).fetchone()
            if existing is not None:
                return {"duplicate": True, "existing_id": existing["id"], "content_hash": h}
            conn.execute(
                """
                INSERT INTO training_samples (id, dataset_id, language, prompt, completion, content_hash, approved, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (sid, dataset_id, language[:16], p, c, h, now),
            )
            conn.execute("UPDATE training_datasets SET updated_at = ? WHERE id = ?", (now, dataset_id))
            conn.commit()
        finally:
            conn.close()
        return {
            "duplicate": False,
            "id": sid,
            "dataset_id": dataset_id,
            "language": language,
            "content_hash": h,
            "created_at": now,
        }

    def export_dataset_jsonl(self, dataset_id: str) -> dict[str, Any]:
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT language, prompt, completion FROM training_samples WHERE dataset_id = ? AND approved = 1 ORDER BY created_at ASC",
                (dataset_id,),
            ).fetchall()
        finally:
            conn.close()
        lines = [
            json.dumps(
                {
                    "language": r["language"],
                    "messages": [
                        {"role": "user", "content": r["prompt"]},
                        {"role": "assistant", "content": r["completion"]},
                    ],
                },
                ensure_ascii=False,
            )
            for r in rows
        ]
        return {"dataset_id": dataset_id, "sample_count": len(lines), "format": "jsonl", "jsonl": "\n".join(lines)}

    def register_model_version(
        self,
        *,
        version_tag: str,
        base_model: str,
        dataset_id: str | None = None,
        adapter_path: str | None = None,
        eval_score: float | None = None,
        notes: str = "",
    ) -> dict[str, Any]:
        mid = uuid.uuid4().hex[:16]
        now = _utcnow()
        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT INTO model_versions (id, version_tag, base_model, dataset_id, adapter_path, eval_score, notes, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'candidate', ?)
                """,
                (mid, version_tag.strip()[:60], base_model.strip()[:120], dataset_id, adapter_path, eval_score, notes.strip()[:400], now),
            )
            conn.commit()
        finally:
            conn.close()
        return {
            "id": mid,
            "version_tag": version_tag.strip(),
            "base_model": base_model.strip(),
            "dataset_id": dataset_id,
            "adapter_path": adapter_path,
            "eval_score": eval_score,
            "status": "candidate",
            "created_at": now,
        }

    def list_model_versions(self) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            rows = conn.execute("SELECT * FROM model_versions ORDER BY created_at DESC").fetchall()
        finally:
            conn.close()
        return [dict(r) for r in rows]

    def approve_model_version(self, model_id: str) -> dict[str, Any]:
        now = _utcnow()
        conn = self._connect()
        try:
            row = conn.execute("SELECT * FROM model_versions WHERE id = ?", (model_id,)).fetchone()
            if row is None:
                raise KeyError("Model version not found.")
            conn.execute(
                "UPDATE model_versions SET status = 'approved', approved_at = ? WHERE id = ?",
                (now, model_id),
            )
            conn.commit()
            updated = conn.execute("SELECT * FROM model_versions WHERE id = ?", (model_id,)).fetchone()
        finally:
            conn.close()
        return dict(updated)

    def deploy_model_version(self, model_id: str) -> dict[str, Any]:
        now = _utcnow()
        conn = self._connect()
        try:
            row = conn.execute("SELECT * FROM model_versions WHERE id = ?", (model_id,)).fetchone()
            if row is None:
                raise KeyError("Model version not found.")
            if row["status"] != "approved":
                raise PermissionError(
                    f"Model deployment requires explicit human approval first (current status='{row['status']}')."
                )
            conn.execute("UPDATE model_versions SET status = 'rolled_back' WHERE status = 'deployed'")
            conn.execute(
                "UPDATE model_versions SET status = 'deployed', deployed_at = ? WHERE id = ?",
                (now, model_id),
            )
            conn.commit()
            updated = conn.execute("SELECT * FROM model_versions WHERE id = ?", (model_id,)).fetchone()
        finally:
            conn.close()
        return dict(updated)

    def rollback_to_version(self, target_model_id: str) -> dict[str, Any]:
        now = _utcnow()
        conn = self._connect()
        try:
            row = conn.execute("SELECT * FROM model_versions WHERE id = ?", (target_model_id,)).fetchone()
            if row is None:
                raise KeyError("Target rollback model version not found.")
            if row["status"] not in ("rolled_back", "approved"):
                raise PermissionError(
                    f"Can only roll back to a previously approved/deployed version (status='{row['status']}')."
                )
            conn.execute("UPDATE model_versions SET status = 'rolled_back' WHERE status = 'deployed'")
            conn.execute(
                "UPDATE model_versions SET status = 'deployed', deployed_at = ? WHERE id = ?",
                (now, target_model_id),
            )
            conn.commit()
            updated = conn.execute("SELECT * FROM model_versions WHERE id = ?", (target_model_id,)).fetchone()
        finally:
            conn.close()
        return dict(updated)

    @staticmethod
    def generate_qlora_config(base_model: str = "Qwen/Qwen3-4B", dataset_path: str = "./data/te_en_dataset.jsonl") -> dict[str, Any]:
        """Return a real QLoRA (4-bit NF4) config tailored for 6 GB VRAM offline training."""
        return {
            "mode": "offline_qlora_recipe",
            "simulated_training": False,
            "target_vram_gb": 6,
            "base_model": base_model,
            "dataset_path": dataset_path,
            "quantization": {"load_in_4bit": True, "bnb_4bit_quant_type": "nf4", "bnb_4bit_use_double_quant": True},
            "lora": {"r": 16, "lora_alpha": 32, "lora_dropout": 0.05, "target_modules": ["q_proj", "k_proj", "v_proj", "o_proj"]},
            "training_args": {
                "per_device_train_batch_size": 1,
                "gradient_accumulation_steps": 8,
                "learning_rate": 2e-4,
                "num_train_epochs": 2,
                "max_seq_length": 1024,
                "bf16": True,
                "output_dir": "./models/adapters/john-te-en-qlora",
            },
            "note": (
                "Export an approved JSONL dataset and run this recipe externally with peft/trl/bitsandbytes. "
                "Register the resulting adapter as a candidate version and approve before deploying."
            ),
        }


training_manager = TrainingManager()
