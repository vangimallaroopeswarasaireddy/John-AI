"""Controlled keyboard automation with key/shortcut allowlists and length limits."""

from __future__ import annotations

from app.automation.mouse import AutomationUnavailableError

ALLOWED_KEYS = frozenset(
    {"enter", "tab", "escape", "backspace", "delete", "up", "down", "left", "right", "home", "end"}
)

ALLOWED_SHORTCUTS: dict[str, tuple[str, ...]] = {
    "ctrl+c": ("ctrl", "c"),
    "ctrl+v": ("ctrl", "v"),
    "ctrl+a": ("ctrl", "a"),
    "ctrl+s": ("ctrl", "s"),
    "ctrl+z": ("ctrl", "z"),
}

MAX_TYPE_LENGTH = 500


def _load_pyautogui():
    try:
        import pyautogui  # type: ignore[import-not-found]
    except ImportError as exc:
        raise AutomationUnavailableError(
            "pyautogui is not installed. Install with: pip install pyautogui"
        ) from exc
    pyautogui.FAILSAFE = True
    return pyautogui


def type_text(text: str, interval: float = 0.02) -> dict:
    if not text:
        raise ValueError("Text to type cannot be empty.")
    if len(text) > MAX_TYPE_LENGTH:
        raise ValueError(f"Text exceeds maximum safe length ({MAX_TYPE_LENGTH} chars).")
    pag = _load_pyautogui()
    pag.write(text, interval=max(0.0, min(interval, 0.2)))
    return {"action": "type_text", "length": len(text)}


def press_key(key: str) -> dict:
    normalized = key.strip().lower()
    if normalized not in ALLOWED_KEYS:
        raise PermissionError(
            f"Key '{key}' is not in the allowed key list: {sorted(ALLOWED_KEYS)}"
        )
    pag = _load_pyautogui()
    pag.press(normalized)
    return {"action": "press_key", "key": normalized}


def press_shortcut(shortcut: str) -> dict:
    normalized = shortcut.strip().lower().replace(" ", "")
    if normalized not in ALLOWED_SHORTCUTS:
        raise PermissionError(
            f"Shortcut '{shortcut}' is not in the allowed shortcut list: {sorted(ALLOWED_SHORTCUTS.keys())}"
        )
    pag = _load_pyautogui()
    pag.hotkey(*ALLOWED_SHORTCUTS[normalized])
    return {"action": "press_shortcut", "shortcut": normalized}
