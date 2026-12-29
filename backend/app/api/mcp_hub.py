"""Official Python MCP SDK client hub with strict allowlists and explicit call confirmation."""

from __future__ import annotations

import json
import shutil
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.audit import record_audit_event
from app.auth.dependencies import get_current_user
from app.config import get_settings
from app.database.models import McpCatalogEntry, McpServerConfig, User
from app.database.session import get_db
from app.mcp_client.github_learner import discover_and_learn_mcps, serialize_catalog_entry
from app.research.web_reader import validate_public_url

router = APIRouter(prefix="/mcp", tags=["mcp"])

# Strict allowlist of safe stdio launchers (never raw shells like cmd/powershell/bash)
ALLOWED_STDIO_COMMANDS = {"npx", "npx.cmd", "uvx", "uv", "node", "python", "python.exe"}


class McpServerCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    transport: Literal["stdio", "streamable_http"] = "stdio"
    command_or_url: str = Field(min_length=2, max_length=300)
    args: list[str] = Field(default_factory=list, max_length=20)


class McpToolCallRequest(BaseModel):
    tool_name: str = Field(min_length=1, max_length=120)
    arguments: dict[str, Any] = Field(default_factory=dict)
    confirmed: bool = False


class GitHubDiscoverRequest(BaseModel):
    query: str = Field(default="topic:mcp-server", min_length=2, max_length=160)
    limit: int = Field(default=12, ge=1, le=30)
    fetch_readmes: bool = True
    save_to_kg: bool = True
    post_to_chat: bool = False


def _sdk_info() -> dict[str, Any]:
    try:
        import mcp  # type: ignore[import-not-found]

        return {"installed": True, "version": getattr(mcp, "__version__", "installed")}
    except Exception:
        return {"installed": False, "version": None}


def _serialize_server(s: McpServerConfig) -> dict[str, Any]:
    try:
        args = json.loads(s.args_json)
    except Exception:
        args = []
    return {
        "id": s.id,
        "name": s.name,
        "transport": s.transport,
        "command_or_url": s.command_or_url,
        "args": args if isinstance(args, list) else [],
        "enabled": s.enabled,
        "last_status": s.last_status,
        "last_tool_count": s.last_tool_count,
        "created_at": s.created_at.isoformat(),
    }


def _validate_server_config(transport: str, command_or_url: str) -> str:
    clean = command_or_url.strip()
    if transport == "stdio":
        base = clean.replace("\\", "/").split("/")[-1].lower()
        if base not in ALLOWED_STDIO_COMMANDS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Command '{clean}' is not in the allowed MCP launcher list: "
                    f"{sorted(ALLOWED_STDIO_COMMANDS)}"
                ),
            )
        return clean
    try:
        return validate_public_url(clean)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


async def _with_mcp_session(server: McpServerConfig, fn):
    try:
        from mcp import ClientSession, StdioServerParameters  # type: ignore[import-not-found]
        from mcp.client.stdio import stdio_client  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError("Python 'mcp' SDK is not installed.") from exc

    args = json.loads(server.args_json or "[]")
    if server.transport == "stdio":
        resolved = shutil.which(server.command_or_url) or server.command_or_url
        params = StdioServerParameters(command=resolved, args=args)
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                return await fn(session)

    if get_settings().john_strict_local_only:
        raise PermissionError("Blocked: JOHN_STRICT_LOCAL_ONLY=true prevents remote HTTP MCP connections.")

    validate_public_url(server.command_or_url)
    from mcp.client.streamable_http import streamablehttp_client  # type: ignore[import-not-found]

    async with streamablehttp_client(server.command_or_url) as (read, write, _get_sid):
        async with ClientSession(read, write) as session:
            await session.initialize()
            return await fn(session)


@router.get("/status")
def mcp_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    servers = (
        db.query(McpServerConfig)
        .filter(McpServerConfig.user_id == current_user.id)
        .order_by(McpServerConfig.id.asc())
        .all()
    )
    return {
        "sdk": _sdk_info(),
        "allowed_stdio_commands": sorted(ALLOWED_STDIO_COMMANDS),
        "servers": [_serialize_server(s) for s in servers],
    }


