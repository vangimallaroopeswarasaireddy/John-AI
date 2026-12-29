"""Vision analysis (Gemma 3 4B via Ollama) and OCR adapter with honest capability checks."""

from __future__ import annotations

import base64
import io
from typing import Any

from app.models.manager import ModelManager, model_manager
from app.models.router import ModelRouter, model_router


def vision_capabilities() -> dict[str, bool]:
    caps: dict[str, bool] = {}
    for mod in ("PIL", "mss", "pytesseract"):
        try:
            __import__(mod)
            caps[mod] = True
        except ImportError:
            caps[mod] = False
    return {
        "pillow_installed": caps["PIL"],
        "mss_installed": caps["mss"],
        "pytesseract_installed": caps["pytesseract"],
    }


def _strip_data_url(image_base64: str) -> str:
    cleaned = image_base64.strip()
    if "," in cleaned and cleaned.startswith("data:"):
        cleaned = cleaned.split(",", 1)[1].strip()
    return cleaned


async def analyze_screenshot(
    image_base64: str,
    prompt: str = "Describe open windows and key UI elements on this screen.",
    *,
    manager: ModelManager | None = None,
    router: ModelRouter | None = None,
) -> dict[str, Any]:
    cleaned = _strip_data_url(image_base64)
    if not cleaned:
        raise ValueError("image_base64 cannot be empty.")

    active_router = router or model_router
    active_manager = manager or model_manager
    decision = active_router.route(task_type="vision", privacy_level="local_only")
    res = await active_manager.chat(
        decision.model,
        [{"role": "user", "content": prompt.strip(), "images": [cleaned]}],
    )
    return {
        "provider": res.provider,
        "model": res.model,
        "latency_ms": res.latency_ms,
        "description": res.content,
    }


def run_ocr(image_base64: str) -> dict[str, Any]:
    cleaned = _strip_data_url(image_base64)
    try:
        raw_bytes = base64.b64decode(cleaned)
    except Exception as exc:
        return {"ok": False, "text": "", "error": f"Invalid base64 image: {exc}"}

    try:
        from PIL import Image  # type: ignore[import-not-found]
        import pytesseract  # type: ignore[import-not-found]
    except ImportError:
        return {
            "ok": False,
            "text": "",
            "error": "pytesseract or Pillow not installed.",
        }

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            text = pytesseract.image_to_string(img).strip()
        return {"ok": True, "text": text, "error": None}
    except Exception as exc:
        return {"ok": False, "text": "", "error": f"OCR failed: {exc}"}
