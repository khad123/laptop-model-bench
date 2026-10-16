"""Flat, provenance-carrying evidence records read from existing result artifacts.

Model identity is resolved from the on-disk artifact, not from run id strings. Each
Standard-100 per-model directory holds a ``model.json`` whose ``model_file`` is the real
GGUF file name, so Standard-100, the app batch and the Hugging Face cache all key on the
same plain file name. ``installed``/``model_path`` come from ``cache_paths[model_file]``.
When ``model.json`` is missing or unreadable the loader falls back to the on-disk
basename, then the recorded file name and alias, and conservatively reports
``installed=False`` with the reason in ``notes`` rather than guessing.

The speed and reliability loaders take the project root -- the directory containing
``results/`` -- and locate their artifacts under it, so ``build_evidence_store`` can drive
all three from one argument.
"""

from __future__ import annotations

import csv
import datetime
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any


_CATEGORY_COUNTS: dict[str, int] = {
    "evalplus": 30,
    "gsm8k": 25,
    "arc_challenge": 20,
    "hellaswag": 15,
    "practical": 10,
}

CANONICAL_CATEGORIES: dict[str, str] = {name: name for name in _CATEGORY_COUNTS}

_BENCHMARK = "standard-100-v1"
_OVERALL_METRIC = "quality_index_overall"
SPEED_SOURCE_LLAMA_BENCH = "llama-bench"
SPEED_SOURCE_IN_RUN = "standard-100-in-run"
#: The second measurement protocol's source label (R20). It is deliberately **not** the bare
#: ``llama-bench`` label: the clean baseline and the legacy quick-screen are both llama-bench
#: runs, but they are different protocols taken under different conditions, and the
#: provenance table must not present one as the other.
SPEED_SOURCE_CLEAN_BASELINE = "llama-bench clean-baseline"
#: The single name for a measurement whose source label is absent. Settles the three
#: spellings ("source unknown", "source unlabelled", "unlabelled") on one term used by the
#: Pareto view, the recommendation strip and the auditor.
UNKNOWN_SOURCE = "source unknown"

_PREFILL = "prefill_tokens_per_second"
_DECODE = "decode_tokens_per_second"
_LLAMA_BENCH_GROUP = "llama-bench-20261004"
_RESULTS = "results"
_QUICK_SCREEN = "external-four-suite/quick-screen-20261004"
_FOUR_SUITE = "external-four-suite"
_V11_LEADERBOARD = "v11/leaderboard.json"
_PHASE9 = "phase9-consolidated.json"
_EVALPLUS_164_GLOB = "evalplus-164-*"
_SUBSET_RESULT_GLOB = "*/evalplus/generated/humaneval/*.subset_eval_results.json"
_STANDARD100_RUN = "standard-100-v1/all-models-20261005"
_APP_BATCH_RUN = "local-app-benchmark-python-batch-20261006T045250"
_APP_BATCH_SUMMARY = f"{_APP_BATCH_RUN}/batch-summary.json"
_APP_BATCH_VERSION = "20261006T045250"
_APP_PROTOCOL = "app-generation"

#: The clean-baseline protocol (R48's follow-up). Its artifact lives beside the Standard-100
#: one, carries its own ``comparable_group`` and is never merged with Standard-100.
CLEAN_BASELINE = "clean-baseline"
CLEAN_BASELINE_VERSION = "clean-baseline-20261015"
#: A repeat run of the same committed runner is written beside the primary artifact as
#: ``<protocol dir>/repeat-<date>/``; the prefix is the convention that finds it.
CLEAN_BASELINE_REPEAT_PREFIX = "repeat-"
_CLEAN_RUN = f"{CLEAN_BASELINE_VERSION}/run.json"
_CLEAN_MEASUREMENTS = f"{CLEAN_BASELINE_VERSION}/measurements.json"
_CLEAN_DEFAULT_FROZEN_THREADS = 4
#: ``(store metric, artifact key, unit)`` for this protocol's resource records. The store
#: metric names are the corrected fit criterion's own inputs plus the swap-out figure, and
#: the artifact keys are the sampled MiB figures; a key absent from a run means **no record**
#: for it (R10), never a zero.
CLEAN_RESOURCE_METRICS: tuple[tuple[str, str, str], ...] = (
    ("peak_rss_gib", "peak_rss_mib", "GiB"),
    ("swap_in_gib", "swap_in_mib", "GiB"),
    ("swap_out_gib", "swap_out_mib", "GiB"),
    ("available_ram_gib", "available_min_mib", "GiB"),
)
CLEAN_SPEED_METRICS: tuple[tuple[str, str, str], ...] = (
    ("prefill_tokens_per_second", "prefill_tokens_per_second", "tokens/s"),
    ("decode_tokens_per_second", "decode_tokens_per_second", "tokens/s"),
)
_MIB_PER_GIB = 1024.0

_FOUR_CHOICE = frozenset({"arc_challenge", "hellaswag"})
_UNUSABLE = re.compile(r"[^a-z0-9._-]")
_FALLBACK_NOTE = "model.json unavailable; installed unresolved"


@dataclass(frozen=True)
class EvidenceRecord:
    model_key: str
    model_label: str
    model_file: str
    model_path: str | None
    axis: str
    metric: str
    value: float | None
    unit: str
    correct: int | None
    n: int | None
    num_choices: int | None
    protocol: str
    protocol_version: str
    comparable_group: str
    source_path: str
    source_mtime: str
    installed: bool
    notes: str = ""


