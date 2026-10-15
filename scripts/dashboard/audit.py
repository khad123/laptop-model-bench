"""Audit of internally inconsistent measurements: reports, never discards (spec 6.4).

``find_audit_findings`` reads the flat evidence stream and the scored rows, and emits an
``AuditFinding`` for every measurement that cannot be trusted. Five defect categories:

* ``impossible_elapsed_time`` (high) - the recorded ``elapsed_seconds`` implies too little
  generated work at the recorded decode rate. Total output tokens are not in the evidence
  store, so the quantity is **derived** as ``elapsed_seconds x decode_tokens_per_second``
  over a 100-task run. That is a heuristic over two rates, not a measurement of emitted
  tokens, and each finding says so and carries the raw numbers. It fires below
  ``MIN_PLAUSIBLE_TOKENS_PER_TASK``, which already carries spec 6.4's factor-of-2
  parallelism allowance: the floor is deliberately extreme, and the nearest unfired model
  sits more than twice above it. For most models the decode rate is ``llama-bench`` while
  the elapsed time comes from the Standard-100 run; the bias is safe (a dedicated maximum
  decode rate over a wall clock that includes prefill and harness time only over-states the
  implied volume, so it can under-fire but never over-fire) and, per R7, the elapsed
  artifact's path is named whenever the two sources differ.
* ``incomplete_run`` (high) - a model with recorded failures and no complete 100-task
  summary (no quality-axis record at all). Such a model is classified, not omitted.
* ``conflicting_speed_sources`` (high) - one model with decode rates from both
  ``llama-bench`` and the in-run panel, differing by more than ``SPEED_SOURCE_TOLERANCE``.
  A speed record's ``notes`` field is its source label (R20). No model in the current store
  has both sources, so this guard emits **no** finding on today's data (R21): a fabricated
  finding is worse than a silent one.
* ``invalid_under_settings`` (medium) - a category whose raw proportion is below
  ``1/num_choices``. Spec 6.4 is explicit that Jamba-Reasoning-3B and LFM2.5-1.2B-Thinking
  must **not** be classified as broken models: both are probable configuration or build
  failures. The finding therefore says the measurement is invalid under the settings used,
  and records the settings the store does carry - ``protocol``, ``protocol_version`` and the
  source artifact path - naming temperature, thread count and build as unknown, because the
  store does not hold them and they must not be invented. When a family's likely cause is
  known, ``_CANDIDATE_FAMILIES`` appends it, so the Pass B re-test is a controlled change.
* ``comparable_group_conflict`` (high) - a ``(model, axis, metric)`` carrying records from
  more than one ``comparable_group``. Spec 6.1 aggregates only within a group, and
  ``score._sole_record`` therefore selects neither, so this finding is what keeps the
  resulting gap from being silent. It is inert on today's store and becomes live when
  spec 12.3's ``evalplus`` and ``evalplus-164`` records coexist.

and one reassurance category:

* ``candidate_cleared`` (low) - a spec 6.4 candidate that was examined and produced no defect
  finding. Silence is indistinguishable from never having looked, which is why each candidate
  that was examined and did not fire carries the evidence that cleared it. These render under
  their own "Examined and cleared" heading, never in the findings table: they are
  reassurance, not defects.

Missing data is never coerced to zero: a check with an absent input emits nothing. A zero or
negative ``elapsed_seconds`` is also treated as absent - zero most likely means "not
recorded", and inventing the strongest possible impossibility finding from a placeholder
would be exactly the fabrication the audit exists to prevent.

The auditor only ever adds findings. It never deletes, corrects or excludes a record, and a
model that produces a finding stays in every other table. Output is deterministic - findings
are ordered by severity, then ``model_key``, then ``kind``, so no set or dict iteration
reaches the rendered page. ``render_audit_markdown`` returns the findings table plus an
"Examined and cleared" subsection, or an explicit no-findings line, and never an empty
string.
"""

from __future__ import annotations

from dataclasses import dataclass

from .evidence import (SPEED_SOURCE_IN_RUN, SPEED_SOURCE_LLAMA_BENCH, UNKNOWN_SOURCE,
                       EvidenceRecord)
from .score import ModelScore

SEVERITIES: tuple[str, ...] = ("high", "medium", "low")
MIN_PLAUSIBLE_TOKENS_PER_TASK = 30.0
TASKS_PER_RUN = 100
SPEED_SOURCE_TOLERANCE = 0.5

IMPOSSIBLE_ELAPSED = "impossible_elapsed_time"
INCOMPLETE_RUN = "incomplete_run"
CONFLICTING_SPEED_SOURCES = "conflicting_speed_sources"
INVALID_UNDER_SETTINGS = "invalid_under_settings"
COMPARABLE_GROUP_CONFLICT = "comparable_group_conflict"
CANDIDATE_CLEARED = "candidate_cleared"

