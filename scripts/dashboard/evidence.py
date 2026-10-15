"""Flat, provenance-carrying evidence records read from existing result artifacts.

Installed-model resolution uses a key-try chain, because run summaries record aliases
(for example ``nanbeige4.2-3b-gguf-nanbeige4.2-3b-q4_k_m``) rather than on-disk file
names. Every ``EvidenceRecord`` is stamped by trying, in order, the model file, the
model id and the model label, each raw and then passed through
:func:`model_key_from_file`, against ``cache_paths``. The first key present wins and
supplies ``model_path``; when no key is present the record is ``installed=False`` with
``model_path=None``. Callers building ``cache_paths`` (Tasks 3 and 8) must honour the
same chain by keying the table with any of those forms.
"""

from __future__ import annotations

import datetime
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any


CANONICAL_CATEGORIES: dict[str, str] = {
    "evalplus": "evalplus",
    "gsm8k": "gsm8k",
    "arc_challenge": "arc_challenge",
    "hellaswag": "hellaswag",
    "practical": "practical",
}

_BENCHMARK = "standard-100-v1"
_OVERALL_METRIC = "quality_index_overall"
_EXPECTED_CATEGORY_COUNTS = {"evalplus": 30, "gsm8k": 25, "arc_challenge": 20,
                             "hellaswag": 15, "practical": 10}
_FOUR_CHOICE = frozenset({"arc_challenge", "hellaswag"})
_UNUSABLE = re.compile(r"[^a-z0-9._-]")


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
    """Return the stable lowercase join key derived from a model file name."""
    name = model_file.lower()
    if name.endswith(".gguf"):
        name = name[: -len(".gguf")]
    return _UNUSABLE.sub("_", name)


def load_standard100(root: Path, cache_paths: dict[str, str]) -> list[EvidenceRecord]:
    """Return the quality and in-run telemetry records for a Standard-100 run."""
    path = Path(root)
    if path.is_dir():
        path = path / "summary.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    source_path = str(path)
    source_mtime = _source_mtime(path)
    records: list[EvidenceRecord] = []
    for run in data.get("model_summaries") or [data]:
        run = {**run, "smoke": run.get("smoke", data.get("smoke"))}
        if not _is_valid_run(run):
            continue
        identity = _identity(run, cache_paths, source_path, source_mtime)
        records.extend(_quality_records(run, identity))
        records.extend(_telemetry_records(run, identity))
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
    return counts == _EXPECTED_CATEGORY_COUNTS


def _identity(run: dict[str, Any], cache_paths: dict[str, str],
              source_path: str, source_mtime: str) -> dict[str, Any]:
    model_file = run.get("model_file") or run.get("model", "unknown")
    model_path = _resolve_model_path(run, cache_paths)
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
    }


def _resolve_model_path(run: dict[str, Any], cache_paths: dict[str, str]) -> str | None:
    for raw in (run.get("model_file"), run.get("model_id"), run.get("model")):
        if not raw:
            continue
        for key in (raw, model_key_from_file(raw)):
            if key in cache_paths:
                return cache_paths[key]
    return None


def _protocol_version(run: dict[str, Any]) -> str:
    digest = run.get("manifest_digest")
    return str(digest)[:12] if digest else _BENCHMARK


def _quality_records(run: dict[str, Any], identity: dict[str, Any]) -> list[EvidenceRecord]:
    tasks = run.get("tasks", [])
    records = []
    for category, metric in CANONICAL_CATEGORIES.items():
        values = [item for item in tasks if item.get("category") == category]
        scored = [item for item in values if item.get("correct") is not None]
        correct = sum(bool(item["correct"]) for item in scored)
        n = len(scored)
        notes = ""
        if n < len(values):
            notes = f"{n} of {len(values)} tasks scored; {len(values) - n} unscored"
        records.append(EvidenceRecord(
            **identity, axis="quality", metric=metric, value=_percent(correct, n),
            unit="percent", correct=correct, n=n,
            num_choices=4 if category in _FOUR_CHOICE else None, notes=notes))
    scored = [item for item in tasks if item.get("correct") is not None]
    correct = sum(bool(item["correct"]) for item in scored)
    records.append(EvidenceRecord(
        **identity, axis="quality", metric=_OVERALL_METRIC, value=_percent(correct, len(scored)),
        unit="percent", correct=correct, n=len(scored), num_choices=None))
    return records


def _telemetry_records(run: dict[str, Any], identity: dict[str, Any]) -> list[EvidenceRecord]:
    records = []
    for metric, unit in (("peak_rss_gib", "GiB"), ("elapsed_seconds", "seconds")):
        if metric in run:
            records.append(EvidenceRecord(
                **identity, axis="resource", metric=metric, value=_number(run.get(metric)),
                unit=unit, correct=None, n=None, num_choices=None))
    return records


def _percent(correct: int, n: int) -> float | None:
    return round(100 * correct / n, 2) if n else None


def _number(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _source_mtime(path: Path) -> str:
    stamp = datetime.datetime.fromtimestamp(path.stat().st_mtime, tz=datetime.timezone.utc)
    return stamp.isoformat(timespec="seconds")
