"""Phase 7 safe Windows UI & hardware control wrappers for JOHN PC Assistant.

Zero raw shell/PowerShell execution and zero Registry editing.
Includes a thread-safe panic hotkey (Ctrl+Alt+Q) using pynput that immediately sets ABORT_EVENT
to halt any active UI automation loop, and requires explicit human approval for destructive clicks.
"""

from __future__ import annotations

import argparse
import threading
from pathlib import Path
from typing import Any, Callable

from audit_log import log_event, require_approval

BASE_DIR = Path(__file__).resolve().parent
ABORT_EVENT = threading.Event()

DESTRUCTIVE_LABELS: frozenset[str] = frozenset(
    {"send", "delete", "remove", "submit", "buy", "pay", "confirm", "uninstall", "erase", "format"}
)


def trigger_panic_stop() -> None:
    """Set the global abort event to stop active UI automation immediately."""
    ABORT_EVENT.set()
    log_event(
        tool_name="panic_stop",
        arguments={"hotkey": "Ctrl+Alt+Q"},
        outcome_status="ok",
        result_preview="Global UI automation panic stop activated.",
        mode="offline",
        backend="system",
    )


def reset_panic_stop() -> None:
    """Clear the abort flag before starting a new explicitly approved automation sequence."""
    ABORT_EVENT.clear()


def _check_not_aborted() -> None:
    if ABORT_EVENT.is_set():
        raise RuntimeError("Automation aborted by global panic stop (Ctrl+Alt+Q).")


def start_panic_hotkey() -> Any:
    """Start a background pynput listener for Ctrl+Alt+Q to trigger ABORT_EVENT."""
    from pynput import keyboard  # type: ignore[import-not-found]

    listener = keyboard.GlobalHotKeys({"<ctrl>+<alt>+q": trigger_panic_stop})
    listener.daemon = True
    listener.start()
    return listener


def is_destructive_label(label: str) -> bool:
    """Return True if a UI button/control label implies an irreversible or external action."""
    tokens = {tok.strip(".,:!").lower() for tok in str(label).split()}
    return bool(tokens & DESTRUCTIVE_LABELS)


def list_visible_windows() -> list[str]:
    """List non-empty top-level window titles using pywinauto (UIA backend)."""
    _check_not_aborted()
    from pywinauto import Desktop  # type: ignore[import-not-found]

    desktop = Desktop(backend="uia")
    titles = [w.window_text().strip() for w in desktop.windows()]
    return [t for t in titles if t][:40]


def click_ui_button(
    window_title_re: str,
    button_label: str,
    *,
    backend: str = "uia",
    approval_handler: Callable[[str], bool] | None = None,
    db_path: Path | None = None,
) -> tuple[str, str]:
    """Click a named button inside a matching window (uia for modern, win32 for classic).

    Destructive button labels (Send, Delete, Submit, etc.) always require human approval.
    """
    _check_not_aborted()
    if backend not in {"uia", "win32"}:
        return ("blocked", f"Invalid pywinauto backend '{backend}'. Use 'uia' or 'win32'.")

    needs_approval = is_destructive_label(button_label)
    approved: bool | None = None
    if needs_approval:
        approved = require_approval(
            f"Click destructive button '{button_label}' in window matching '{window_title_re}'?",
            handler=approval_handler,
        )
        if not approved:
            msg = f"Cancelled clicking '{button_label}'."
            log_event(
                tool_name="click_ui_button",
                arguments={"window": window_title_re, "button": button_label, "backend": backend},
                outcome_status="cancelled",
                result_preview=msg,
                mode="offline",
                backend="local",
                approval_required=True,
                approved=False,
                db_path=db_path,
            )
            return ("cancelled", msg)

    from pywinauto import Application  # type: ignore[import-not-found]

    _check_not_aborted()
    app = Application(backend=backend).connect(title_re=window_title_re, timeout=5)
    win = app.top_window()
    btn = win.child_window(title=button_label, control_type="Button")
    btn.click_input()
    msg = f"Clicked '{button_label}' in '{window_title_re}' ({backend})."
    log_event(
        tool_name="click_ui_button",
        arguments={"window": window_title_re, "button": button_label, "backend": backend},
        outcome_status="ok",
        result_preview=msg,
        mode="offline",
        backend="local",
        approval_required=needs_approval,
        approved=approved,
        db_path=db_path,
    )
    return ("ok", msg)


def _get_volume_interface():
    from ctypes import POINTER, cast

    from comtypes import CLSCTX_ALL  # type: ignore[import-not-found]
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume  # type: ignore[import-not-found]

    devices = AudioUtilities.GetSpeakers()
    # pycaw 2025+/2026 returns AudioDevice wrapper exposing EndpointVolume directly
    if hasattr(devices, "EndpointVolume"):
        return devices.EndpointVolume
    interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
    return cast(interface, POINTER(IAudioEndpointVolume))