NO_FINDINGS = "No findings: no internally inconsistent measurements detected."
CLEARED_HEADING = "### Examined and cleared"

_ELAPSED = "elapsed_seconds"
_DECODE = "decode_tokens_per_second"
_LOOP_RATE = "loop_stop_rate"
_LOOP_COUNTS = "loop_stop_counts"
_HTML_COMPLETE = "app_html_complete_rate"
_FORMAT_COMPLIANCE = "format_compliance"
_GENERATION_ERROR = "generation_error"
_QUALITY = "quality"
_SPEED = "speed"
_RESOURCE = "resource"
_RELIABILITY = "reliability"
_PERCENT = 100.0
_MASS_FAILURE_FRACTION = 0.5
_SEVERITY_ORDER = {severity: index for index, severity in enumerate(SEVERITIES)}


@dataclass(frozen=True)
class AuditFinding:
    severity: str
    model_key: str
    kind: str
    detail: str


@dataclass(frozen=True)
class _CandidateFamily:
    """One model family named by hand in spec 6.4.

    ``family`` is matched as a substring of ``model_key``; ``question`` is the spec's own
    reason for looking; ``hypothesis`` is the known likely cause, empty when none is
    established. Keeping the model-specific knowledge in this one table keeps it out of the
    checks.
    """

    family: str
    question: str
    hypothesis: str = ""


_CANDIDATE_FAMILIES: tuple[_CandidateFamily, ...] = (
    _CandidateFamily(
        family="neohorse",
        question="100 Standard-100 tasks in 335 s while MiniCPM5-2B took 1331 s and Nanbeige "
                 "4889 s - inconsistent with its reported 4.25 tokens/s"),
    _CandidateFamily(
        family="nanbeige",
        question="rank 1 on quality at 3.3 tokens/s - confirm the throughput figure is not an "
                 "artifact of load failures"),
    _CandidateFamily(
        family="ministral",
        question="14 task failures and a log ending 'Received second interrupt, terminating "
                 "immediately' - classify as incomplete, not scored"),
    _CandidateFamily(
        family="jamba",
        question="7% overall - do not classify as a broken model",
        hypothesis="mainline support is recent: vLLM needs --mamba-ssm-cache-dtype float32 "
                   "plus a reasoning parser, so a build or flag problem is the likely cause"),
    _CandidateFamily(
        family="lfm2.5",
        question="5% overall - do not classify as a broken model",
        hypothesis="Liquid's llama.cpp guidance requires temp 0.1, top_k 50 and "
                   "repetition_penalty 1.05; these runs used temperature 0 with no repetition "
                   "penalty, under which the model loops by design"),
)


def find_audit_findings(records: list[EvidenceRecord],
                        scores: list[ModelScore]) -> list[AuditFinding]:
    """Return every finding for ``records``/``scores``, ordered by severity then ``model_key``.

    ``records`` carries the raw measurements and their provenance; ``scores`` supplies the
    evaluated universe and the scored rows used to decide whether a spec 6.4 candidate was
    examined at all.
    """
    findings = (_impossible_elapsed(records) + _incomplete_runs(records)
                + _conflicting_speed_sources(records) + _invalid_under_settings(records)
                + _comparable_group_conflicts(records))
    findings += _cleared_candidates(records, scores, findings)
    return sorted(findings, key=_order)


def render_audit_markdown(findings: list[AuditFinding]) -> str:
    """Return a deterministic markdown report: the findings table, then the cleared section.

    ``candidate_cleared`` entries are reassurance rather than defects, so they are listed
    under their own heading instead of in the findings table, and an audited-clean store
    still starts with the explicit no-findings line. The same ordering as
    ``find_audit_findings`` is applied, so a caller may pass findings in any order.
    """
    defects = [finding for finding in findings if finding.kind != CANDIDATE_CLEARED]
    cleared = [finding for finding in findings if finding.kind == CANDIDATE_CLEARED]
    lines = ["## Audit findings", ""]
    if defects:
        lines.append("| Severity | Model | Kind | Detail |")
        lines.append("|---|---|---|---|")
        for finding in sorted(defects, key=_order):
            lines.append(f"| {_cell(finding.severity)} | {_cell(finding.model_key)} "
                         f"| {_cell(finding.kind)} | {_cell(finding.detail)} |")
    else:
        lines.append(NO_FINDINGS)
    if cleared:
        lines.append("")
        lines.append(CLEARED_HEADING)
        lines.append("")
        for finding in sorted(cleared, key=_order):
            lines.append(f"- **{_cell(finding.model_key)}** - {_cell(finding.detail)}")
    return "\n".join(lines)


