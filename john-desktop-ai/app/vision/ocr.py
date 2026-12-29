"""OCR interface backed by pytesseract when installed."""

from __future__ import annotations

import base64
import io
from dataclasses import dataclass


@dataclass(frozen=True)
class OCRResult:
    ok: bool
    engine: str
    text: str
    error: str | None = None


def extract_text_from_base64(image_base64: str) -> OCRResult:
    cleaned = image_base64.strip()
    if "," in cleaned and cleaned.startswith("data:"):
        cleaned = cleaned.split(",", 1)[1].strip()

    try:
        raw_bytes = base64.b64decode(cleaned)
    except Exception as exc:
        return OCRResult(ok=False, engine="none", text="", error=f"Invalid base64 image: {exc}")

    try:
        from PIL import Image  # type: ignore[import-not-found]
        import pytesseract  # type: ignore[import-not-found]
    except ImportError:
        return OCRResult(
            ok=False,
            engine="pytesseract",
            text="",
            error="pytesseract or Pillow is not installed. Install them plus Tesseract OCR for text extraction.",
        )

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            text = pytesseract.image_to_string(img).strip()
        return OCRResult(ok=True, engine="pytesseract", text=text)
    except Exception as exc:
        return OCRResult(ok=False, engine="pytesseract", text="", error=f"OCR failed: {exc}")