def get_volume() -> dict[str, Any]:
    """Return master speaker volume percent (0..100) and mute state via pycaw."""
    vol = _get_volume_interface()
    level = round(float(vol.GetMasterVolumeLevelScalar()) * 100.0, 1)
    muted = bool(vol.GetMute())
    return {"volume_percent": level, "muted": muted}


def set_volume(percent: float, *, mute: bool | None = None) -> dict[str, Any]:
    """Set master speaker volume clamped to 0..100% and optional mute state."""
    clamped = max(0.0, min(100.0, float(percent)))
    vol = _get_volume_interface()
    vol.SetMasterVolumeLevelScalar(clamped / 100.0, None)
    if mute is not None:
        vol.SetMute(1 if mute else 0, None)
    return get_volume()


def get_brightness() -> dict[str, Any]:
    """Read laptop display brightness; reports unsupported cleanly on external monitors."""
    try:
        import screen_brightness_control as sbc  # type: ignore[import-not-found]

        levels = sbc.get_brightness()
        return {"supported": True, "levels": levels}
    except Exception as exc:
        return {"supported": False, "error": str(exc)}


def set_brightness(percent: int) -> dict[str, Any]:
    """Set display brightness clamped to 0..100%."""
    clamped = max(0, min(100, int(percent)))
    try:
        import screen_brightness_control as sbc  # type: ignore[import-not-found]

        sbc.set_brightness(clamped)
        return {"supported": True, "brightness_percent": clamped}
    except Exception as exc:
        return {"supported": False, "error": str(exc)}


def capture_monitor_screenshot(output_path: Path | None = None, *, monitor_index: int = 1) -> Path:
    """Capture a single monitor screenshot via mss (explicit user-triggered only)."""
    _check_not_aborted()
    import mss  # type: ignore[import-not-found]
    import mss.tools  # type: ignore[import-not-found]

    target = Path(output_path) if output_path is not None else (BASE_DIR / "screenshot_latest.png")
    target.parent.mkdir(parents=True, exist_ok=True)
    mss_ctor = getattr(mss, "MSS", None) or mss.mss
    with mss_ctor() as sct:
        idx = max(1, min(int(monitor_index), len(sct.monitors) - 1))
        shot = sct.grab(sct.monitors[idx])
        mss.tools.to_png(shot.rgb, shot.size, output=str(target))
    return target


def read_clipboard() -> str:
    """Safely read Unicode text from the Windows clipboard."""
    import pyperclip  # type: ignore[import-not-found]

    return str(pyperclip.paste() or "")


def write_clipboard(text: str) -> None:
    """Safely copy Unicode text to the Windows clipboard."""
    import pyperclip  # type: ignore[import-not-found]

    pyperclip.copy(str(text))


def create_downloads_watcher(folder: Path, on_new_file: Callable[[Path], None]):
    """Create a watchdog Observer watching folder for new files (caller controls start/stop).

    Never moves or deletes files automatically — callback must enforce confirmation or opt-in rules.
    """
    from watchdog.events import FileSystemEventHandler  # type: ignore[import-not-found]
    from watchdog.observers import Observer  # type: ignore[import-not-found]

    class _Handler(FileSystemEventHandler):
        def on_created(self, event):
            if not event.is_directory:
                on_new_file(Path(event.src_path))

    observer = Observer()
    observer.schedule(_Handler(), str(Path(folder).resolve()), recursive=False)
    return observer


def main() -> int:
    parser = argparse.ArgumentParser(description="JOHN Phase 7 safe Windows UI & hardware control.")
    parser.add_argument("--list-windows", action="store_true", help="List visible top-level window titles.")
    parser.add_argument("--volume", action="store_true", help="Read current master volume and mute state.")
    parser.add_argument("--brightness", action="store_true", help="Read laptop display brightness.")
    parser.add_argument("--screenshot", action="store_true", help="Capture primary monitor screenshot.")
    parser.add_argument("--clipboard", action="store_true", help="Read clipboard text length preview.")
    args = parser.parse_args()

    if args.list_windows:
        for title in list_visible_windows():
            print(title)
        return 0
    if args.volume:
        print(get_volume())
        return 0
    if args.brightness:
        print(get_brightness())
        return 0
    if args.screenshot:
        path = capture_monitor_screenshot()
        print(f"Saved screenshot to {path}")
        return 0
    if args.clipboard:
        txt = read_clipboard()
        print(f"Clipboard length: {len(txt)} char(s)")
        return 0
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
