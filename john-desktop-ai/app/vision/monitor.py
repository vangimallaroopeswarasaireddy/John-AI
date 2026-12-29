"""Monitor enumeration and screen boundary validation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class MonitorInfo:
    index: int
    left: int
    top: int
    width: int
    height: int
    is_primary: bool


def list_monitors() -> tuple[list[MonitorInfo], str | None]:
    """Return connected monitors using mss, or an honest error note if unavailable."""
    try:
        import mss  # type: ignore[import-not-found]
    except ImportError:
        return [], "mss is not installed. Install with: pip install mss pillow"

    try:
        with mss.mss() as sct:
            monitors: list[MonitorInfo] = []
            # index 0 is the combined virtual screen; individual monitors start at 1
            for idx, mon in enumerate(sct.monitors[1:], start=1):
                monitors.append(
                    MonitorInfo(
                        index=idx,
                        left=int(mon["left"]),
                        top=int(mon["top"]),
                        width=int(mon["width"]),
                        height=int(mon["height"]),
                        is_primary=(idx == 1),
                    )
                )
            return monitors, None
    except Exception as exc:
        return [], f"Unable to enumerate monitors: {exc}"


def vision_backend_capabilities() -> dict[str, Any]:
    caps: dict[str, bool] = {}
    for mod in ("mss", "PIL", "cv2", "pytesseract"):
        try:
            __import__(mod)
            caps[mod] = True
        except ImportError:
            caps[mod] = False
    return {
        "mss_installed": caps["mss"],
        "pillow_installed": caps["PIL"],
        "opencv_installed": caps["cv2"],
        "pytesseract_installed": caps["pytesseract"],
    }


def validate_coordinates(x: int, y: int, width: int, height: int) -> bool:
    """Validate that (x, y) falls strictly within [0, width) x [0, height)."""
    return 0 <= x < width and 0 <= y < height
