"""Result verification helpers (never claims success without evidence)."""

from __future__ import annotations

from dataclasses import dataclass

from app.vision.ocr import extract_text_from_base64


@dataclass(frozen=True)
class VerificationResult:
    verified: bool
    method: str
    details: str


def verify_text_in_screenshot(image_base64: str, expected_text: str) -> VerificationResult:
    expected = expected_text.strip()
    if not expected:
        return VerificationResult(
            verified=False,
            method="ocr",
            details="No expected_text supplied for verification.",
        )

    ocr = extract_text_from_base64(image_base64)
    if not ocr.ok:
        return VerificationResult(
            verified=False,
            method="ocr",
            details=ocr.error or "OCR verification failed.",
        )

    found = expected.lower() in ocr.text.lower()
    return VerificationResult(
        verified=found,
        method="ocr",
        details=(
            f"Verified text '{expected}' on screen."
            if found
            else f"Expected text '{expected}' was not found in OCR output."
        ),
    )
