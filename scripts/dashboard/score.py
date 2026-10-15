"""Chance-corrected model scoring, propagated uncertainty, fit and usability flags.

``score_models`` turns the flat ``EvidenceRecord`` stream into one ``ModelScore`` per model
key. The universe is the union of every key seen (spec 12.1): a model with no quality
records - installed but unmeasured, or measured on speed alone - still produces a row,
carrying ``None`` rather than a zero.

Every accuracy figure is a percentage on a single 0-100 scale. A category score and its
interval therefore share the index's units, so the half-widths propagated into
``quality_index_se`` and the interval-overlap tie rule read consistently.

Conventions, each traced to the design spec:

* The index categories are ``INDEX_CATEGORIES``; instruction-following is excluded from the
  headline index (spec 12.2), and a ``quality_index_overall`` record is not a category.
* Four-choice categories (``num_choices >= 2``) use the chance correction of spec 5.1.
  Generative categories carry no ``num_choices`` and keep the raw percent of spec 5.2.
* Resource records are selected by ``metric`` name, never positionally: a model carries two
  of them and ``elapsed_seconds`` must never be read as a RAM figure (R18).
* A speed record's ``notes`` field is its source label (R20).
* ``unusable`` needs either limb of spec 12.6: loop-stop rate >= 50% in the app-generation
  panel, or format compliance < 50% on Standard-100 (R27). The flag annotates; the row stays.
* The index interval used by the tie rule is ``quality_index +- quality_index_se``. The
  propagated input is already a 95% half-width (each category half-width is 1.96 x SE), so
  the result is the index's 95% half-width and the interval is ``index +- se``, not
  ``index +- 1.96 x se``.
* ``size_gib`` is read from the resolved model file when it exists on disk, and is ``None``
  when it does not. No missing measurement is ever coerced to zero.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from . import stats
from .evidence import EvidenceRecord

INDEX_CATEGORIES: tuple[str, ...] = ("evalplus", "gsm8k", "arc_challenge", "hellaswag",
                                     "practical")
UNUSABLE_LOOP_RATE = 0.5
UNUSABLE_FORMAT_COMPLIANCE = 0.5
RAM_BUDGET_GIB = 7.4
LOW_POWER_N = 30
LOW_POWER_NOTE = "low power: n<30 cannot resolve differences under ~18pp"

_QUALITY = "quality"
_SPEED = "speed"
_RELIABILITY = "reliability"
_RESOURCE = "resource"
_DECODE = "decode_tokens_per_second"
_PEAK_RSS = "peak_rss_gib"
_LOOP_RATE = "loop_stop_rate"
_LOOP_COUNTS = "loop_stop_counts"
_FORMAT_COMPLIANCE = "format_compliance"
_UNUSABLE_LOOP_REASON = "loop-stop rate >= 50%"
_UNUSABLE_FORMAT_REASON = "format compliance < 50%"
_PERCENT = 100.0
_GIB = 1024 ** 3


@dataclass(frozen=True)
class CategoryScore:
    name: str
    score: float | None
    interval: tuple[float, float] | None
    correct: int | None
    n: int | None
    num_choices: int | None
    notes: str


@dataclass(frozen=True)
class ModelScore:
    model_key: str
    model_label: str
    model_path: str | None
    installed: bool
    quality_index: float | None
    quality_index_se: float | None
    categories: dict[str, CategoryScore]
    is_partial: bool
    decode_tokens_per_second: float | None
    speed_source: str | None
    peak_rss_gib: float | None
    size_gib: float | None
    fits: bool | None
    headroom_gib: float | None
    loop_stop_rate: float | None
    loop_stop_counts: str | None
    format_compliance: float | None
    unusable: bool
    unusable_reason: str


def score_models(records: list[EvidenceRecord]) -> list[ModelScore]:
    """Return one ``ModelScore`` per model key, ordered by ``model_key``."""
    grouped: dict[str, list[EvidenceRecord]] = {}
    for record in records:
        grouped.setdefault(record.model_key, []).append(record)
    return [_score_model(key, grouped[key]) for key in sorted(grouped)]


def tie_groups(scores: list[ModelScore]) -> list[list[str]]:
    """Return the tie groups under spec 12.7, ordered and each sorted by ``model_key``.

    Two models are joined when their index intervals overlap **or** any shared category's
    intervals overlap - the stricter rule, used deliberately because index-level precision
    is weak and over-claiming is the failure mode to avoid. Models with no interval at all
    cannot tie and each remains its own group.
    """
    keys = sorted(score.model_key for score in scores)
    by_key = {score.model_key: score for score in scores}
    parent = {key: key for key in keys}

    def find(key: str) -> str:
        while parent[key] != key:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key

    def union(first: str, second: str) -> None:
        root_a, root_b = find(first), find(second)
        if root_a != root_b:
            keep, drop = sorted((root_a, root_b))
            parent[drop] = keep

    for index, first in enumerate(keys):
        for second in keys[index + 1:]:
            if _tied(by_key[first], by_key[second]):
                union(first, second)
    groups: dict[str, list[str]] = {}
    for key in keys:
        groups.setdefault(find(key), []).append(key)
    return [groups[root] for root in sorted(groups)]


def _score_model(model_key: str, records: list[EvidenceRecord]) -> ModelScore:
    ordered = sorted(records, key=lambda item: (item.axis, item.metric,
                                                item.source_path, item.source_mtime))
    categories = _categories(ordered)
    available = [category.score for category in categories.values()
                 if category.score is not None]
    quality_index = round(sum(available) / len(available), 2) if available else None
    half_widths = [(category.interval[1] - category.interval[0]) / 2
                   for category in categories.values() if category.interval is not None]
    quality_index_se = stats.propagated_index_se(half_widths)
    if quality_index_se is not None:
        quality_index_se = round(quality_index_se, 2)
    is_partial = len(available) < len(INDEX_CATEGORIES)

    decode = _metric_record(ordered, _SPEED, _DECODE)
    peak = _metric_record(ordered, _RESOURCE, _PEAK_RSS)
    loop_rate = _metric_record(ordered, _RELIABILITY, _LOOP_RATE)
    loop_counts = _metric_record(ordered, _RELIABILITY, _LOOP_COUNTS)
    compliance = _metric_record(ordered, _RELIABILITY, _FORMAT_COMPLIANCE)

    peak_rss_gib = peak.value if peak else None
    loop_stop_rate = loop_rate.value if loop_rate else None
    format_compliance = compliance.value if compliance else None
    reasons = _unusable_reasons(loop_stop_rate, format_compliance)
    model_path = next((item.model_path for item in ordered if item.model_path), None)

    return ModelScore(
        model_key=model_key,
        model_label=_model_label(ordered),
        model_path=model_path,
        installed=any(item.installed for item in ordered),
        quality_index=quality_index,
        quality_index_se=quality_index_se,
        categories=categories,
        is_partial=is_partial,
        decode_tokens_per_second=decode.value if decode else None,
        speed_source=(decode.notes or None) if decode else None,
        peak_rss_gib=peak_rss_gib,
        size_gib=_size_gib(model_path),
        fits=None if peak_rss_gib is None else peak_rss_gib < RAM_BUDGET_GIB,
        headroom_gib=None if peak_rss_gib is None
        else round(RAM_BUDGET_GIB - peak_rss_gib, 4),
        loop_stop_rate=loop_stop_rate,
        loop_stop_counts=(loop_counts.notes or None) if loop_counts else None,
        format_compliance=format_compliance,
        unusable=bool(reasons),
        unusable_reason="; ".join(reasons),
    )


def _categories(records: list[EvidenceRecord]) -> dict[str, CategoryScore]:
    by_name: dict[str, EvidenceRecord] = {}
    for record in records:
        if record.axis == _QUALITY and record.metric in INDEX_CATEGORIES:
            by_name.setdefault(record.metric, record)
    return {name: _category(name, by_name.get(name)) for name in INDEX_CATEGORIES}


def _category(name: str, record: EvidenceRecord | None) -> CategoryScore:
    if record is None:
        return CategoryScore(name, None, None, None, None, None, "")
    score, interval = _normalized(record.correct, record.n, record.num_choices)
    notes = record.notes
    if record.n is not None and record.n < LOW_POWER_N:
        notes = _join_notes(notes, LOW_POWER_NOTE)
    return CategoryScore(name, score, interval, record.correct, record.n,
                         record.num_choices, notes)


def _normalized(correct: int | None, n: int | None, num_choices: int | None
                ) -> tuple[float | None, tuple[float, float] | None]:
    if correct is None or n is None or n <= 0:
        return None, None
    if num_choices is not None and num_choices >= 2:
        return (stats.chance_corrected_score(correct, n, num_choices),
                _as_percent(stats.scaled_interval(correct, n, num_choices)))
    return round(_PERCENT * correct / n, 2), _as_percent(stats.proportion_interval(correct, n))


def _as_percent(interval: tuple[float, float] | None) -> tuple[float, float] | None:
    if interval is None:
        return None
    return (interval[0] * _PERCENT, interval[1] * _PERCENT)


def _metric_record(records: list[EvidenceRecord], axis: str, metric: str
                   ) -> EvidenceRecord | None:
    for record in records:
        if record.axis == axis and record.metric == metric:
            return record
    return None


def _model_label(records: list[EvidenceRecord]) -> str:
    labels = sorted({record.model_label for record in records if record.model_label})
    if not labels:
        return ""
    files = [label for label in labels if label.lower().endswith(".gguf")]
    return files[0] if files else labels[0]


def _unusable_reasons(loop_stop_rate: float | None, format_compliance: float | None
                      ) -> list[str]:
    reasons = []
    if loop_stop_rate is not None and loop_stop_rate >= UNUSABLE_LOOP_RATE:
        reasons.append(_UNUSABLE_LOOP_REASON)
    if format_compliance is not None and format_compliance < UNUSABLE_FORMAT_COMPLIANCE:
        reasons.append(_UNUSABLE_FORMAT_REASON)
    return reasons


def _size_gib(model_path: str | None) -> float | None:
    if not model_path:
        return None
    try:
        size = Path(model_path).stat().st_size
    except OSError:
        return None
    return round(size / _GIB, 4)


def _join_notes(*parts: str) -> str:
    return "; ".join(part for part in parts if part)


def _index_interval(score: ModelScore) -> tuple[float, float] | None:
    if score.quality_index is None or score.quality_index_se is None:
        return None
    return (score.quality_index - score.quality_index_se,
            score.quality_index + score.quality_index_se)


def _tied(first: ModelScore, second: ModelScore) -> bool:
    first_index, second_index = _index_interval(first), _index_interval(second)
    if first_index is not None and second_index is not None:
        if stats.intervals_overlap(first_index, second_index):
            return True
    for name in INDEX_CATEGORIES:
        left = first.categories.get(name)
        right = second.categories.get(name)
        if left is None or right is None or left.interval is None or right.interval is None:
            continue
        if stats.intervals_overlap(left.interval, right.interval):
            return True
    return False
