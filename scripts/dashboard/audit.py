"""Audit of internally inconsistent measurements: reports, never discards (spec 6.4).

``find_audit_findings`` reads the flat evidence stream and the scored rows, and emits an
``AuditFinding`` for every measurement that cannot be trusted. Four categories:

* ``impossible_elapsed_time`` (high) - the recorded ``elapsed_seconds`` implies too little
  generated work at the recorded decode rate. Total output tokens are not in the evidence
  store, so the quantity is **derived** as ``elapsed_seconds x decode_tokens_per_second``
  over a 100-task run. That is a heuristic over two rates, not a measurement of emitted
  tokens, and each finding says so and carries the raw numbers. It fires below
  ``MIN_PLAUSIBLE_TOKENS_PER_TASK``, which already carries spec 6.4's factor-of-2
  parallelism allowance: the floor is deliberately extreme, and the nearest unfired model
  sits more than twice above it.
* ``incomplete_run`` (high) - a model with recorded failures and no complete 100-task
  summary (no quality-axis record at all). Such a model is classified, not omitted.
* ``conflicting_speed_sources`` (high) - one model with decode rates from both
  ``llama-bench`` and the in-run panel, differing by more than ``SPEED_SOURCE_TOLERANCE``.
  A speed record's ``notes`` field is its source label (R20). No model in the current store
  has both sources, so this guard emits **no** finding on today's data (R21): a fabricated
  finding is worse than a silent one.
* ``below_chance_performance`` (medium) - a category whose raw proportion is below
  ``1/num_choices``. Worse than guessing is a model or harness defect, not a capability
  result, so it is recorded rather than left to the clamp.

Severity separates the two concerns: the contradictions that make a headline number
undependable (time, completeness, speed source) outrank a category-level anomaly.

The auditor only ever adds findings. It never deletes, corrects or excludes a record, and a
model that produces a finding stays in every other table. Missing data is never coerced to
zero: a check with an absent input emits nothing. Output is deterministic - findings are
ordered by severity, then ``model_key``, then ``kind``, so no set or dict iteration reaches
the rendered page. ``render_audit_markdown`` returns a markdown table, or an explicit
no-findings line, and never an empty string.
"""

from __future__ import annotations

from dataclasses import dataclass

from .evidence import SPEED_SOURCE_IN_RUN, SPEED_SOURCE_LLAMA_BENCH, EvidenceRecord
from .score import ModelScore

SEVERITIES: tuple[str, ...] = ("high", "medium", "low")
MIN_PLAUSIBLE_TOKENS_PER_TASK = 30.0
TASKS_PER_RUN = 100
SPEED_SOURCE_TOLERANCE = 0.5

IMPOSSIBLE_ELAPSED = "impossible_elapsed_time"
INCOMPLETE_RUN = "incomplete_run"
CONFLICTING_SPEED_SOURCES = "conflicting_speed_sources"
BELOW_CHANCE = "below_chance_performance"

NO_FINDINGS = "No findings: no internally inconsistent measurements detected."

_ELAPSED = "elapsed_seconds"
_DECODE = "decode_tokens_per_second"
_LOOP_RATE = "loop_stop_rate"
_LOOP_COUNTS = "loop_stop_counts"
_HTML_COMPLETE = "app_html_complete_rate"
_FORMAT_COMPLIANCE = "format_compliance"
_QUALITY = "quality"
_SPEED = "speed"
_RESOURCE = "resource"
_RELIABILITY = "reliability"
_PERCENT = 100.0
_SEVERITY_ORDER = {severity: index for index, severity in enumerate(SEVERITIES)}


@dataclass(frozen=True)
class AuditFinding:
    severity: str
    model_key: str
    kind: str
    detail: str


def find_audit_findings(records: list[EvidenceRecord],
                        scores: list[ModelScore]) -> list[AuditFinding]:
    """Return every internal inconsistency, ordered by severity then ``model_key``.

    ``records`` carries the raw measurements, ``scores`` the scored rows (the source of the
    per-category ``correct``/``n``/``num_choices`` used by the below-chance check).
    """
    findings = (_impossible_elapsed(records) + _incomplete_runs(records)
                + _conflicting_speed_sources(records) + _below_chance(scores))
    return sorted(findings, key=_order)


