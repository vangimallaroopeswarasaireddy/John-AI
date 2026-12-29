"""Versioned SQLite database migrations for JOHN AI Brain 2.0.

Applies idempotent schema upgrades while preserving all 17 v1 core tables and user data.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

V2_TABLES: tuple[str, ...] = (
    "schema_migrations",
    "agent_runs",
    "knowledge_updates",
    "knowledge_gaps",
    "language_terms",
    "language_corrections",
    "training_datasets",
    "training_samples",
    "model_versions",
    "external_agents",
)


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    cols = {str(r["name"]) for r in conn.execute(f"PRAGMA table_info({table});").fetchall()}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition};")


def apply_v2_migrations(conn: sqlite3.Connection) -> int:
    """Apply idempotent Brain 2.0 migrations and return current schema version."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            applied_at TEXT NOT NULL
        );
        """
    )

    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS agent_runs (
            id TEXT PRIMARY KEY,
            agent_name TEXT NOT NULL,
            task_summary TEXT NOT NULL,
            status TEXT NOT NULL,
            latency_ms INTEGER NOT NULL DEFAULT 0,
            result_summary TEXT NOT NULL,
            error TEXT,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_agent_runs_name ON agent_runs(agent_name);
        CREATE INDEX IF NOT EXISTS idx_agent_runs_created_at ON agent_runs(created_at);

        CREATE TABLE IF NOT EXISTS knowledge_updates (
            id TEXT PRIMARY KEY,
            url TEXT NOT NULL,
            domain TEXT NOT NULL,
            document_id TEXT,
            content_hash TEXT,
            status TEXT NOT NULL,
            chunk_count INTEGER NOT NULL DEFAULT 0,
            summary TEXT NOT NULL,
            error TEXT,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_knowledge_updates_created_at ON knowledge_updates(created_at);

        CREATE TABLE IF NOT EXISTS knowledge_gaps (
            id TEXT PRIMARY KEY,
            query_or_topic TEXT NOT NULL,
            source TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'open',
            details TEXT NOT NULL,
            created_at TEXT NOT NULL,
            resolved_at TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_knowledge_gaps_status ON knowledge_gaps(status);

        CREATE TABLE IF NOT EXISTS language_terms (
            id TEXT PRIMARY KEY,
            source_lang TEXT NOT NULL,
            target_lang TEXT NOT NULL,
            term TEXT NOT NULL,
            translation TEXT NOT NULL,
            notes TEXT,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS language_corrections (
            id TEXT PRIMARY KEY,
            language TEXT NOT NULL,
            original_text TEXT NOT NULL,
            corrected_text TEXT NOT NULL,
            reason TEXT,
            approved INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_lang_corr_language ON language_corrections(language);

        CREATE TABLE IF NOT EXISTS training_datasets (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            languages TEXT NOT NULL,
            description TEXT NOT NULL,
            consented INTEGER NOT NULL DEFAULT 1,
            status TEXT NOT NULL DEFAULT 'draft',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS training_samples (
            id TEXT PRIMARY KEY,
            dataset_id TEXT NOT NULL,
            language TEXT NOT NULL,
            prompt TEXT NOT NULL,
            completion TEXT NOT NULL,
            content_hash TEXT NOT NULL,
            approved INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            UNIQUE(dataset_id, content_hash),
            FOREIGN KEY (dataset_id) REFERENCES training_datasets(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_training_samples_dataset ON training_samples(dataset_id);

        CREATE TABLE IF NOT EXISTS model_versions (
            id TEXT PRIMARY KEY,
            version_tag TEXT NOT NULL UNIQUE,
            base_model TEXT NOT NULL,
            dataset_id TEXT,
            adapter_path TEXT,
            eval_score REAL,
            notes TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'candidate',
            approved_at TEXT,
            deployed_at TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY (dataset_id) REFERENCES training_datasets(id) ON DELETE SET NULL
        );
        CREATE INDEX IF NOT EXISTS idx_model_versions_status ON model_versions(status);

        CREATE TABLE IF NOT EXISTS external_agents (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            endpoint_url TEXT NOT NULL,
            capabilities TEXT NOT NULL,
            enabled INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );
        """
    )

    # Extend v1 documents table with freshness & citation verification columns
    _ensure_column(conn, "documents", "content_hash", "TEXT")
    _ensure_column(conn, "documents", "source_url", "TEXT")
    _ensure_column(conn, "documents", "verified_source", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(conn, "documents", "published_at", "TEXT")
    _ensure_column(conn, "documents", "fetched_at", "TEXT")
    _ensure_column(conn, "documents", "stale_after_days", "INTEGER NOT NULL DEFAULT 14")

    applied = {
        int(r["version"])
        for r in conn.execute("SELECT version FROM schema_migrations;").fetchall()
    }
    now = _utcnow()
    if 1 not in applied:
        conn.execute(
            "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
            (1, "core_v1_schema", now),
        )
    if 2 not in applied:
        conn.execute(
            "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
            (2, "brain_v2_autonomous_upgrade", now),
        )
    conn.commit()
    return get_schema_version(conn)


def get_schema_version(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT MAX(version) AS v FROM schema_migrations;").fetchone()
    return int(row["v"]) if row and row["v"] is not None else 0