@dataclass(frozen=True)
class TruncationStat:
    """One model's spec 12.5 inferred truncation share, carried beside the evidence store.

    ``rate`` is the fraction of the run's 100 tasks truncated, ``n`` the task count and
    ``notes`` the inference basis plus the source artifact, so the figure stays traceable
    without inflating the provenance table with a derived (not measured) row.
    """

    rate: float
    n: int
    notes: str


@dataclass(frozen=True)
class HistoricalGroup:
    """One label-only score system shown separately, never merged (spec 13, spec 12.3).

    ``entries`` is ``(model_label, value)`` pairs, each value a percentage; ``disagreement``
    states, on the page, why the group is not comparable with Standard-100. Nothing here
    enters :func:`build_evidence_store`, so the store's record count and every rendered
    Standard-100 number are unaffected.
    """

    label: str
    protocol: str
    disagreement: str
    entries: tuple[tuple[str, float], ...]


@dataclass(frozen=True)
class CleanBaselineMeasurement:
    """One ``(model, threads)`` run of the clean-baseline protocol.

    ``present`` names the store metrics whose artifact key the run actually carries, which is
    what makes emission key-present-only: a key absent from the artifact yields no record at
    all, while a key present with a null or unparseable value yields a record whose value is
    ``None`` (R10). The values are already converted to the store's units (GiB, tokens/s).
    """

    model_key: str
    model_file: str
    threads: int
    status: str
    present: frozenset[str]
    peak_rss_gib: float | None
    swap_out_gib: float | None
    swap_in_gib: float | None
    available_ram_gib: float | None
    prefill_tokens_per_second: float | None
    decode_tokens_per_second: float | None

    def swap_in_share(self) -> float | None:
        """Return swap-in as a fraction of peak RSS, or ``None`` when it is undefined.

        This is the corrected fit criterion's second limb (R48). It is ``None`` - never zero
        and never a division by zero - when either figure is missing or peak RSS is zero.
        """
        if self.swap_in_gib is None or self.peak_rss_gib is None or self.peak_rss_gib <= 0:
            return None
        return self.swap_in_gib / self.peak_rss_gib


@dataclass(frozen=True)
class CleanBaselineModel:
    """One model measured by the clean-baseline protocol, with every one of its runs."""

    model_key: str
    model_file: str
    sha256: str
    size_gib: float | None
    measurements: tuple[CleanBaselineMeasurement, ...]

    def frozen(self, threads: int) -> CleanBaselineMeasurement | None:
        """Return the run taken at ``threads``, selected by its recorded thread count.

        Selection is by the recorded value rather than by position, so a reordered artifact
        cannot silently change which run the store treats as the project's frozen profile.
        """
        return next((item for item in self.measurements if item.threads == threads), None)


@dataclass(frozen=True)
class CleanBaseline:
    """The whole clean-baseline artifact: provenance, settings and every measured run.

    ``comparable_group`` is this protocol's identity, distinct from ``standard-100-v1``, and
    nothing here is ever merged with the Standard-100 records. The page renders this protocol
    beside Standard-100 rather than inside it. ``label`` names the artifact directory, so the
    primary run and each repeat are distinguishable in the rendered output.
    """

    label: str
    protocol: str
    protocol_version: str
    comparable_group: str
    measured_at: str
    build: str
    binary: str
    settings: tuple[tuple[str, str], ...]
    frozen_threads: int
    threads: tuple[int, ...]
    contention_floor_gib: float | None
    contended: bool
    models: tuple[CleanBaselineModel, ...]
    source_path: str
    source_mtime: str

    def measurement_count(self) -> int:
        return sum(len(model.measurements) for model in self.models)


def model_key_from_file(model_file: str) -> str:
    """Return the stable lowercase join key for a GGUF file name.

    This is not a general id normalizer: it only unifies file names. A caller holding a
    composite run id or alias must resolve the real file name first (the Standard-100
    loader does so via the sibling ``model.json``).
    """
    name = model_file.lower()
    if name.endswith(".gguf"):
        name = name[: -len(".gguf")]
    return _UNUSABLE.sub("_", name)


def load_standard100(root: Path, cache_paths: dict[str, str]) -> list[EvidenceRecord]:
    """Return the quality and resource records for a Standard-100 run.

    ``root`` is either a ``summary.json`` file or a directory containing one. An absent
    or unreadable summary yields ``[]`` rather than raising.
    """
    path = Path(root)
    if path.is_dir():
        path = path / "summary.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    source_path = str(path)
    source_mtime = _source_mtime(path)
    bare = not data.get("model_summaries")
    records: list[EvidenceRecord] = []
    for run in data.get("model_summaries") or [data]:
        run = {**run, "smoke": run.get("smoke", data.get("smoke"))}
        if not _is_valid_run(run):
            continue
        identity, fallback_note = _identity(run, path.parent, bare, cache_paths,
                                            source_path, source_mtime)
        records.extend(_quality_records(run, identity, fallback_note))
        records.extend(_telemetry_records(run, identity, fallback_note))
    return records


def load_speed(root: Path, cache_paths: dict[str, str]) -> list[EvidenceRecord]:
    """Return one speed record per available metric for every measured model.

    ``root`` is the project root -- the directory containing ``results/``. llama-bench CSV
    output under ``results/external-four-suite/quick-screen-20261004`` is preferred; a model
    without it falls back to the Standard-100 in-run averages. Every record's ``notes`` is
    exactly its source label and ``metric`` is one of ``prefill_tokens_per_second`` /
    ``decode_tokens_per_second`` regardless of source, so a consumer picks the source by
    reading ``notes``. A model with neither source is not dropped from the store: its
    quality and resource records keep it in the Pareto universe.
    """
    results = Path(root) / _RESULTS
    bench = _llama_bench_speeds(results, cache_paths)
    in_run = _standard100_speeds(results, cache_paths)
    records: list[EvidenceRecord] = []
    for key in sorted(set(bench) | set(in_run)):
        source = bench.get(key) or in_run.get(key) or {}
        for metric in (_PREFILL, _DECODE):
            if metric in source:
                records.append(source[metric])
    return records


