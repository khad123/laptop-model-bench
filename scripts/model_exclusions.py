"""Models intentionally omitted from interactive benchmark comparisons."""

from pathlib import Path


EXCLUDED_MODELS = {
    "google_gemma-3-4b-it-Q4_K_M.gguf": "Gemma 3 4B Q4_K_M",
    "Qwen_Qwen3.5-4B-Q4_K_M.gguf": "Qwen3.5 4B Q4_K_M",
    "MiniCPM5-2B-Q8_0.gguf": "MiniCPM5 2B Q8_0",
    "jamba-reasoning-3b-Q4_K_M.gguf": "Jamba Reasoning 3B",
    "LFM2.5-1.2B-Thinking-Q4_K_M.gguf": "LFM2.5 Thinking 1.2B",
}
EXCLUDED_MODEL_FAMILIES = {
    "jamba-reasoning-3b": "Jamba Reasoning 3B",
    "lfm2.5-1.2b-thinking": "LFM2.5 Thinking 1.2B",
}


def excluded_model_reason(path: str | Path) -> str | None:
    """Return the exclusion label for an exact model file, if configured."""
    name = Path(path).name
    if "mmproj" in name.lower():
        return "multimodal projector asset"
    if name in EXCLUDED_MODELS:
        return EXCLUDED_MODELS[name]
    folded_name = name.casefold()
    for family, reason in EXCLUDED_MODEL_FAMILIES.items():
        if family in folded_name:
            return reason
    return None
