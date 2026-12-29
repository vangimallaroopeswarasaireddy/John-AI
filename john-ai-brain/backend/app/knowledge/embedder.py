"""Optional Ollama embedding helper (nomic-embed-text) with clean offline fallback."""

from __future__ import annotations

import httpx

from app.config import get_settings
from app.knowledge.engine import knowledge_engine


async def generate_ollama_embedding(text: str, *, model: str | None = None) -> list[float] | None:
    """Return a real embedding vector from local Ollama, or None if unreachable."""
    settings = get_settings()
    target_model = model or settings.embed_model
    url = f"{settings.ollama_url.rstrip('/')}/api/embeddings"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            res = await client.post(url, json={"model": target_model, "prompt": text})
        if res.status_code != 200:
            return None
        emb = res.json().get("embedding")
        return emb if isinstance(emb, list) and emb else None
    except httpx.RequestError:
        return None


async def auto_embed_chunk(chunk_id: str, content: str) -> bool:
    """Compute and persist an embedding vector when local Ollama is reachable."""
    vec = await generate_ollama_embedding(content)
    if vec is None:
        return False
    knowledge_engine.store_embedding(
        chunk_id=chunk_id,
        model=get_settings().embed_model,
        vector=vec,
    )
    return True
