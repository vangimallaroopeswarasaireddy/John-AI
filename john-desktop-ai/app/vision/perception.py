"""Vision perception interface powered by Ollama Gemma 3 4B (gemma3:4b)."""

from __future__ import annotations

from app.core.model_manager import ModelManager, model_manager


async def analyze_image_base64(
    image_base64: str,
    prompt: str = "Describe what is visible on this Windows desktop screenshot, including open windows and key UI elements.",
    *,
    manager: ModelManager | None = None,
    model_override: str | None = None,
) -> dict[str, str]:
    cleaned_image = image_base64.strip()
    if not cleaned_image:
        raise ValueError("image_base64 cannot be empty.")

    # Strip optional data URL prefix (e.g. data:image/png;base64,...)
    if "," in cleaned_image and cleaned_image.startswith("data:"):
        cleaned_image = cleaned_image.split(",", 1)[1].strip()

    active_manager = manager or model_manager
    description, used_model = await active_manager.chat_with_role(
        "vision",
        [
            {
                "role": "user",
                "content": prompt.strip(),
                "images": [cleaned_image],
            }
        ],
        model_override=model_override,
    )
    return {"model": used_model, "description": description}
