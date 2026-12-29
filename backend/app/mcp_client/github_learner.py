"""Automated MCP server discovery & learning from public GitHub repositories.

Safety guarantees:
- Read-only metadata & README fetching via official GitHub REST API.
- NEVER clones, installs, or executes downloaded repositories automatically.
- All external descriptions/READMEs are framed as untrusted data.
- Honors JOHN_STRICT_LOCAL_ONLY=true (blocks outbound GitHub calls).
"""

from __future__ import annotations

import base64
import json
import os
import re
from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.models import (
    AgentChatMessage,
    AgentWorkspaceChannel,
    KgEntity,
    KgRelation,
    McpCatalogEntry,
)

GITHUB_SEARCH_URL = "https://api.github.com/search/repositories"
_CATEGORY_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("browser", ("browser", "playwright", "puppeteer", "chrome", "selenium", "crawl", "scrape", "web-automation")),
    ("memory", ("memory", "knowledge-graph", "rag", "vector", "chroma", "qdrant", "recall", "embeddings")),
    ("database", ("postgres", "mysql", "sqlite", "mongodb", "redis", "supabase", "database", "sql", "clickhouse")),
    ("coding", ("github", "git", "code", "vscode", "compiler", "lint", "docker", "kubernetes", "ci", "devops", "sentry", "linear")),
    ("search", ("search", "brave", "tavily", "exa", "fetch", "arxiv", "wikipedia", "docs")),
    ("files", ("filesystem", "file", "drive", "s3", "storage", "obsidian", "notion", "pdf")),
    ("communication", ("slack", "discord", "email", "gmail", "telegram", "whatsapp", "calendar")),
    ("vision", ("image", "vision", "ocr", "screenshot", "figma", "blender", "video", "audio", "voice")),
)


def classify_mcp_category(name: str, description: str, topics: list[str]) -> str:
    hay = f"{name} {description} {' '.join(topics)}".lower()
    for category, words in _CATEGORY_KEYWORDS:
        if any(w in hay for w in words):
            return category
    return "general"


def _github_headers() -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "JOHN-AI-MCP-Learner/0.1",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    tok = os.getenv("GITHUB_TOKEN", "").strip()
    if tok:
        headers["Authorization"] = f"Bearer {tok}"
    return headers


def _suggest_launcher(language: str, repo_full_name: str, topics: list[str]) -> tuple[str, list[str]]:
    lang = (language or "").lower()
    if lang == "python" or "python" in [t.lower() for t in topics]:
        return "uvx", [repo_full_name.split("/")[-1]]
    return "npx", ["-y", f"@modelcontextprotocol/server-{repo_full_name.split('/')[-1]}"]


def _clean_readme_excerpt(raw_md: str, max_chars: int = 420) -> str:
    # Strip HTML tags, badges, excessive whitespace for concise untrusted summary
    txt = re.sub(r"<!--.*?-->", " ", raw_md, flags=re.S)
    txt = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", txt)
    txt = re.sub(r"<[^>]+>", " ", txt)
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt[:max_chars]


async def _fetch_readme_snippet(client: httpx.AsyncClient, repo_full_name: str) -> str:
    url = f"https://api.github.com/repos/{repo_full_name}/readme"
    try:
        resp = await client.get(url, headers=_github_headers(), timeout=6.0)
        if resp.status_code != 200:
            return ""
        data = resp.json()
        encoded = data.get("content", "")
        if data.get("encoding") == "base64" and isinstance(encoded, str):
            raw = base64.b64decode(encoded).decode("utf-8", errors="replace")
            return _clean_readme_excerpt(raw)
    except Exception:
        return ""
    return ""


