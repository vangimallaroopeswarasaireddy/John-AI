"""Result verification engine (never reports success without real evidence)."""

from __future__ import annotations

from dataclasses import dataclass

from app.vision.engine import run_ocr


@dataclass(frozen=True)
class VerificationOutcome:
    verified: bool
    method: str
    details: str


def verify_expected_text(image_base64: str, expected_text: str) -> VerificationOutcome:
    target = expected_text.strip()
    if not target:
        return VerificationOutcome(False, "ocr", "No expected_text provided.")
    ocr = run_ocr(image_base64)
    if not ocr["ok"]:
        return VerificationOutcome(False, "ocr", ocr.get("error") or "OCR failed.")
    found = target.lower() in ocr["text"].lower()
    return VerificationOutcome(
        verified=found,
        method="ocr",
        details=(
            f"Verified '{target}' in screen text."
            if found
            else f"Expected text '{target}' not found in screen text."
        ),
    )
