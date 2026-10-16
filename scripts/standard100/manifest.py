"""Validation and stable selection helpers for frozen benchmark manifests."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


EXPECTED_COUNTS = {
    "evalplus": 30,
    "gsm8k": 25,
    "arc_challenge": 20,
    "hellaswag": 15,
    "practical": 10,
}


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def load_manifest(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    validate_manifest(value)
    return value


def manifest_digest(value: dict[str, Any]) -> str:
    content = {key: item for key, item in value.items() if key != "manifest_sha256"}
    return hashlib.sha256(_canonical(content)).hexdigest()


def validate_manifest(value: dict[str, Any]) -> None:
    if value.get("benchmark") != "standard-100-v1":
        raise ValueError("Manifest benchmark must be standard-100-v1")
    if value.get("seed") != 42:
        raise ValueError("Manifest seed must be 42")
    tasks = value.get("tasks")
    if not isinstance(tasks, list) or len(tasks) != 100:
        raise ValueError("Manifest must contain exactly 100 tasks")
    ids = [task.get("id") for task in tasks if isinstance(task, dict)]
    if len(ids) != 100 or len(set(ids)) != 100:
        raise ValueError("Manifest task IDs must be 100 unique non-empty strings")
    if not all(isinstance(task_id, str) and task_id for task_id in ids):
        raise ValueError("Manifest task IDs must be non-empty strings")
    actual: dict[str, int] = {}
    for task in tasks:
        category = task.get("category")
        if category not in EXPECTED_COUNTS:
            raise ValueError(f"Unknown task category: {category!r}")
        actual[category] = actual.get(category, 0) + 1
        if category == "practical":
            if not isinstance(task.get("prompt"), str) or "expected" not in task:
                raise ValueError(f"Practical task {task['id']} is missing prompt/expected data")
        else:
            source = task.get("source")
            if not isinstance(source, dict) or not isinstance(source.get("revision"), str):
                raise ValueError(f"Task {task['id']} has no pinned source revision")
            if not isinstance(task.get("source_sha256"), str) or len(task["source_sha256"]) != 64:
                raise ValueError(f"Task {task['id']} has no source hash")
        if not isinstance(task.get("payload_sha256"), str) or len(task["payload_sha256"]) != 64:
            raise ValueError(f"Task {task['id']} has no frozen payload hash")
    if actual != EXPECTED_COUNTS or value.get("task_counts") != EXPECTED_COUNTS:
        raise ValueError(f"Manifest distribution must be {EXPECTED_COUNTS}, got {actual}")
    claimed = value.get("manifest_sha256")
    if claimed != manifest_digest(value):
        raise ValueError("Manifest SHA-256 does not match its contents")


def select_stable_ids(task_ids: list[str], count: int, seed: int, namespace: str) -> list[str]:
    """Select IDs independent of input order and Python's random implementation."""
    if count < 0 or count > len(task_ids):
        raise ValueError("count must be between zero and the number of task IDs")
    if len(set(task_ids)) != len(task_ids):
        raise ValueError("task IDs must be unique")
    return sorted(task_ids, key=lambda item: (
        hashlib.sha256(f"{namespace}|{seed}|{item}".encode("utf-8")).hexdigest(), item
    ))[:count]
