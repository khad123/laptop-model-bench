"""Load the small, source-pinned task slice shipped with Standard-100 v1."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


def canonical_json(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def materialize_manifest_sources(manifest: dict[str, Any], items_path: Path) -> dict[str, dict[str, Any]]:
    """Verify and return task payloads already frozen from their pinned source revisions."""
    expected = {task["id"]: task for task in manifest["tasks"]}
    payloads: dict[str, dict[str, Any]] = {}
    with items_path.open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid task data on line {line_number}: {exc}") from exc
            task_id, payload = item.get("id"), item.get("payload")
            if task_id not in expected:
                raise ValueError(f"Unexpected task payload {task_id!r} on line {line_number}")
            if task_id in payloads or not isinstance(payload, dict):
                raise ValueError(f"Duplicate or malformed task payload for {task_id!r}")
            digest = hashlib.sha256(canonical_json(payload)).hexdigest()
            if digest != expected[task_id].get("payload_sha256"):
                raise ValueError(f"Task payload hash mismatch for {task_id}")
            payloads[task_id] = payload
    missing = set(expected) - set(payloads)
    if missing:
        raise ValueError(f"Task payload file is missing {len(missing)} manifest item(s)")
    return payloads


def materialize_tasks(manifest: dict[str, Any], items_path: Path) -> list[dict[str, Any]]:
    payloads = materialize_manifest_sources(manifest, items_path)
    result = []
    for record in manifest["tasks"]:
        category = record["category"]
        payload = payloads[record["id"]]
        task = {**record, "payload": payload}
        if category == "evalplus":
            task["prompt"] = (
                payload["prompt"]
                + "\nComplete this function. Continue directly after the provided prefix. "
                + "Return only Python code for the function body; do not repeat the signature or add Markdown."
            )
        elif category == "gsm8k":
            task["prompt"] = (
                payload["question"]
                + "\nSolve the problem. End with exactly one line formatted like `#### 42`, "
                + "replacing 42 with your numeric answer. Do not add text after that line."
            )
            task["gold_answer"] = payload["answer"].rsplit("####", 1)[-1].strip()
        elif category == "arc_challenge":
            choices = payload["choices"]
            options = "\n".join(f"{label}. {text}" for label, text in zip(choices["label"], choices["text"]))
            task["prompt"] = (
                f"{payload['question']}\n{options}\nChoose the best answer. "
                "Reply with only one letter, without brackets, in this format: `Final answer: C` "
                "(replace C with the selected choice)."
            )
            task["gold_answer"] = str(payload["answerKey"]).strip().upper()
        elif category == "hellaswag":
            letters = ("A", "B", "C", "D")
            options = "\n".join(f"{letter}. {text}" for letter, text in zip(letters, payload["endings"]))
            task["prompt"] = (
                f"Choose the most plausible continuation.\n{payload['ctx']}\n{options}\n"
                "Reply with only one letter, without brackets, in this format: `Final answer: C` "
                "(replace C with the selected continuation)."
            )
            label = int(payload["label"])
            if label not in range(4):
                raise ValueError(f"Invalid HellaSwag gold label for {record['id']}")
            task["gold_answer"] = letters[label]
        else:
            task["prompt"] = payload["prompt"]
            task["gold_answer"] = payload["expected"]
        result.append(task)
    return result