def render_audit_markdown(findings: list[AuditFinding]) -> str:
    """Return a deterministic markdown table of ``findings``, or an explicit empty line.

    The same ordering as ``find_audit_findings`` is applied, so a caller may pass findings
    in any order.
    """
    lines = ["## Audit findings", ""]
    if not findings:
        lines.append(NO_FINDINGS)
        return "\n".join(lines)
    lines.append("| Severity | Model | Kind | Detail |")
    lines.append("|---|---|---|---|")
    for finding in sorted(findings, key=_order):
        lines.append(f"| {_cell(finding.severity)} | {_cell(finding.model_key)} "
                     f"| {_cell(finding.kind)} | {_cell(finding.detail)} |")
    return "\n".join(lines)


def _impossible_elapsed(records: list[EvidenceRecord]) -> list[AuditFinding]:
    """Flag models whose elapsed time cannot have produced plausible output volume."""
    elapsed = _by_metric(records, _RESOURCE, _ELAPSED)
    decode = _by_metric(records, _SPEED, _DECODE)
    findings = []
    for key in sorted(elapsed.keys() & decode.keys()):
        seconds = elapsed[key].value
        rate = decode[key].value
        if seconds is None or rate is None or seconds <= 0 or rate <= 0:
            continue
        per_task = seconds * rate / TASKS_PER_RUN
        if per_task >= MIN_PLAUSIBLE_TOKENS_PER_TASK:
            continue
        findings.append(AuditFinding(
            severity="high", model_key=key, kind=IMPOSSIBLE_ELAPSED,
            detail=_elapsed_detail(seconds, rate, decode[key].notes, per_task)))
    return findings


def _elapsed_detail(seconds: float, rate: float, source: str, per_task: float) -> str:
    return (f"elapsed {seconds:.3f} s at {rate:.2f} tokens/s "
            f"({source or 'source unlabelled'}) implies ~{seconds * rate:.0f} output tokens "
            f"over {TASKS_PER_RUN} tasks = {per_task:.1f} tokens/task, below the "
            f"{MIN_PLAUSIBLE_TOKENS_PER_TASK:.0f} tokens/task plausibility floor; this is a "
            f"heuristic derived from elapsed time x decode rate, not a measurement of emitted "
            f"tokens")


def _incomplete_runs(records: list[EvidenceRecord]) -> list[AuditFinding]:
    """Flag models with recorded failures but no complete 100-task summary."""
    summarised = {record.model_key for record in records if record.axis == _QUALITY}
    failures = _failure_signals(records)
    return [AuditFinding(
        severity="high", model_key=key, kind=INCOMPLETE_RUN,
        detail=f"no complete {TASKS_PER_RUN}-task summary (no scored quality records); "
               f"recorded failures: {', '.join(failures[key])}")
        for key in sorted(failures.keys() - summarised)]


def _failure_signals(records: list[EvidenceRecord]) -> dict[str, list[str]]:
    """Return ``model_key -> sorted failure descriptions`` from the reliability records."""
    signals: dict[str, list[str]] = {}
    for record in sorted(records, key=_record_order):
        if record.value is not None and _records_a_failure(record):
            signals.setdefault(record.model_key, []).append(_failure_text(record))
    return {key: sorted(set(values)) for key, values in signals.items()}


def _records_a_failure(record: EvidenceRecord) -> bool:
    if record.axis != _RELIABILITY:
        return False
    if record.metric in (_FORMAT_COMPLIANCE, _HTML_COMPLETE):
        return record.value < 1
    if record.metric in (_LOOP_RATE, _LOOP_COUNTS):
        return record.value > 0
    return False


def _failure_text(record: EvidenceRecord) -> str:
    if record.metric == _LOOP_COUNTS and record.notes:
        return f"loop-stop counts {record.notes}"
    if record.metric == _LOOP_RATE:
        return f"loop-stop rate {_number(record.value)}"
    return f"{record.metric} {_number(record.value)}"


