"""Flat, provenance-carrying evidence records read from existing result artifacts.

Model identity is resolved from the on-disk artifact, not from run id strings. Each
Standard-100 per-model directory holds a ``model.json`` whose ``model_file`` is the real
GGUF file name, so Standard-100, the app batch and the Hugging Face cache all key on the
same plain file name. ``installed``/``model_path`` come from ``cache_paths[model_file]``.
When ``model.json`` is missing or unreadable the loader falls back to the on-disk
basename, then the recorded file name and alias, and conservatively reports
``installed=False`` with the reason in ``notes`` rather than guessing.
"""

from __future__ import annotations

import datetime
import json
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

    Emits one record per present key, so there may be two ``axis="resource"`` records
    (``peak_rss_gib`` and ``elapsed_seconds``). Consumers must look records up by
    ``metric`` and never treat "the resource record" as singular.
    """
    records = []
    for metric, unit in (("peak_rss_gib", "GiB"), ("elapsed_seconds", "seconds")):
        if metric in run:
            records.append(EvidenceRecord(
                **identity, axis="resource", metric=metric, value=_number(run.get(metric)),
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
