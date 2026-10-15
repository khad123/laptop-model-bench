"""Statistical primitives for chance-corrected scores, intervals and propagated error."""

from __future__ import annotations

import math


def chance_corrected_score(correct: int, n: int, num_choices: int) -> float | None:
    """Return the chance-corrected accuracy as a percent, or None when undefined."""
    if n <= 0 or num_choices < 2:
        return None
    baseline = 1 / num_choices
    normalized = (correct / n - baseline) / (1 - baseline)
    return round(max(0.0, normalized) * 100, 2)


def proportion_interval(correct: int, n: int, z: float = 1.96) -> tuple[float, float] | None:
    """Return the Wald interval for an accuracy proportion, clamped to [0, 1]."""
    if n <= 0:
        return None
    p = correct / n
    half = z * math.sqrt(p * (1 - p) / n)
    return (max(0.0, p - half), min(1.0, p + half))


def scaled_interval(correct: int, n: int, num_choices: int, z: float = 1.96) -> tuple[float, float] | None:
    """Return the Wald interval rescaled into chance-corrected units, clamped to [0, 1]."""
    if n <= 0 or num_choices < 2:
        return None
    interval = proportion_interval(correct, n, z)
    if interval is None:
        return None
    baseline = 1 / num_choices
    scale = 1 / (1 - baseline)
    low, high = interval
    return (max(0.0, min(1.0, (low - baseline) * scale)),
            max(0.0, min(1.0, (high - baseline) * scale)))


def intervals_overlap(a: tuple[float, float], b: tuple[float, float]) -> bool:
    """Return True when the two closed intervals share any point."""
    return a[0] <= b[1] and b[0] <= a[1]


def propagated_index_se(category_ses: list[float | None]) -> float | None:
    """Return the equal-weight propagated standard error, or None without usable inputs."""
    usable = [se for se in category_ses if se is not None]
    if not usable:
        return None
    return math.sqrt(sum(se * se for se in usable)) / len(usable)