def _conflicting_speed_sources(records: list[EvidenceRecord]) -> list[AuditFinding]:
    """Flag a model whose two decode-rate sources disagree by more than the tolerance.

    Only fires when a model carries a decode record from **both** known sources (R21); a
    model measured by one source is silent.
    """
    by_model: dict[str, dict[str, EvidenceRecord]] = {}
    for record in sorted(records, key=_record_order):
        if record.axis == _SPEED and record.metric == _DECODE and record.value is not None:
            by_model.setdefault(record.model_key, {}).setdefault(record.notes, record)
    findings = []
    for key in sorted(by_model):
        sources = by_model[key]
        if SPEED_SOURCE_LLAMA_BENCH not in sources or SPEED_SOURCE_IN_RUN not in sources:
            continue
        bench = sources[SPEED_SOURCE_LLAMA_BENCH].value
        in_run = sources[SPEED_SOURCE_IN_RUN].value
        if bench <= 0 or in_run <= 0:
            continue
        gap = _relative_gap(bench, in_run)
        if gap <= SPEED_SOURCE_TOLERANCE:
            continue
        findings.append(AuditFinding(
            severity="high", model_key=key, kind=CONFLICTING_SPEED_SOURCES,
            detail=f"decode {bench:.2f} tokens/s ({SPEED_SOURCE_LLAMA_BENCH}) vs "
                   f"{in_run:.2f} tokens/s ({SPEED_SOURCE_IN_RUN}) differ by "
                   f"{gap * _PERCENT:.0f}%, over the "
                   f"{SPEED_SOURCE_TOLERANCE * _PERCENT:.0f}% tolerance; the speed source "
                   f"chosen for the headline is not trustworthy until the two agree"))
    return findings


def _relative_gap(first: float, second: float) -> float:
    """Return the difference as a fraction of the lower of the two rates."""
    low, high = sorted((first, second))
    return (high - low) / low


def _below_chance(scores: list[ModelScore]) -> list[AuditFinding]:
    """Flag every category whose raw proportion is below its chance baseline."""
    findings = []
    for score in scores:
        for name in sorted(score.categories):
            category = score.categories[name]
            if (category.correct is None or not category.n or category.n <= 0
                    or category.num_choices is None or category.num_choices < 2):
                continue
            proportion = category.correct / category.n
            baseline = 1 / category.num_choices
            if proportion >= baseline:
                continue
            findings.append(AuditFinding(
                severity="medium", model_key=score.model_key, kind=BELOW_CHANCE,
                detail=f"{name} raw {category.correct}/{category.n} = "
                       f"{proportion * _PERCENT:.1f}% is below the "
                       f"{baseline * _PERCENT:.0f}% chance baseline "
                       f"({category.num_choices} choices); worse than guessing, which "
                       f"indicates a model or harness defect rather than a capability result"))
    return findings


def _by_metric(records: list[EvidenceRecord], axis: str, metric: str
               ) -> dict[str, EvidenceRecord]:
    """Return the first record per model for one ``(axis, metric)``, selected by name (R18).

    Records are pre-sorted by a stable key, so the selection does not depend on the caller's
    ordering.
    """
    found: dict[str, EvidenceRecord] = {}
    for record in sorted(records, key=_record_order):
        if record.axis == axis and record.metric == metric and record.value is not None:
            found.setdefault(record.model_key, record)
    return found


def _record_order(record: EvidenceRecord) -> tuple[str, ...]:
    return (record.model_key, record.axis, record.metric, record.source_path,
            record.source_mtime, record.notes)


def _order(finding: AuditFinding) -> tuple[int, str, str, str]:
    return (_SEVERITY_ORDER.get(finding.severity, len(SEVERITIES)), finding.model_key,
            finding.kind, finding.detail)


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def _number(value: float) -> str:
    whole = int(value)
    return str(whole) if value == whole else str(value)