def load_reliability(root: Path, cache_paths: dict[str, str]) -> list[EvidenceRecord]:
    """Return reliability records for both source protocols, never blended.

    ``root`` is the project root. The app-generation panel contributes ``loop_stop_rate``,
    ``loop_stop_counts`` and ``app_html_complete_rate`` (a completion rate, kept separate
    from the unusable flag). A run is keyed on ``model_id``, falling back to the real file
    name recorded in ``model``, and the universe is the batch's declared ``models`` list, so
    a model with no runs yields ``value=None`` rather than dividing by zero.
    The Standard-100 panel contributes ``format_compliance`` -- the fraction of all 100
    tasks whose ``parsed_answer`` is present -- carrying the per-``failure_type`` counts in
    ``notes``. Compliance is deliberately read from the task list, not from the scored
    subset the quality records use, because unparseable tasks are absent from that subset.
    """
    results = Path(root) / _RESULTS
    records = _app_generation_reliability(results, cache_paths)
    records.extend(_standard100_reliability(results, cache_paths))
    return records


def _app_generation_reliability(results: Path, cache_paths: dict[str, str]
                                ) -> list[EvidenceRecord]:
    path = results / _APP_BATCH_SUMMARY
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    source_path = str(path)
    source_mtime = _source_mtime(path)
    runs: dict[str, list[dict[str, Any]]] = {}
    for run in data.get("runs") or []:
        runs.setdefault(_app_batch_key(run), []).append(run)
    universe = _app_batch_universe(data.get("models") or [], runs)
    records: list[EvidenceRecord] = []
    for key in sorted(universe):
        group = runs.get(key, [])
        total = len(group)
        stops = sum(entry.get("status") == "loop-stopped" for entry in group)
        complete = sum(_html_complete(entry.get("html_status")) for entry in group)
        identity = _batch_identity(key, universe[key], cache_paths, source_path, source_mtime)
        if total:
            records.append(_reliability_record(identity, "loop_stop_rate",
                                               round(stops / total, 4), "fraction", total, None))
            records.append(_reliability_record(
                identity, "app_html_complete_rate", round(complete / total, 4), "fraction",
                total, None,
                f"inferred from html_status; {complete} of {total} runs have a complete html copy"))
        else:
            records.append(_reliability_record(identity, "loop_stop_rate",
                                               None, "fraction", 0, None))
            records.append(_reliability_record(identity, "app_html_complete_rate", None,
                                               "fraction", 0, None,
                                               "inferred from html_status; no runs recorded"))
        records.append(_reliability_record(identity, "loop_stop_counts",
                                           float(stops) if total else None, "count", total,
                                           None, f"{stops} of {total}"))
    return records


def _standard100_reliability(results: Path, cache_paths: dict[str, str]
                             ) -> list[EvidenceRecord]:
    records: list[EvidenceRecord] = []
    runs, _ = _standard100_runs(results, cache_paths)
    for run, identity in runs:
        tasks = run.get("tasks", [])
        total = len(tasks)
        parseable = sum(item.get("parsed_answer") is not None for item in tasks)
        records.append(_reliability_record(
            identity, "format_compliance",
            round(parseable / total, 4) if total else None, "fraction", total, None,
            _failure_counts(tasks)))
    return records


def load_truncation(root: Path) -> dict[str, TruncationStat]:
    """Return spec 12.5's inferred truncation share per model, keyed by ``model_key``.

    Truncation is a derived inference over one run's own ``tasks`` and ``settings``
    (category output caps and the per-task timeout), not a stored measurement, so it is
    carried beside the evidence store rather than as another record: the store stays one
    record per (model, benchmark, protocol, run date) and the provenance count is unchanged.
    The notes name the source artifact so the figure is still traceable. A model with no
    valid Standard-100 run is absent from the result, never given a zero.
    """
    results = Path(root) / _RESULTS
    runs, settings = _standard100_runs(results, {})
    stats: dict[str, TruncationStat] = {}
    for run, identity in runs:
        tasks = run.get("tasks", [])
        total = len(tasks)
        if not total:
            continue
        count = _truncation_count(tasks, settings)
        stats.setdefault(identity["model_key"], TruncationStat(
            rate=round(count / total, 4), n=total,
            notes=_truncation_notes(count, total, settings, identity["source_path"])))
    return stats


def _truncation_count(tasks: list[Any], settings: dict[str, Any]) -> int:
    """Count spec 12.5's truncations: output-token cap hit or the per-task timeout reached.

    The cap is the category's ``output_token_caps`` entry from the run's settings; the
    timeout is the run's ``task_timeout_seconds``. Both are read from the artifact, never
    guessed, and a task missing either input is not counted.
    """
    caps = settings.get("output_token_caps")
    caps = caps if isinstance(caps, dict) else {}
    timeout = settings.get("task_timeout_seconds")
    count = 0
    for task in tasks:
        cap = caps.get(task.get("category")) if isinstance(task, dict) else None
        completion = task.get("completion_tokens") if isinstance(task, dict) else None
        if isinstance(cap, int) and isinstance(completion, int) and completion == cap:
            count += 1
            continue
        elapsed = task.get("elapsed_seconds") if isinstance(task, dict) else None
        if (isinstance(timeout, (int, float)) and not isinstance(timeout, bool)
                and isinstance(elapsed, (int, float)) and not isinstance(elapsed, bool)
                and elapsed >= timeout):
            count += 1
    return count


