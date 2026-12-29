"""On-demand desktop screenshot capture and image preprocessing (resizing/compression)."""

from __future__ import annotations

import base64
import io
from dataclasses import dataclass
from datetime import datetime, timezone


class CaptureError(RuntimeError):
    """Raised when screenshot capture or preprocessing fails."""


@dataclass(frozen=True)
class CaptureResult:
    monitor_index: int
    width: int
    height: int
    format: str
    size_bytes: int
    image_base64: str
    captured_at: str


def resize_and_compress_image(
    raw_bytes: bytes,
    *,
    max_width: int = 1280,
    quality: int = 80,
) -> tuple[bytes, int, int, str]:
    """Resize down to max_width preserving aspect ratio and encode as compact JPEG."""
    try:
        from PIL import Image  # type: ignore[import-not-found]
    except ImportError as exc:
        raise CaptureError("Pillow is not installed. Install with: pip install pillow") from exc

    with Image.open(io.BytesIO(raw_bytes)) as img:
        rgb = img.convert("RGB")
        width, height = rgb.size
        if width > max_width:
            ratio = max_width / float(width)
            new_size = (max_width, max(1, int(height * ratio)))
            rgb = rgb.resize(new_size)
            width, height = rgb.size
        buf = io.BytesIO()
        rgb.save(buf, format="JPEG", quality=max(30, min(quality, 95)), optimize=True)
        return buf.getvalue(), width, height, "jpeg"


def capture_screenshot(
    monitor_index: int = 1,
    *,
    max_width: int = 1280,
    quality: int = 80,
) -> CaptureResult:
    """Capture a single screenshot on demand (never streams continuously)."""
    try:
        import mss  # type: ignore[import-not-found]
        from PIL import Image  # type: ignore[import-not-found]
    except ImportError as exc:
        raise CaptureError(
            "Screenshot dependencies missing. Install with: pip install mss pillow"
        ) from exc

    try:
        with mss.mss() as sct:
            if monitor_index < 1 or monitor_index >= len(sct.monitors):
                raise CaptureError(
                    f"Invalid monitor_index={monitor_index}. Available: 1..{max(1, len(sct.monitors) - 1)}"
                )
            mon = sct.monitors[monitor_index]
            shot = sct.grab(mon)
            img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
            raw_buf = io.BytesIO()
            img.save(raw_buf, format="PNG")
    except CaptureError:
        raise
    except Exception as exc:
        raise CaptureError(f"Failed to capture desktop screenshot: {exc}") from exc

    compressed, width, height, fmt = resize_and_compress_image(
        raw_buf.getvalue(),
        max_width=max_width,
        quality=quality,
    )
    return CaptureResult(
        monitor_index=monitor_index,
        width=width,
        height=height,
        format=fmt,
        size_bytes=len(compressed),
        image_base64=base64.b64encode(compressed).decode("ascii"),
        captured_at=datetime.now(timezone.utc).isoformat(),
    )