def _impossible_elapsed(records: list[EvidenceRecord]) -> list[AuditFinding]:
    """Flag models whose elapsed time cannot have produced plausible output volume."""
    elapsed = _by_metric(records, _RESOURCE, _ELAPSED)
    decode = _by_metric(records, _SPEED, _DECODE)
    findings = []
    for key in sorted(elapsed.keys() & decode.keys()):
        per_task = _per_task(elapsed[key], decode[key])
        if per_task is None or per_task >= MIN_PLAUSIBLE_TOKENS_PER_TASK:
            continue
        findings.append(AuditFinding(
            severity="high", model_key=key, kind=IMPOSSIBLE_ELAPSED,
            detail=_elapsed_detail(elapsed[key], decode[key], per_task)))
    return findings


def _elapsed_detail(elapsed_record: EvidenceRecord, decode_record: EvidenceRecord,
                    per_task: float) -> str:
    seconds, rate = elapsed_record.value, decode_record.value
    return (f"elapsed {seconds:.3f} s at {rate:.2f} tokens/s "
            f"({decode_record.notes or UNKNOWN_SOURCE})"
            f"{_elapsed_provenance(elapsed_record, decode_record)} implies "
            f"~{seconds * rate:.0f} output tokens over {TASKS_PER_RUN} tasks = "
            f"{per_task:.1f} tokens/task, below the {MIN_PLAUSIBLE_TOKENS_PER_TASK:.0f} "
            f"tokens/task plausibility floor; this is a heuristic derived from elapsed time x "
            f"decode rate, not a measurement of emitted tokens")


def _elapsed_provenance(elapsed_record: EvidenceRecord, decode_record: EvidenceRecord) -> str:
    """Name the elapsed artifact when it is not the decode artifact (R7)."""
    if elapsed_record.source_path == decode_record.source_path:
        return ""
    return f"; elapsed time from {elapsed_record.source_path}"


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
        bench = _positive_value(sources[SPEED_SOURCE_LLAMA_BENCH])
        in_run = _positive_value(sources[SPEED_SOURCE_IN_RUN])
        if bench is None or in_run is None:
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


def _comparable_group_conflicts(records: list[EvidenceRecord]) -> list[AuditFinding]:
    """Flag a ``(model, axis, metric)`` carrying records from more than one comparable group.

    Spec 6.1 aggregates records only when their ``comparable_group`` matches, and
    ``score._sole_record`` therefore refuses to select one - so without this finding the
    skipped value would be a silent gap. The finding names both groups and the protocol
    versions, so an incompatible-protocol overlap (for example spec 12.3's ``evalplus`` vs
    ``evalplus-164``) is reported rather than resolved by sort order.
    """
    grouped: dict[tuple[str, str, str], dict[str, set[str]]] = {}
    order: list[tuple[str, str, str]] = []
    for record in sorted(records, key=_record_order):
        key = (record.model_key, record.axis, record.metric)
        if key not in grouped:
            grouped[key] = {}
            order.append(key)
        grouped[key].setdefault(record.comparable_group, set()).add(record.protocol_version)
    findings = []
    for key in order:
        groups = grouped[key]
        if len(groups) < 2:
            continue
        model_key, axis, metric = key
        described = "; ".join(
            f"{group} (protocol_version {', '.join(sorted(versions))})"
            for group, versions in sorted(groups.items()))
        findings.append(AuditFinding(
            severity="high", model_key=model_key, kind=COMPARABLE_GROUP_CONFLICT,
            detail=f"{axis}/{metric} carries {len(groups)} comparable groups: {described}. "
                   f"Spec 6.1 forbids aggregating across comparable groups, so no value is "
                   f"selected for this metric and it is shown as missing rather than silently "
                   f"taking one group by sort order"))
    return findings


def _invalid_under_settings(records: list[EvidenceRecord]) -> list[AuditFinding]:
    """Flag every category whose raw proportion is below its chance baseline.

    The finding reports a measurement that is invalid under the settings used; spec 6.4
    forbids reading it as evidence that the model is broken.
    """
    findings = []
    for record in sorted(records, key=_record_order):
        if record.axis != _QUALITY:
            continue
        if (record.correct is None or record.n is None or record.n <= 0
                or record.num_choices is None or record.num_choices < 2):
            continue
        proportion = record.correct / record.n
        baseline = 1 / record.num_choices
        if proportion >= baseline:
            continue
        findings.append(AuditFinding(
            severity="medium", model_key=record.model_key, kind=INVALID_UNDER_SETTINGS,
            detail=_settings_detail(record, proportion, baseline)))
    return findings