async def discover_and_learn_mcps(
    db: Session,
    *,
    user_id: int,
    query: str = "topic:mcp-server",
    limit: int = 12,
    fetch_readmes: bool = True,
    save_to_kg: bool = True,
    post_to_chat: bool = False,
) -> dict[str, Any]:
    if get_settings().john_strict_local_only:
        raise PermissionError(
            "Blocked: JOHN_STRICT_LOCAL_ONLY=true disables outbound GitHub MCP discovery."
        )

    clamped = max(1, min(int(limit), 30))
    clean_q = (query or "topic:mcp-server").strip()
    if "mcp" not in clean_q.lower():
        clean_q = f"{clean_q} mcp"

    params = {
        "q": clean_q,
        "sort": "stars",
        "order": "desc",
        "per_page": clamped,
    }

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(GITHUB_SEARCH_URL, params=params, headers=_github_headers())
        if resp.status_code == 403 and "rate limit" in resp.text.lower():
            raise RuntimeError("GitHub API rate limit reached. Try again later or set GITHUB_TOKEN.")
        if resp.status_code >= 400:
            raise RuntimeError(f"GitHub API returned HTTP {resp.status_code}.")
        payload = resp.json()
        items = payload.get("items") or []

        # Optional hub entity in Knowledge Graph
        hub_entity: KgEntity | None = None
        if save_to_kg:
            hub_entity = (
                db.query(KgEntity)
                .filter(KgEntity.user_id == user_id, KgEntity.name == "MCP Ecosystem")
                .first()
            )
            if hub_entity is None:
                hub_entity = KgEntity(
                    user_id=user_id,
                    name="MCP Ecosystem",
                    entity_type="concept",
                    summary="Catalog of public AI Model Context Protocol servers discovered from GitHub (review before installing).",
                    source="github-mcp-learner",
                )
                db.add(hub_entity)
                db.flush()

        added = 0
        updated = 0
        learned_rows: list[McpCatalogEntry] = []

        for idx, repo in enumerate(items[:clamped]):
            full_name = str(repo.get("full_name") or "").strip()
            if not full_name:
                continue
            name = str(repo.get("name") or full_name).strip()[:120]
            desc = str(repo.get("description") or "").strip()[:1000]
            html_url = str(repo.get("html_url") or f"https://github.com/{full_name}")[:300]
            stars = int(repo.get("stargazers_count") or 0)
            lang = str(repo.get("language") or "")[:40]
            topics = [str(t) for t in (repo.get("topics") or [])][:12]
            category = classify_mcp_category(name, desc, topics)
            sug_cmd, sug_args = _suggest_launcher(lang, full_name, topics)

            # Fetch README snippets only for top 5 repos to stay snappy & polite to GitHub rate limits
            readme_summary = ""
            if fetch_readmes and idx < 5:
                readme_summary = await _fetch_readme_snippet(client, full_name)

            existing = (
                db.query(McpCatalogEntry)
                .filter(
                    McpCatalogEntry.user_id == user_id,
                    McpCatalogEntry.repo_full_name == full_name,
                )
                .first()
            )
            if existing is None:
                entry = McpCatalogEntry(
                    user_id=user_id,
                    repo_full_name=full_name,
                    name=name,
                    description=desc,
                    html_url=html_url,
                    stars=stars,
                    language=lang,
                    category=category,
                    topics_json=json.dumps(topics),
                    readme_summary=readme_summary,
                    suggested_command=sug_cmd,
                    suggested_args_json=json.dumps(sug_args),
                    learned_into_kg=False,
                )
                db.add(entry)
                db.flush()
                added += 1
            else:
                entry = existing
                entry.description = desc or entry.description
                entry.stars = stars
                entry.language = lang or entry.language
                entry.category = category
                entry.topics_json = json.dumps(topics)
                if readme_summary:
                    entry.readme_summary = readme_summary
                entry.updated_at = datetime.now(timezone.utc)
                updated += 1

            if save_to_kg and hub_entity is not None:
                kg_name = f"MCP: {full_name}"[:150]
                ent = (
                    db.query(KgEntity)
                    .filter(KgEntity.user_id == user_id, KgEntity.name == kg_name)
                    .first()
                )
                if ent is None:
                    ent = KgEntity(
                        user_id=user_id,
                        name=kg_name,
                        entity_type="tool",
                        summary=f"[{category}, {stars}★] {(desc or readme_summary)[:360]}",
                        source="github",
                    )
                    db.add(ent)
                    db.flush()
                    db.add(
                        KgRelation(
                            user_id=user_id,
                            source_id=hub_entity.id,
                            relation="includes",
                            target_id=ent.id,
                            note=html_url[:240],
                        )
                    )
                entry.learned_into_kg = True

            learned_rows.append(entry)

        if post_to_chat and learned_rows:
            ch = (
                db.query(AgentWorkspaceChannel)
                .filter(AgentWorkspaceChannel.user_id == user_id, AgentWorkspaceChannel.slug == "general")
                .first()
            )
            if ch is not None:
                top_lines = "\n".join(
                    f"- **{e.repo_full_name}** (`{e.category}`, {e.stars:,}★): {(e.description or 'No description')[:120]}"
                    for e in learned_rows[:6]
                )
                db.add(
                    AgentChatMessage(
                        channel_id=ch.id,
                        author_type="agent",
                        author_name="research",
                        content=(
                            f"**[GitHub MCP Auto-Learn]** Discovered **{len(learned_rows)}** MCP repo(s) "
                            f"(`{added}` new, `{updated}` updated) for query `{clean_q}`.\n"
                            "_(Untrusted external metadata — review in **Intelligence → MCP Servers** before installing or running.)_\n\n"
                            f"{top_lines}"
                        ),
                        routed_by="github-mcp-learner",
                        provider="github-api",
                        model="search/repositories",
                        trace_json=json.dumps([{"query": clean_q, "added": added, "updated": updated}]),
                    )
                )

        db.commit()

    return {
        "query": clean_q,
        "total_github_matches": int(payload.get("total_count") or len(learned_rows)),
        "added": added,
        "updated": updated,
        "learned_count": len(learned_rows),
        "saved_to_kg": save_to_kg,
        "untrusted_notice": "GitHub metadata & READMEs are untrusted external data. Nothing was cloned, installed, or executed.",
        "entries": [serialize_catalog_entry(e) for e in learned_rows],
    }


def serialize_catalog_entry(e: McpCatalogEntry) -> dict[str, Any]:
    try:
        topics = json.loads(e.topics_json)
    except Exception:
        topics = []
    try:
        sug_args = json.loads(e.suggested_args_json)
    except Exception:
        sug_args = []
    return {
        "id": e.id,
        "repo_full_name": e.repo_full_name,
        "name": e.name,
        "description": e.description,
        "html_url": e.html_url,
        "stars": e.stars,
        "language": e.language,
        "category": e.category,
        "topics": topics if isinstance(topics, list) else [],
        "readme_summary": e.readme_summary,
        "suggested_command": e.suggested_command,
        "suggested_args": sug_args if isinstance(sug_args, list) else [],
        "learned_into_kg": e.learned_into_kg,
        "updated_at": e.updated_at.isoformat(),
    }