def _truncation_notes(count: int, total: int, settings: dict[str, Any], source_path: str) -> str:
    timeout = settings.get("task_timeout_seconds")
    basis = "completion_tokens == the category cap"
    if isinstance(timeout, (int, float)) and not isinstance(timeout, bool):
        basis += f" or elapsed >= the {timeout:g}s task timeout"
    return (f"inferred, not measured: {count} of {total} tasks hit {basis} (spec 12.5); "
            f"source {source_path}")


def build_evidence_store(root: Path, cache_paths: dict[str, str]) -> list[EvidenceRecord]:
    """Return the whole evidence stream, ordered by ``(model_key, axis, metric)``.

    The clean baseline (R48's follow-up) is the second measurement protocol. Its records
    carry their own ``comparable_group``, so a metric that both protocols report for the same
    model is reported by ``audit`` as a cross-group conflict and refused by
    ``score._sole_record`` rather than aggregated - spec 6.1's guard, deliberately not
    defeated here.
    """
    root = Path(root)
    records = (load_standard100(root / _RESULTS / _STANDARD100_RUN, cache_paths)
               + load_speed(root, cache_paths)
               + load_reliability(root, cache_paths)
               + load_clean_baseline(root, cache_paths))
    return sorted(records, key=lambda record: (record.model_key, record.axis, record.metric))


def load_clean_baseline(root: Path, cache_paths: dict[str, str]) -> list[EvidenceRecord]:
    """Return the clean-baseline protocol's resource and speed records.

    ``root`` is the project root. Only the run taken at the artifact's recorded
    ``frozen_threads`` (4, the project's frozen profile) contributes records: the alternate
    thread count is a within-protocol comparison and is rendered from the artifact itself,
    because two same-``comparable_group`` records for one ``(model, metric)`` would leave
    ``score._sole_record`` picking positionally - exactly the selection mode R18 forbids.

    Records are emitted **key-present-only**: a metric whose artifact key is absent yields no
    record, so the fit verdict for a run that did not sample swap-in stays indeterminate
    rather than becoming a zero. An absent or unreadable artifact yields ``[]``.
    """
    clean = load_clean_baseline_artifact(root)
    if clean is None:
        return []
    records: list[EvidenceRecord] = []
    for model in clean.models:
        run = model.frozen(clean.frozen_threads)
        if run is None:
            continue
        identity = {
            "model_key": model.model_key,
            "model_label": model.model_file,
            "model_file": model.model_file,
            "model_path": cache_paths.get(model.model_file),
            "protocol": clean.protocol,
            "protocol_version": clean.protocol_version,
            "comparable_group": clean.comparable_group,
            "source_path": clean.source_path,
            "source_mtime": clean.source_mtime,
            "installed": model.model_file in cache_paths,
        }
        for metric, _, unit in CLEAN_RESOURCE_METRICS:
            if metric not in run.present:
                continue
            records.append(EvidenceRecord(
                **identity, axis="resource", metric=metric, value=_clean_value(run, metric),
                unit=unit, correct=None, n=None, num_choices=None,
                notes=f"threads={run.threads}"))
        for metric, _, unit in CLEAN_SPEED_METRICS:
            if metric not in run.present:
                continue
            records.append(EvidenceRecord(
                **identity, axis="speed", metric=metric, value=_clean_value(run, metric),
                unit=unit, correct=None, n=None, num_choices=None,
                notes=SPEED_SOURCE_CLEAN_BASELINE))
    return records


def clean_baseline_dir(root: Path) -> Path:
    """Return the directory holding this protocol's primary artifact."""
    return Path(root) / _RESULTS / CLEAN_BASELINE_VERSION


def load_clean_baseline_artifact(root: Path) -> CleanBaseline | None:
    """Return the parsed **primary** clean-baseline artifact, or ``None`` when it is absent.

    Both ``run.json`` (provenance and settings) and ``measurements.json`` (the runs) must be
    readable and carry runs; anything else yields ``None`` so the page states the protocol was
    not supplied rather than rendering a silent blank or an empty table.
    """
    return load_clean_artifact_dir(clean_baseline_dir(root), CLEAN_BASELINE_VERSION)


def load_clean_repeats(root: Path) -> tuple[CleanBaseline, ...]:
    """Return the protocol's **repeat** runs, ordered by directory name.

    A repeat is a second run of the same committed runner, written by pointing its ``--out``
    at ``<protocol dir>/repeat-<date>``; it is the same schema and the same protocol, so it is
    the same ``comparable_group``. Repeats are deliberately **not** fed to
    ``build_evidence_store``: the store holds one run per ``(model, metric)`` for the frozen
    profile, and a second record in the same group would leave ``score._sole_record`` picking
    positionally. They are rendered beside the primary run instead, because a quantity that
    moved between two runs of the same tool is exactly what a reader must be able to see.
    """
    base = clean_baseline_dir(root)
    if not base.is_dir():
        return ()
    found = []
    for child in sorted(base.glob(f"{CLEAN_BASELINE_REPEAT_PREFIX}*")):
        if child.is_dir():
            artifact = load_clean_artifact_dir(child, child.name)
            if artifact is not None:
                found.append(artifact)
    return tuple(found)