def _settings_detail(record: EvidenceRecord, proportion: float, baseline: float) -> str:
    family = _candidate_family(record.model_key)
    hypothesis = ""
    if family is not None and family.hypothesis:
        hypothesis = (f" Known cause for this family: {family.hypothesis}, so the re-test can "
                      f"be a controlled change.")
    return (f"{record.metric} raw {record.correct}/{record.n} = "
            f"{proportion * _PERCENT:.1f}% is below the {baseline * _PERCENT:.0f}% chance "
            f"baseline ({record.num_choices} choices); the measurement is invalid under the "
            f"settings used, not evidence of a broken model. Settings recorded: "
            f"protocol={record.protocol}, protocol_version={record.protocol_version}, "
            f"source={record.source_path}; temperature, thread count and build are not in the "
            f"evidence store and remain unknown.{hypothesis}")


def _cleared_candidates(records: list[EvidenceRecord], scores: list[ModelScore],
                        findings: list[AuditFinding]) -> list[AuditFinding]:
    """Return a low-severity reassurance entry per examined spec 6.4 candidate that did not fire.

    A candidate counts as examined when it was scored (so every auditable check had an input)
    and its throughput question is answerable. A candidate that fired, or that legitimately
    has no data, is left alone rather than claimed as cleared.
    """
    fired = {finding.model_key for finding in findings}
    elapsed = _by_metric(records, _RESOURCE, _ELAPSED)
    decode = _by_metric(records, _SPEED, _DECODE)
    compliance = _by_metric(records, _RELIABILITY, _FORMAT_COMPLIANCE)
    throughput = {}
    for key in sorted(elapsed.keys() & decode.keys()):
        per_task = _per_task(elapsed[key], decode[key])
        if per_task is not None:
            throughput[key] = per_task
    cleared = []
    for score in sorted(scores, key=lambda item: item.model_key):
        family = _candidate_family(score.model_key)
        if (family is None or score.model_key in fired or score.quality_index is None
                or score.model_key not in throughput):
            continue
        peers = [value for key, value in throughput.items() if key != score.model_key]
        cleared.append(AuditFinding(
            severity="low", model_key=score.model_key, kind=CANDIDATE_CLEARED,
            detail=_cleared_detail(family, throughput[score.model_key], peers,
                                   elapsed[score.model_key], decode[score.model_key],
                                   compliance.get(score.model_key))))
    return cleared


def _cleared_detail(family: _CandidateFamily, per_task: float, peers: list[float],
                    elapsed_record: EvidenceRecord, decode_record: EvidenceRecord,
                    compliance_record: EvidenceRecord | None) -> str:
    within = sum(1 for peer in peers if 0.5 * per_task <= peer <= 1.5 * per_task)
    parts = [
        f"spec 6.4 asked: {family.question}",
        f"examined and cleared: implied throughput {per_task:.1f} tokens/task over "
        f"{TASKS_PER_RUN} tasks, with {within} of {len(peers)} other measured models within "
        f"50% of it",
        f"decode {decode_record.value:.2f} tokens/s ({decode_record.notes or UNKNOWN_SOURCE})"
        f"{_elapsed_provenance(elapsed_record, decode_record)}",
        _compliance_clause(compliance_record),
    ]
    return "; ".join(part for part in parts if part) + "."


def _compliance_clause(record: EvidenceRecord | None) -> str:
    if record is None or record.value is None:
        return ""
    notes = f" ({record.notes})" if record.notes else ""
    verdict = ""
    errors = _generation_errors(record.notes)
    if errors is not None and errors < _MASS_FAILURE_FRACTION * TASKS_PER_RUN:
        verdict = ", so the throughput was not measured over mass load failures"
    return f"format compliance {record.value}{notes}{verdict}"


def _generation_errors(notes: str) -> int | None:
    for part in notes.split(","):
        name, _, value = part.strip().partition("=")
        if name == _GENERATION_ERROR:
            try:
                return int(value)
            except ValueError:
                return None
    return None


def _candidate_family(model_key: str) -> _CandidateFamily | None:
    matches = [family for family in _CANDIDATE_FAMILIES if family.family in model_key]
    if not matches:
        return None
    return max(matches, key=lambda family: (len(family.family), family.family))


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


def _per_task(elapsed_record: EvidenceRecord | None,
              decode_record: EvidenceRecord | None) -> float | None:
    """Return the derived tokens per task, or None when an input is absent or non-positive."""
    if elapsed_record is None or decode_record is None:
        return None
    seconds = _positive_value(elapsed_record)
    rate = _positive_value(decode_record)
    if seconds is None or rate is None:
        return None
    return seconds * rate / TASKS_PER_RUN


def _positive_value(record: EvidenceRecord) -> float | None:
    """Return the record's value when it is present and positive, else None."""
    if record.value is None or record.value <= 0:
        return None
    return record.value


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
