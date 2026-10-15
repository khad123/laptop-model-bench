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

_PREFILL = "prefill_tokens_per_second"
_DECODE = "decode_tokens_per_second"
_LLAMA_BENCH_GROUP = "llama-bench-20261004"
_RESULTS = "results"
_QUICK_SCREEN = "external-four-suite/quick-screen-20261004"
_STANDARD100_RUN = "standard-100-v1/all-models-20261005"
_APP_BATCH_RUN = "local-app-benchmark-python-batch-20261006T045250"
_APP_BATCH_SUMMARY = f"{_APP_BATCH_RUN}/batch-summary.json"
_APP_BATCH_VERSION = "20261006T045250"
_APP_PROTOCOL = "app-generation"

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
    for run, identity in _standard100_runs(results, cache_paths):
        tasks = run.get("tasks", [])
        total = len(tasks)
        parseable = sum(item.get("parsed_answer") is not None for item in tasks)
        records.append(_reliability_record(
            identity, "format_compliance",
            round(parseable / total, 4) if total else None, "fraction", total, None,
            _failure_counts(tasks)))
    return records


def build_evidence_store(root: Path, cache_paths: dict[str, str]) -> list[EvidenceRecord]:
    """Return the whole evidence stream, ordered by ``(model_key, axis, metric)``."""
    root = Path(root)
    records = (load_standard100(root / _RESULTS / _STANDARD100_RUN, cache_paths)
               + load_speed(root, cache_paths)
               + load_reliability(root, cache_paths))
    return sorted(records, key=lambda record: (record.model_key, record.axis, record.metric))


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

    Emits one record per present key, so there may be two or three ``axis="resource"``
    records (``peak_rss_gib``, ``elapsed_seconds`` and ``peak_swap_used_gib``, the last read
    from ``resource_metrics``). Consumers must look records up by ``metric`` and never treat
    "the resource record" as singular.
    """
    metrics = run.get("resource_metrics")
    metrics = metrics if isinstance(metrics, dict) else {}
    records = []
    for metric, source, unit in (("peak_rss_gib", run, "GiB"),
                                 ("elapsed_seconds", run, "seconds"),
                                 ("peak_swap_used_gib", metrics, "gib")):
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
    for run, identity in _standard100_runs(results, cache_paths):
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
                      ) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """Return ``(run, identity)`` for every valid Standard-100 run, in file order.

    The speed fallback and the reliability panel share this so identity, validity and
    provenance cannot drift between two records for the same model.
    """
    path = results / _STANDARD100_RUN / "summary.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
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
    return runs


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