def load_clean_artifact_dir(directory: Path, label: str) -> CleanBaseline | None:
    """Return one clean-baseline artifact directory parsed, or ``None`` when unreadable."""
    run_path = Path(directory) / "run.json"
    measurements_path = Path(directory) / "measurements.json"
    run = _read_json(run_path)
    measurements = _read_json(measurements_path)
    rows = measurements.get("runs")
    if not run or not isinstance(rows, list) or not rows:
        return None
    settings = run.get("settings") if isinstance(run.get("settings"), dict) else {}
    binary = run.get("llama_bench") if isinstance(run.get("llama_bench"), dict) else {}
    host = run.get("host") if isinstance(run.get("host"), dict) else {}
    threads = tuple(sorted(int(item) for item in settings.get("threads") or []
                           if isinstance(item, int) and not isinstance(item, bool)))
    listable = ("ngl", "p", "n", "repetitions", "delay")
    display = tuple((name, _display_setting(settings.get(name))) for name in listable
                    if name in settings)
    return CleanBaseline(
        label=label,
        protocol=str(run.get("protocol") or CLEAN_BASELINE),
        protocol_version=str(run.get("protocol_version") or CLEAN_BASELINE_VERSION),
        comparable_group=str(run.get("comparable_group") or CLEAN_BASELINE_VERSION),
        measured_at=str(run.get("measured_at") or ""),
        build=str(binary.get("build") or ""),
        binary=str(binary.get("binary") or ""),
        settings=display,
        frozen_threads=_frozen_threads(settings),
        threads=threads,
        contention_floor_gib=_number(host.get("contention_floor_gib")),
        contended=bool(host.get("contended")),
        models=_clean_models(rows, run.get("models")),
        source_path=str(measurements_path),
        source_mtime=_source_mtime(measurements_path),
    )


def _frozen_threads(settings: dict[str, Any]) -> int:
    """Return the recorded frozen-profile thread count, or the project default."""
    value = settings.get("frozen_threads")
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return _CLEAN_DEFAULT_FROZEN_THREADS


def _display_setting(value: Any) -> str:
    return "" if value is None else str(value)


def _clean_models(rows: list[Any], models: Any) -> tuple[CleanBaselineModel, ...]:
    """Return one :class:`CleanBaselineModel` per model file, ordered by file name.

    Provenance (SHA-256, size) comes from ``run.json``'s ``models`` list; a model whose
    provenance entry is absent still appears, with an empty digest rather than a fabricated
    one, because its measurement is real even when its provenance is not readable.
    """
    provenance = {str(item.get("model_file")): item for item in models or []
                  if isinstance(item, dict) and item.get("model_file")}
    grouped: dict[str, list[Any]] = {}
    for row in rows:
        if isinstance(row, dict) and isinstance(row.get("model_file"), str):
            grouped.setdefault(row["model_file"], []).append(row)
    result = []
    for model_file in sorted(grouped):
        entry = provenance.get(model_file, {})
        measurements = tuple(sorted((_clean_measurement(model_file, row)
                                     for row in grouped[model_file]),
                                    key=lambda item: item.threads))
        result.append(CleanBaselineModel(
            model_key=model_key_from_file(model_file),
            model_file=model_file,
            sha256=str(entry.get("sha256") or ""),
            size_gib=_number(entry.get("size_gib")),
            measurements=measurements))
    return tuple(result)


def _clean_measurement(model_file: str, row: dict[str, Any]) -> CleanBaselineMeasurement:
    """Return one measurement, converting the sampled MiB figures to the store's GiB."""
    values: dict[str, float | None] = {}
    present: set[str] = set()
    for metric, key, _ in CLEAN_RESOURCE_METRICS:
        if key in row:
            present.add(metric)
            values[metric] = _mib_to_gib(row.get(key))
    for metric, key, _ in CLEAN_SPEED_METRICS:
        if key in row:
            present.add(metric)
            values[metric] = _number(row.get(key))
    threads = row.get("threads")
    return CleanBaselineMeasurement(
        model_key=model_key_from_file(model_file),
        model_file=model_file,
        threads=threads if isinstance(threads, int) and not isinstance(threads, bool) else -1,
        status=str(row.get("status") or ""),
        present=frozenset(present),
        peak_rss_gib=values.get("peak_rss_gib"),
        swap_out_gib=values.get("swap_out_gib"),
        swap_in_gib=values.get("swap_in_gib"),
        available_ram_gib=values.get("available_ram_gib"),
        prefill_tokens_per_second=values.get("prefill_tokens_per_second"),
        decode_tokens_per_second=values.get("decode_tokens_per_second"))


def _mib_to_gib(value: Any) -> float | None:
    number = _number(value)
    return None if number is None else round(number / _MIB_PER_GIB, 6)


def _clean_value(run: CleanBaselineMeasurement, metric: str) -> float | None:
    return {
        "peak_rss_gib": run.peak_rss_gib,
        "swap_in_gib": run.swap_in_gib,
        "swap_out_gib": run.swap_out_gib,
        "available_ram_gib": run.available_ram_gib,
        "prefill_tokens_per_second": run.prefill_tokens_per_second,
        "decode_tokens_per_second": run.decode_tokens_per_second,
    }[metric]


def load_historical(root: Path) -> list[HistoricalGroup]:
    """Return the label-only groups spec 13 and spec 12.3 require to be shown, unmerged.

    The v1.1 leaderboard and the Phase 9 composite are the owner's two historical score
    systems (spec 13): they are presented as separate labelled groups with their own
    protocol and the reason they disagree with Standard-100, and are **never** re-scored or
    merged. The 164-item coding runs are spec 12.3's separate column: they use a different
    protocol version from the Standard-100 30-item EvalPlus figure, so they are a labelled
    group too rather than being folded into the Coding number. An absent artifact yields no
    group; a caller that supplies none renders the reason instead of a silent blank.
    """
    results = Path(root) / _RESULTS
    groups = [_v11_group(results), _phase9_group(results), _evalplus_164_group(results)]
    return [group for group in groups if group is not None]