@router.post("/servers", status_code=status.HTTP_201_CREATED)
def add_server(
    payload: McpServerCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    safe_target = _validate_server_config(payload.transport, payload.command_or_url)
    srv = McpServerConfig(
        user_id=current_user.id,
        name=payload.name.strip(),
        transport=payload.transport,
        command_or_url=safe_target,
        args_json=json.dumps([str(a) for a in payload.args]),
        enabled=True,
    )
    db.add(srv)
    db.commit()
    db.refresh(srv)
    return _serialize_server(srv)


@router.delete("/servers/{server_id}")
def remove_server(
    server_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    srv = (
        db.query(McpServerConfig)
        .filter(McpServerConfig.id == server_id, McpServerConfig.user_id == current_user.id)
        .first()
    )
    if srv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="MCP server not found.")
    db.delete(srv)
    db.commit()
    return {"deleted": True, "id": server_id}


@router.post("/servers/{server_id}/discover")
async def discover_tools(
    server_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    srv = (
        db.query(McpServerConfig)
        .filter(McpServerConfig.id == server_id, McpServerConfig.user_id == current_user.id)
        .first()
    )
    if srv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="MCP server not found.")

    async def _list(session):
        resp = await session.list_tools()
        return [
            {
                "name": getattr(t, "name", ""),
                "description": getattr(t, "description", "") or "",
            }
            for t in getattr(resp, "tools", [])
        ]

    try:
        tools = await _with_mcp_session(srv, _list)
        srv.last_status = "connected"
        srv.last_tool_count = len(tools)
        db.commit()
        return {"server": _serialize_server(srv), "tools": tools}
    except PermissionError as exc:
        srv.last_status = "blocked"
        db.commit()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except Exception as exc:
        srv.last_status = "error"
        db.commit()
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)[:300]) from exc


@router.post("/servers/{server_id}/call")
async def call_mcp_tool(
    server_id: int,
    payload: McpToolCallRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if not payload.confirmed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Explicit user confirmation (confirmed=true) is required to call an MCP tool.",
        )

    srv = (
        db.query(McpServerConfig)
        .filter(McpServerConfig.id == server_id, McpServerConfig.user_id == current_user.id)
        .first()
    )
    if srv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="MCP server not found.")

    async def _call(session):
        resp = await session.call_tool(payload.tool_name, arguments=payload.arguments)
        content = getattr(resp, "content", [])
        return [
            {"type": getattr(item, "type", "text"), "text": str(getattr(item, "text", item))[:2000]}
            for item in content
        ]

    try:
        output = await _with_mcp_session(srv, _call)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)[:300]) from exc

    record_audit_event(
        db,
        user_id=current_user.id,
        event_type="mcp",
        resource=f"{srv.name}:{payload.tool_name}",
        action="call_tool",
        status="success",
        details="confirmed=True",
    )
    return {"server": srv.name, "tool": payload.tool_name, "content": output}


@router.get("/catalog")
def list_mcp_catalog(
    category: str | None = Query(default=None, max_length=40),
    q: str | None = Query(default=None, max_length=120),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    query = db.query(McpCatalogEntry).filter(McpCatalogEntry.user_id == current_user.id)
    if category and category.strip().lower() not in ("all", ""):
        query = query.filter(McpCatalogEntry.category == category.strip().lower())
    if q and q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(
                McpCatalogEntry.repo_full_name.ilike(like),
                McpCatalogEntry.description.ilike(like),
                McpCatalogEntry.readme_summary.ilike(like),
            )
        )
    rows = query.order_by(McpCatalogEntry.stars.desc(), McpCatalogEntry.id.desc()).limit(100).all()
    all_cats_rows = (
        db.query(McpCatalogEntry.category)
        .filter(McpCatalogEntry.user_id == current_user.id)
        .distinct()
        .all()
    )
    return {
        "count": len(rows),
        "categories": sorted({c[0] for c in all_cats_rows}),
        "entries": [serialize_catalog_entry(r) for r in rows],
    }


@router.post("/discover-github")
async def discover_github_mcps(
    payload: GitHubDiscoverRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    req = payload or GitHubDiscoverRequest()
    try:
        result = await discover_and_learn_mcps(
            db,
            user_id=current_user.id,
            query=req.query,
            limit=req.limit,
            fetch_readmes=req.fetch_readmes,
            save_to_kg=req.save_to_kg,
            post_to_chat=req.post_to_chat,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)[:300]) from exc

    record_audit_event(
        db,
        user_id=current_user.id,
        event_type="mcp_catalog",
        resource="github_search",
        action="discover",
        status="success",
        details=f"q={result['query']} added={result['added']} updated={result['updated']}",
    )
    return result


@router.post("/catalog/{catalog_id}/register", status_code=status.HTTP_201_CREATED)
def register_catalog_mcp(
    catalog_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    entry = (
        db.query(McpCatalogEntry)
        .filter(McpCatalogEntry.id == catalog_id, McpCatalogEntry.user_id == current_user.id)
        .first()
    )
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Catalog entry not found.")

    safe_cmd = _validate_server_config("stdio", entry.suggested_command)
    srv = McpServerConfig(
        user_id=current_user.id,
        name=entry.name[:80],
        transport="stdio",
        command_or_url=safe_cmd,
        args_json=entry.suggested_args_json,
        enabled=False,  # User reviews args & enables explicitly — never auto-runs!
        last_status="review_required",
    )
    db.add(srv)
    db.commit()
    db.refresh(srv)
    return _serialize_server(srv)


@router.delete("/catalog/{catalog_id}")
def delete_catalog_mcp(
    catalog_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    entry = (
        db.query(McpCatalogEntry)
        .filter(McpCatalogEntry.id == catalog_id, McpCatalogEntry.user_id == current_user.id)
        .first()
    )
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Catalog entry not found.")
    db.delete(entry)
    db.commit()
    return {"deleted": True, "id": catalog_id}
