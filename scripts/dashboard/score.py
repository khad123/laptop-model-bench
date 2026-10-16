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
* Resource records are selected by ``metric`` name, never positionally: a model carries
  three of them and ``elapsed_seconds`` must never be read as a RAM figure (R18).
* A speed record's ``notes`` field is its source label (R20).
* ``fits`` is kept as a ``bool | None`` for compatibility, but a verdict is only asserted
  when the run records swap-*in* and run-time available RAM (R48). Peak swap *used*
  (``pswpout``) is not a memory-pressure signal on a zram host, where the kernel
  opportunistically compresses cold anonymous pages because compressed swap is cheap, so the
  legacy artifacts - which carry only ``peak_swap_used_gib`` - yield ``fits is None`` with
  ``fit_verdict == "indeterminate"``, never ``False``. ``fit_verdict`` distinguishes the
  four cases ("fits", "does not fit", "indeterminate", "not measured") and ``fit_reason``
  names why, so the two ``None`` meanings are never conflated (R43's lesson).
* ``unusable`` needs either limb of spec 12.6: loop-stop rate >= 50% in the app-generation
  panel, or format compliance < 50% on Standard-100 (R27). The flag annotates; the row stays.
* ``tie_groups`` returns connected components (display clusters); ``tied_with`` is the
  pairwise tie relation used by ``competition_rank``. See ``tie_groups``'s docstring.
* Spec 6.1: records are aggregated only within one ``comparable_group``. A metric whose
  records span two groups selects neither (``_sole_record``) rather than taking the first by
  sort order; ``audit`` reports the conflict so the skipped value is not silent.
* Truncation (spec 12.5) is an inferred share carried beside the store as
  ``TruncationStat`` and passed to ``score_models``; a caller that omits it gets ``None``,
  never a fabricated zero.
* The index interval used by the tie rule is ``quality_index +- quality_index_se``. The
  propagated input is already a 95% half-width (each category half-width is 1.96 x SE), so
  the result is the index's 95% half-width and the interval is ``index +- se``, not
  ``index +- 1.96 x se``.
* ``size_gib`` is the resolved model file's size when the model is installed, else ``None``.
  No missing measurement is ever coerced to zero.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

from . import stats
from .evidence import EvidenceRecord, TruncationStat

INDEX_CATEGORIES: tuple[str, ...] = ("evalplus", "gsm8k", "arc_challenge", "hellaswag",
                                     "practical")
UNUSABLE_LOOP_RATE = 0.5
UNUSABLE_FORMAT_COMPLIANCE = 0.5
#: Spec 5.7's two thresholds live together: the fit budget and the headroom warning band.
RAM_BUDGET_GIB = 7.4
HEADROOM_WARNING_GIB = 1.0
#: A fit verdict is only asserted when the run records swap-in and run-time available RAM.
#: Swap-in is "negligible" when it is at most this fraction of peak RSS (R48). The live
#: measurement that motivated the correction was ~1.3 MiB swap-in against 1072 MiB RSS
#: (about 0.1%), so 2% admits it with an order of magnitude of margin while still rejecting
#: a run that paged real working-set pages back in.
NEGLIGIBLE_SWAP_IN_FRACTION = 0.02
#: The four fit verdicts. ``fit_verdict`` is the discriminator that keeps "not measured"
#: and "indeterminate" from being read as the same thing (R43).
FIT_VERDICT_FITS = "fits"
FIT_VERDICT_DOES_NOT_FIT = "does not fit"
FIT_VERDICT_INDETERMINATE = "indeterminate"
FIT_VERDICT_NOT_MEASURED = "not measured"
LOW_POWER_N = 30
LOW_POWER_NOTE = "low power: n<30 cannot resolve differences under ~18pp"

_QUALITY = "quality"
_SPEED = "speed"
_RELIABILITY = "reliability"
_RESOURCE = "resource"
_DECODE = "decode_tokens_per_second"
_PEAK_RSS = "peak_rss_gib"
_PEAK_SWAP = "peak_swap_used_gib"
_SWAP_IN = "swap_in_gib"
_AVAILABLE_RAM = "available_ram_gib"
_LOOP_RATE = "loop_stop_rate"
_LOOP_COUNTS = "loop_stop_counts"
_FORMAT_COMPLIANCE = "format_compliance"
_UNUSABLE_LOOP_REASON = "loop-stop rate >= 50%"
_UNUSABLE_FORMAT_REASON = "format compliance < 50%"
_FIT_REASON_NOT_MEASURED = "no Standard-100 resource measurement recorded"
#: The peak RSS exists but spec 6.1 refuses to select it, because more than one
#: ``comparable_group`` reports it. That is a different state from "not recorded at all", and
#: it must not borrow that reason: the row's own swap column proves a measurement exists.
_FIT_REASON_WITHHELD = ("this model's peak RSS is reported by more than one comparable_group, "
                        "so spec 6.1 selects neither and no fit verdict can be based on it; the "
                        "audit reports the conflict")
#: One reason per missing key, so the verdict never claims a cause the run's own records
#: contradict. The legacy case (both keys absent) keeps the original wording.
_FIT_REASON_INDETERMINATE = ("legacy artifact records only peak swap used, which cannot "
                             "distinguish kernel housekeeping from memory pressure")
_FIT_REASON_NO_SWAP_IN = ("run records no swap-in measurement, so a fit verdict cannot be "
                          "determined")
_FIT_REASON_NO_AVAILABLE_RAM = ("run records no run-time available RAM, so a fit verdict "
                                "cannot be determined")
_FIT_REASON_FITS = ("peak RSS below budget, swap-in negligible against peak RSS, and "
                    "run-time available RAM above peak RSS")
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
    tied_with: tuple[str, ...]
    decode_tokens_per_second: float | None
    speed_source: str | None
    peak_rss_gib: float | None
    size_gib: float | None
    fits: bool | None
    fit_verdict: str
    fit_reason: str
    headroom_gib: float | None
    peak_swap_used_gib: float | None
    loop_stop_rate: float | None
    loop_stop_counts: str | None
    format_compliance: float | None
    truncation_rate: float | None
    truncation_note: str
    unusable: bool
    unusable_reason: str


def score_models(records: list[EvidenceRecord],
                 truncation: dict[str, TruncationStat] | None = None) -> list[ModelScore]:
    """Return one ``ModelScore`` per model key, ordered by ``model_key``.

    ``truncation`` is spec 12.5's inferred share per model, keyed by ``model_key``. It is a
    derived inference carried beside the evidence store rather than a stored measurement, so
    it is an explicit optional input here rather than another record: a caller that omits it
    gets ``None`` (shown as the em dash), never a fabricated zero.
    """
    grouped: dict[str, list[EvidenceRecord]] = {}
    for record in records:
        grouped.setdefault(record.model_key, []).append(record)
    truncation_by_key = truncation or {}
    scored = [_score_model(key, grouped[key], truncation_by_key.get(key))
              for key in sorted(grouped)]
    return [replace(score, tied_with=_tied_with(score, scored)) for score in scored]


def _tied_with(score: ModelScore, scores: list[ModelScore]) -> tuple[str, ...]:
    """Return the other models mutually tied with ``score``, ordered by ``model_key``."""
    return tuple(other.model_key for other in scores
                 if other.model_key != score.model_key and _tied(score, other))


def tie_groups(scores: list[ModelScore]) -> list[list[str]]:
    """Return the tie **clusters** under spec 12.7, ordered and each sorted by ``model_key``.

    These are connected components of the pairwise tie relation, used to group rows for
    display. Membership is **not** a claim that every member is tied to every other: spec
    12.7 defines the relation pairwise, and transitivity can bridge two models whose own
    intervals do not overlap. Use ``tied_with`` for the honest per-model ties and
    ``competition_rank`` for ranking.

    Two models are joined when their index intervals overlap **or** any shared category's
    intervals overlap - the stricter rule, used deliberately because index-level precision
    is weak and over-claiming is the failure mode to avoid. Models with no interval at all
    cannot tie and each remains its own component.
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


def competition_rank(scores: list[ModelScore]) -> dict[str, int]:
    """Return a competition rank per ranked model, keyed by ``model_key``.

    A model's rank is one plus the number of models that are **not** mutually tied with it
    (``tied_with``) and score strictly higher. Only one direction is a fact: models that
    share a rank are mutually tied. The converse is **false** and must not be claimed - the
    tie relation is not transitive, so two mutually-tied models can receive different ranks
    (verified on the real store: 20 of its 86 mutually-tied pairs receive different ranks, so
    no total order over that relation is fully honest). The rank is a display ordinal
    subordinate to the pairwise ``tied_with`` claim, never a tie claim of its own.

    Models without a ``quality_index`` cannot be ranked and are absent from the result.
    """
    ranked = sorted((score for score in scores if score.quality_index is not None),
                    key=lambda score: score.model_key)
    return {
        score.model_key: 1 + sum(
            1 for other in ranked
            if other.model_key not in score.tied_with
            and other.quality_index > score.quality_index)
        for score in ranked
    }


def _score_model(model_key: str, records: list[EvidenceRecord],
                 truncation: TruncationStat | None = None) -> ModelScore:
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
    swap = _metric_record(ordered, _RESOURCE, _PEAK_SWAP)
    swap_in = _metric_record(ordered, _RESOURCE, _SWAP_IN)
    available_ram = _metric_record(ordered, _RESOURCE, _AVAILABLE_RAM)
    loop_rate = _metric_record(ordered, _RELIABILITY, _LOOP_RATE)
    loop_counts = _metric_record(ordered, _RELIABILITY, _LOOP_COUNTS)
    compliance = _metric_record(ordered, _RELIABILITY, _FORMAT_COMPLIANCE)

    peak_rss_gib = peak.value if peak else None
    peak_swap_used_gib = swap.value if swap else None
    loop_stop_rate = loop_rate.value if loop_rate else None
    format_compliance = compliance.value if compliance else None
    reasons = _unusable_reasons(loop_stop_rate, format_compliance)
    model_path = next((item.model_path for item in ordered if item.model_path), None)
    installed = any(item.installed for item in ordered)
    fits, fit_verdict, fit_reason = _fit_verdict(
        peak_rss_gib, swap_in.value if swap_in else None,
        available_ram.value if available_ram else None,
        withheld=_withheld(ordered, _RESOURCE, _PEAK_RSS))

    return ModelScore(
        model_key=model_key,
        model_label=_model_label(ordered),
        model_path=model_path,
        installed=installed,
        quality_index=quality_index,
        quality_index_se=quality_index_se,
        categories=categories,
        is_partial=is_partial,
        tied_with=(),
        decode_tokens_per_second=decode.value if decode else None,
        speed_source=(decode.notes or None) if decode else None,
        peak_rss_gib=peak_rss_gib,
        size_gib=_size_gib(model_path) if installed else None,
        fits=fits,
        fit_verdict=fit_verdict,
        fit_reason=fit_reason,
        headroom_gib=None if peak_rss_gib is None
        else round(RAM_BUDGET_GIB - peak_rss_gib, 4),
        peak_swap_used_gib=peak_swap_used_gib,
        loop_stop_rate=loop_stop_rate,
        loop_stop_counts=(loop_counts.notes or None) if loop_counts else None,
        format_compliance=format_compliance,
        truncation_rate=None if truncation is None else truncation.rate,
        truncation_note="" if truncation is None else truncation.notes,
        unusable=bool(reasons),
        unusable_reason="; ".join(reasons),
    )


def _categories(records: list[EvidenceRecord]) -> dict[str, CategoryScore]:
    grouped: dict[str, list[EvidenceRecord]] = {}
    for record in records:
        if record.axis == _QUALITY and record.metric in INDEX_CATEGORIES:
            grouped.setdefault(record.metric, []).append(record)
    return {name: _category(name, _sole_record(grouped.get(name, [])))
            for name in INDEX_CATEGORIES}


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
    return _sole_record([record for record in records
                         if record.axis == axis and record.metric == metric])


def _withheld(records: list[EvidenceRecord], axis: str, metric: str) -> bool:
    """Return True when ``(axis, metric)`` has records but spec 6.1 refuses to select one.

    A metric is withheld when it carries more than one ``comparable_group``: two protocols
    measured the same thing and neither may be preferred. This is deliberately distinguished
    from "no record at all", because the two states must not be explained by the same reason -
    a model with a withheld peak RSS still has a recorded Standard-100 measurement.
    """
    groups = {record.comparable_group for record in records
              if record.axis == axis and record.metric == metric}
    return len(groups) > 1


def _sole_record(records: list[EvidenceRecord]) -> EvidenceRecord | None:
    """Return the one record usable for aggregation, or None when comparable groups conflict.

    Spec 6.1: records are only ever aggregated when their ``comparable_group`` matches. When
    two records share an ``(axis, metric)`` but differ in ``comparable_group`` - for example
    the planned ``evalplus`` vs ``evalplus-164`` split of spec 12.3 - the selection skips them
    rather than silently taking the first by sort order, so an incompatible protocol can never
    be averaged into a number. ``audit`` reports the pair so the gap is visible, not silent.

    ``records`` is pre-sorted by the caller, so the ordering here is deterministic.
    """
    if not records:
        return None
    if len({record.comparable_group for record in records}) > 1:
        return None
    return records[0]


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


def _fit_verdict(peak_rss_gib: float | None, swap_in_gib: float | None,
                 available_ram_gib: float | None, withheld: bool = False
                 ) -> tuple[bool | None, str, str]:
    """Return ``(fits, fit_verdict, fit_reason)`` for the corrected spec 5.7 rule (R48).

    A verdict is asserted **only** when the run records swap-*in* and run-time available RAM.
    Peak swap *used* (``pswpout``) is deliberately not used: on a zram host the kernel
    opportunistically compresses cold anonymous pages precisely because compressed swap is
    cheap, so swap-out tracks kernel housekeeping, not memory pressure. The legacy artifacts
    carry only ``peak_swap_used_gib``, so for them the honest result is an indeterminate
    verdict, never ``False``.

    The corrected criterion is::

        fits  iff  peak_rss_gib < RAM_BUDGET_GIB
              and  swap_in_gib <= NEGLIGIBLE_SWAP_IN_FRACTION * peak_rss_gib
              and  available_ram_gib > peak_rss_gib

    ``peak_rss_gib is None`` (no measurement) yields "not measured"; a measured model whose
    run lacks **either** new field yields "indeterminate", with a reason that names the key
    actually missing rather than asserting a cause the run's records may contradict. The two
    are kept distinct so their em dashes are not read as the same thing.

    ``withheld`` distinguishes the two ways ``peak_rss_gib`` can arrive as ``None``: the metric
    was never recorded, or it was recorded by more than one ``comparable_group`` and spec 6.1
    refused to select one. Both keep the "not measured" verdict - no verdict is supportable
    either way - but they get **different reasons**, because the second case has a measurement
    and telling the reader there is none would be false.
    """
    if peak_rss_gib is None:
        if withheld:
            return None, FIT_VERDICT_NOT_MEASURED, _FIT_REASON_WITHHELD
        return None, FIT_VERDICT_NOT_MEASURED, _FIT_REASON_NOT_MEASURED
    if swap_in_gib is None and available_ram_gib is None:
        return None, FIT_VERDICT_INDETERMINATE, _FIT_REASON_INDETERMINATE
    if swap_in_gib is None:
        return None, FIT_VERDICT_INDETERMINATE, _FIT_REASON_NO_SWAP_IN
    if available_ram_gib is None:
        return None, FIT_VERDICT_INDETERMINATE, _FIT_REASON_NO_AVAILABLE_RAM
    under_budget = peak_rss_gib < RAM_BUDGET_GIB
    negligible = (swap_in_gib <= NEGLIGIBLE_SWAP_IN_FRACTION * peak_rss_gib
                  if peak_rss_gib > 0 else swap_in_gib <= 0)
    headroom = available_ram_gib > peak_rss_gib
    failures = []
    if not under_budget:
        failures.append(f"peak RSS {peak_rss_gib:.2f} GiB \u2265 {RAM_BUDGET_GIB:.1f} GiB")
    if not negligible:
        failures.append(f"swap-in {swap_in_gib:.3f} GiB exceeds "
                        f"{NEGLIGIBLE_SWAP_IN_FRACTION:.0%} of peak RSS")
    if not headroom:
        failures.append(f"run-time available RAM {available_ram_gib:.2f} GiB is not above "
                        f"peak RSS {peak_rss_gib:.2f} GiB")
    if failures:
        return False, FIT_VERDICT_DOES_NOT_FIT, "; ".join(failures)
    return True, FIT_VERDICT_FITS, _FIT_REASON_FITS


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