def _v11_group(results: Path) -> HistoricalGroup | None:
    data = _read_json(results / _V11_LEADERBOARD)
    rows = data.get("leaderboard") if isinstance(data, dict) else None
    entries = _entries_from(rows, ("model", "model_id"), "quant", "overall_laptop_score")
    if not entries:
        return None
    return HistoricalGroup(
        label="v1.1 leaderboard (frozen 2026-09-14)",
        protocol="v1.1 weighted composite (phases 2-7)",
        disagreement="v1.1 scores an earlier task set with its own weights and shares no "
                     "comparable_group with Standard-100, so its numbers are neither re-scored "
                     "nor averaged with Standard-100 or Phase 9 (spec 13).",
        entries=entries)


def _phase9_group(results: Path) -> HistoricalGroup | None:
    data = _read_json(results / _PHASE9)
    rows = data.get("models") if isinstance(data, dict) else None
    entries = _entries_from(rows, ("model", "model_id"), "quant", "overall_laptop_score")
    if not entries:
        return None
    return HistoricalGroup(
        label="Phase 9 composite (2026-09-13)",
        protocol="Phase 9 weighted composite (reuses the subject weights)",
        disagreement="Phase 9 predates Standard-100 and uses a different composite and a "
                     "different task set, so its numbers are shown as their own labelled group "
                     "and never merged with Standard-100 or v1.1 (spec 13).",
        entries=entries)


def _evalplus_164_group(results: Path) -> HistoricalGroup | None:
    """Return spec 12.3's separate labelled group for the 164-item coding runs."""
    found: dict[str, tuple[str, float]] = {}
    base = results / _FOUR_SUITE
    for run_dir in sorted(base.glob(_EVALPLUS_164_GLOB)) if base.is_dir() else []:
        for result_path in sorted(run_dir.glob(_SUBSET_RESULT_GLOB)):
            payload = _read_json(result_path)
            total = payload.get("task_count") if isinstance(payload, dict) else None
            passed = payload.get("plus_passed") if isinstance(payload, dict) else None
            if not isinstance(total, int) or total <= 0:
                continue
            if not isinstance(passed, int):
                continue
            model_dir = result_path.parents[3]
            model_file = _model_file_from_dir(model_dir)
            key = model_key_from_file(model_file)
            found.setdefault(key, (model_file, round(100 * passed / total, 2)))
    if not found:
        return None
    entries = tuple(found[key] for key in sorted(found))
    return HistoricalGroup(
        label="EvalPlus-164 (HumanEval+ pass@1, reasoning off)",
        protocol="evalplus-164 (10 models, separate llama.cpp build)",
        disagreement="the 164-item runs use a different llama.cpp build and a different "
                     "protocol version from the Standard-100 30-item EvalPlus column, so they "
                     "are a separate labelled group and are never merged into that number "
                     "(spec 12.3).",
        entries=entries)


def _entries_from(rows: Any, label_fields: tuple[str, ...], quant_field: str,
                  value_field: str) -> tuple[tuple[str, float], ...]:
    if not isinstance(rows, list):
        return ()
    entries = []
    for row in rows:
        value = row.get(value_field) if isinstance(row, dict) else None
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            continue
        label = next((str(row[field]) for field in label_fields
                      if isinstance(row.get(field), str) and row[field]), "unknown")
        quant = row.get(quant_field)
        if isinstance(quant, str) and quant:
            label = f"{label} ({quant})"
        entries.append((label, round(float(value), 2)))
    return tuple(entries)


def _model_file_from_dir(model_dir: Path) -> str:
    payload = _read_json(model_dir / "model.json")
    model_file = payload.get("model_file") if isinstance(payload, dict) else None
    if isinstance(model_file, str) and model_file:
        return Path(model_file).name or model_file
    return model_dir.name


