"""Controlled mouse automation with strict screen-boundary validation."""

from __future__ import annotations

from app.vision.monitor import validate_coordinates


class AutomationUnavailableError(RuntimeError):
    """Raised when pyautogui is not installed."""


def _load_pyautogui():
    try:
        import pyautogui  # type: ignore[import-not-found]
    except ImportError as exc:
        raise AutomationUnavailableError(
            "pyautogui is not installed. Install with: pip install pyautogui"
        ) from exc
    pyautogui.FAILSAFE = True
    return pyautogui


def _validate_point(pag, x: int, y: int) -> tuple[int, int]:
    width, height = pag.size()
    if not validate_coordinates(x, y, int(width), int(height)):
        raise ValueError(
            f"Coordinates ({x}, {y}) are outside screen bounds ({width}x{height})."
        )
    return int(x), int(y)


def move_mouse(x: int, y: int, duration: float = 0.2) -> dict:
    pag = _load_pyautogui()
    vx, vy = _validate_point(pag, x, y)
    pag.moveTo(vx, vy, duration=max(0.0, min(duration, 2.0)))
    return {"action": "move_mouse", "x": vx, "y": vy}


def click_mouse(x: int, y: int, button: str = "left", clicks: int = 1) -> dict:
    if button not in ("left", "right", "middle"):
        raise ValueError(f"Unsupported mouse button: {button}")
    if clicks not in (1, 2):
        raise ValueError("clicks must be 1 or 2.")
    pag = _load_pyautogui()
    vx, vy = _validate_point(pag, x, y)
    pag.click(x=vx, y=vy, clicks=clicks, button=button)
    return {"action": "click_mouse", "x": vx, "y": vy, "button": button, "clicks": clicks}


def scroll_mouse(amount: int) -> dict:
    clamped = max(-1000, min(int(amount), 1000))
    pag = _load_pyautogui()
    pag.scroll(clamped)
    return {"action": "scroll_mouse", "amount": clamped}
