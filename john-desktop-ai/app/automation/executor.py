"""Safe action executor dispatching validated PlannedActions to Phase 3/4 wrappers."""

from __future__ import annotations

import time
from typing import Any

from app.automation import applications, keyboard, mouse
from app.core.planner import PlannedAction
from app.security.policy import policy_engine
from app.vision.capture import capture_screenshot


def execute_action(action: PlannedAction) -> dict[str, Any]:
    if policy_engine.emergency_stop_active:
        raise PermissionError("Execution halted: global emergency stop is active.")

    kind = action.action_type.strip().lower()
    params = action.params

    if kind == "open_app":
        return applications.launch_approved_application(str(params.get("app", "")))
    if kind == "type_text":
        return keyboard.type_text(str(params.get("text", "")))
    if kind == "press_key":
        return keyboard.press_key(str(params.get("key", "")))
    if kind == "press_shortcut":
        return keyboard.press_shortcut(str(params.get("shortcut", "")))
    if kind == "move_mouse":
        return mouse.move_mouse(int(params["x"]), int(params["y"]))
    if kind == "click_mouse":
        return mouse.click_mouse(
            int(params["x"]),
            int(params["y"]),
            button=str(params.get("button", "left")),
            clicks=int(params.get("clicks", 1)),
        )
    if kind == "scroll_mouse":
        return mouse.scroll_mouse(int(params.get("amount", 0)))
    if kind == "capture_screen":
        shot = capture_screenshot(monitor_index=int(params.get("monitor", 1)))
        return {
            "action": "capture_screen",
            "width": shot.width,
            "height": shot.height,
            "format": shot.format,
            "image_base64": shot.image_base64,
        }
    if kind == "wait":
        seconds = max(0.0, min(float(params.get("seconds", 0.5)), 5.0))
        time.sleep(seconds)
        return {"action": "wait", "seconds": seconds}
    if kind == "verify_text":
        return {"action": "verify_text", "expected_text": str(params.get("expected_text", ""))}

    raise PermissionError(f"Action type '{action.action_type}' is not executable.")