def _read_json(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _is_valid_run(run: dict[str, Any]) -> bool:
    if run.get("benchmark") != _BENCHMARK or run.get("smoke"):
        return False
    status = run.get("status")
    if run.get("error") or (status is not None and status != "completed"):
        return False
    tasks = run.get("tasks", [])
    if len(tasks) != 100:
        return False
    counts = {name: sum(item.get("category") == name for item in tasks)
              for name in CANONICAL_CATEGORIES}
    return counts == _CATEGORY_COUNTS


def _identity(run: dict[str, Any], summary_dir: Path, bare: bool,
              cache_paths: dict[str, str],
              source_path: str, source_mtime: str) -> tuple[dict[str, Any], str]:
    model_file, fallback_note = _resolve_model_file(run, summary_dir, bare)
    model_path = cache_paths.get(model_file) if not fallback_note else None
    return {
        "model_key": model_key_from_file(model_file),
        "model_label": run.get("model", model_file),
        "model_file": model_file,
        "model_path": model_path,
        "protocol": _BENCHMARK,
        "protocol_version": _protocol_version(run),
        "comparable_group": _BENCHMARK,
        "source_path": source_path,
        "source_mtime": source_mtime,
        "installed": model_path is not None,
    }, fallback_note


def _resolve_model_file(run: dict[str, Any], summary_dir: Path, bare: bool) -> tuple[str, str]:
    model = run.get("model")
    candidates: list[Path] = []
    if isinstance(model, str) and model:
        candidates.append(summary_dir / model / "model.json")
    if bare:
        candidates.append(summary_dir / "model.json")
    for metadata in candidates:
        try:
            payload: Any = json.loads(metadata.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        model_file = payload.get("model_file") if isinstance(payload, dict) else None
        if isinstance(model_file, str) and model_file:
            return model_file, ""
    return _fallback_model_file(run), _FALLBACK_NOTE


def _fallback_model_file(run: dict[str, Any]) -> str:
    raw: list[str] = []
    recorded_path = run.get("model_path")
    if isinstance(recorded_path, str) and recorded_path:
        raw.append(Path(recorded_path).name)
    for key in ("model_file", "model"):
        value = run.get(key)
        if isinstance(value, str) and value:
            raw.append(value)
    candidates = [form for item in raw for form in (item, model_key_from_file(item))]
    return next((form for form in candidates if form), "unknown")


def _protocol_version(run: dict[str, Any]) -> str:
    digest = run.get("manifest_digest")
    return str(digest)[:12] if digest else _BENCHMARK


def _quality_records(run: dict[str, Any], identity: dict[str, Any],
                     fallback_note: str) -> list[EvidenceRecord]:
    tasks = run.get("tasks", [])
    records = []
    for category, metric in CANONICAL_CATEGORIES.items():
        values = [item for item in tasks if item.get("category") == category]
        scored = [item for item in values if item.get("correct") is not None]
        correct = sum(bool(item["correct"]) for item in scored)
        n = len(scored)
        coverage = ""
        if n < len(values):
            coverage = f"{n} of {len(values)} tasks scored; {len(values) - n} unscored"
        records.append(EvidenceRecord(
            **identity, axis="quality", metric=metric, value=_percent(correct, n),
            unit="percent", correct=correct, n=n,
            num_choices=4 if category in _FOUR_CHOICE else None,
            notes=_join_notes(coverage, fallback_note)))
    scored = [item for item in tasks if item.get("correct") is not None]
    correct = sum(bool(item["correct"]) for item in scored)
    coverage = ""
    if len(scored) < len(tasks):
        coverage = f"{len(scored)} of {len(tasks)} tasks scored; {len(tasks) - len(scored)} unscored"
    records.append(EvidenceRecord(
        **identity, axis="quality", metric=_OVERALL_METRIC, value=_percent(correct, len(scored)),
        unit="percent", correct=correct, n=len(scored), num_choices=None,
        notes=_join_notes(coverage, fallback_note)))
    return records


def _telemetry_records(run: dict[str, Any], identity: dict[str, Any],
                       fallback_note: str) -> list[EvidenceRecord]:
    """Return resource records for one model.

    Emits one record per present key, so there may be up to five ``axis="resource"`` records:
    ``peak_rss_gib``, ``elapsed_seconds`` and ``peak_swap_used_gib`` (the last read from
    ``resource_metrics``), plus ``swap_in_gib`` and ``available_ram_gib`` when a run records
    them. The last two are the corrected fit criterion's inputs (R48); legacy artifacts carry
    neither key, so those models simply have no record for them, which leaves the fit verdict
    indeterminate rather than false. A key absent means no record; a key present with a null
    value means a record with ``value=None`` (R10). Consumers must look records up by
    ``metric`` and never treat "the resource record" as singular.
    """
    metrics = run.get("resource_metrics")
    metrics = metrics if isinstance(metrics, dict) else {}
    records = []
    for metric, source, unit in (("peak_rss_gib", run, "GiB"),
                                 ("elapsed_seconds", run, "seconds"),
                                 ("peak_swap_used_gib", metrics, "GiB"),
                                 ("swap_in_gib", run, "GiB"),
                                 ("available_ram_gib", run, "GiB")):
        if metric in source:
            records.append(EvidenceRecord(
                **identity, axis="resource", metric=metric, value=_number(source.get(metric)),
                unit=unit, correct=None, n=None, num_choices=None, notes=fallback_note))
    return records


def _join_notes(*parts: str) -> str:
    return "; ".join(part for part in parts if part)


def _percent(correct: int, n: int) -> float | None:
    return round(100 * correct / n, 2) if n else None


def _number(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _source_mtime(path: Path) -> str:
    stamp = datetime.datetime.fromtimestamp(path.stat().st_mtime, tz=datetime.timezone.utc)
    return stamp.isoformat(timespec="seconds")


def _speed_record(identity: dict[str, Any], metric: str, value: float,
                  notes: str) -> EvidenceRecord:
    return EvidenceRecord(**identity, axis="speed", metric=metric, value=value, unit="tokens/s",
                          correct=None, n=None, num_choices=None, notes=notes)


def _llama_bench_speeds(results: Path, cache_paths: dict[str, str]
                      ) -> dict[str, dict[str, EvidenceRecord]]:
    speeds: dict[str, dict[str, EvidenceRecord]] = {}
    for csv_path in sorted((results / _QUICK_SCREEN).glob("*/llama-bench/llama-bench.csv")):
        parsed = _parse_llama_bench(csv_path)
        if parsed is None:
            continue
        model_file, values = parsed
        key = model_key_from_file(model_file)
        if key in speeds:
            continue
        model_path = cache_paths.get(model_file)
        identity = {
            "model_key": key,
            "model_label": model_file,
            "model_file": model_file,
            "model_path": model_path,
            "protocol": SPEED_SOURCE_LLAMA_BENCH,
            "protocol_version": _LLAMA_BENCH_GROUP,
            "comparable_group": _LLAMA_BENCH_GROUP,
            "source_path": str(csv_path),
            "source_mtime": _source_mtime(csv_path),
            "installed": model_path is not None,
        }
        speeds[key] = {metric: _speed_record(identity, metric, value, SPEED_SOURCE_LLAMA_BENCH)
                       for metric, value in values.items()}
    return speeds


def _parse_llama_bench(csv_path: Path) -> tuple[str, dict[str, float]] | None:
    """Return ``(model_file, {metric: avg_ts})`` from one llama-bench CSV run.

    Output is a command line followed by a ``build_commit,`` header and one row per
    (n_prompt, n_gen) test; prefill rows generate nothing and decode rows prompt nothing.
    """
    try:
        lines = csv_path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return None
    header = next((index for index, line in enumerate(lines) if line.startswith("build_commit,")),
                  None)
    if header is None:
        return None
    model_file = ""
    values: dict[str, float] = {}
    for row in csv.DictReader(lines[header:]):
        filename = Path(str(row.get("model_filename") or "")).name
        if filename:
            model_file = model_file or filename
        rate = _csv_number(row.get("avg_ts"))
        if rate is None:
            continue
        prompt = _csv_number(row.get("n_prompt"))
        generated = _csv_number(row.get("n_gen"))
        if prompt and not generated:
            values.setdefault(_PREFILL, rate)
        elif generated and not prompt:
            values.setdefault(_DECODE, rate)
    if not model_file or not values:
        return None
    return model_file, {metric: round(value, 2) for metric, value in values.items()}


def _standard100_speeds(results: Path, cache_paths: dict[str, str]
                        ) -> dict[str, dict[str, EvidenceRecord]]:
    speeds: dict[str, dict[str, EvidenceRecord]] = {}
    runs, _ = _standard100_runs(results, cache_paths)
    for run, identity in runs:
        values: dict[str, EvidenceRecord] = {}
        for metric, field in ((_PREFILL, "prompt_tokens_per_second"),
                              (_DECODE, "generation_tokens_per_second")):
            samples = [_number(item.get(field)) for item in run.get("tasks", [])]
            samples = [sample for sample in samples if sample is not None]
            if samples:
                values[metric] = _speed_record(identity, metric,
                                               round(sum(samples) / len(samples), 2),
                                               SPEED_SOURCE_IN_RUN)
        if values:
            speeds.setdefault(identity["model_key"], values)
    return speeds


def _standard100_runs(results: Path, cache_paths: dict[str, str]
                      ) -> tuple[list[tuple[dict[str, Any], dict[str, Any]]], dict[str, Any]]:
    """Return ``(runs, settings)`` for every valid Standard-100 run, in file order.

    The speed fallback and the reliability panel share this so identity, validity and
    provenance cannot drift between two records for the same model. ``settings`` carries the
    run's token caps and task timeout, which the truncation inference (spec 12.5) needs.
    """
    path = results / _STANDARD100_RUN / "summary.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return [], {}
    settings = data.get("settings") if isinstance(data.get("settings"), dict) else {}
    source_path = str(path)
    source_mtime = _source_mtime(path)
    bare = not data.get("model_summaries")
    runs: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for run in data.get("model_summaries") or [data]:
        run = {**run, "smoke": run.get("smoke", data.get("smoke"))}
        if not _is_valid_run(run):
            continue
        identity, _ = _identity(run, path.parent, bare, cache_paths, source_path, source_mtime)
        runs.append((run, identity))
    return runs, settings


def _failure_counts(tasks: list[Any]) -> str:
    counts: dict[str, int] = {}
    for item in tasks:
        failure = item.get("failure_type")
        if isinstance(failure, str) and failure:
            counts[failure] = counts.get(failure, 0) + 1
    return ", ".join(f"{name}={counts[name]}" for name in sorted(counts))


def _app_batch_key(entry: dict[str, Any]) -> str:
    """Normalise a batch run or a declared model to the cross-protocol join key.

    One function serves both ``runs[]`` and ``models[]``, so the universe and the run
    counts cannot drift onto different keys for the same model.
    """
    for field in ("model_id", "model", "path"):
        value = entry.get(field)
        if isinstance(value, str) and value:
            name = Path(value).name
            if name:
                return model_key_from_file(name)
    return "unknown"


def _app_batch_file(entry: dict[str, Any]) -> str:
    for field in ("model", "path"):
        value = entry.get(field)
        if isinstance(value, str) and value:
            name = Path(value).name
            if name:
                return name
    return _app_batch_key(entry)


def _app_batch_universe(models: list[Any],
                        runs: dict[str, list[dict[str, Any]]]) -> dict[str, str]:
    universe: dict[str, str] = {}
    for entry in models:
        key = _app_batch_key(entry)
        if key != "unknown":
            universe[key] = _app_batch_file(entry)
    for key, group in runs.items():
        if key not in universe:
            universe[key] = _app_batch_file(group[0])
    return universe


def _batch_identity(key: str, model_file: str, cache_paths: dict[str, str],
                    source_path: str, source_mtime: str) -> dict[str, Any]:
    model_path = cache_paths.get(model_file)
    return {
        "model_key": key,
        "model_label": model_file,
        "model_file": model_file,
        "model_path": model_path,
        "protocol": _APP_PROTOCOL,
        "protocol_version": _APP_BATCH_VERSION,
        "comparable_group": _APP_BATCH_RUN,
        "source_path": source_path,
        "source_mtime": source_mtime,
        "installed": model_path is not None,
    }


def _reliability_record(identity: dict[str, Any], metric: str, value: float | None, unit: str,
                        n: int, correct: int | None, notes: str = "") -> EvidenceRecord:
    return EvidenceRecord(**identity, axis="reliability", metric=metric, value=value, unit=unit,
                          correct=correct, n=n, num_choices=None, notes=notes)


def _html_complete(status: Any) -> bool:
    return isinstance(status, str) and status.startswith("complete")


def _csv_number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None
