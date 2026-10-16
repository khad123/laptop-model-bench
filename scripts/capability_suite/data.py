"""Materialise the frozen capability-suite items into runnable tasks.

This module is the only reader of ``tasks/capability-suite-v1/items.jsonl``. It re-hashes every
payload and **refuses on mismatch** rather than warning (§9.2), so a run that starts at all is a run
over the frozen item set and nothing else. It never re-parses a source file, never resolves an
upstream path and never touches the network: every prompt is built from the payload that was frozen
into the file, which is the same trick ``standard100/data.py`` uses and the reason none of this can
break offline.

The prompt shapes are versioned in :data:`PROMPT_TEMPLATE_VERSIONS` and recorded in the manifest's
``prompt_template_version``, which is inside ``suite_digest``: a wording change is a new
``comparable_group``, not a re-run.

* ``ifeval`` -- the source prompt **verbatim**. No wrapper is added, because the instruction types
  are the measurement and any wrapper text would be an instruction of our own.
* ``mmlu_pro`` -- zero-shot, answer letter only, ten options labelled ``A``..``J`` (§6.2), with the
  gold exposed as the **letter**; the raw ``answer_index`` never leaves the payload.
* ``bfcl`` -- the user request plus the item's function list as OpenAI ``tools``, with the
  ground truth frozen in from ``possible_answer``, so scoring needs no network. An irrelevance item
  carries no gold: abstention has no possible answer to match.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from capability_suite.manifest import BFCL_IRRELEVANCE, MMLU_PRO_NUM_CHOICES, SUITES
from standard100.data import canonical_json

PROMPT_TEMPLATE_VERSIONS = {
    "ifeval": "ifeval-verbatim-v1",
    "mmlu_pro": "mmlu-pro-zero-shot-letter-v1",
    "bfcl": "bfcl-tools-json-schema-v1",
}
OUTPUT_TOKEN_CAPS = {"ifeval": 512, "mmlu_pro": 64, "bfcl": 256}

_OPTION_LETTERS = "ABCDEFGHIJ"
_MMLU_PRO_INSTRUCTION = (
    "Answer the following multiple-choice question. Reply with only one letter, "
    "without brackets, in this format: `Final answer: C` (replace C with the selected choice). "
    "Do not explain."
)

__all__ = [
    "OUTPUT_TOKEN_CAPS",
    "PROMPT_TEMPLATE_VERSIONS",
    "materialize_manifest_sources",
    "materialize_tasks",
    "output_token_cap",
    "suite_tasks",
]


def materialize_manifest_sources(manifest: dict[str, Any], items_path: Path) -> dict[str, dict[str, Any]]:
    """Verify and return the frozen payloads, keyed by item id, or refuse.

    Six causes, six messages (R49): a line that is not JSON (naming its line), a record that is not
    an object, a record with no usable id, an id the manifest does not list, an id seen twice, a
    payload that is not an object, a payload whose canonical hash disagrees with the manifest, and a
    manifest item the file never carried. A mismatch is never a warning and never a silent skip: an
    unverified payload is not frozen, so it cannot be measured.
    """
    records = manifest.get("items")
    if not isinstance(records, list):
        raise ValueError("Manifest records no item list")
    expected: dict[str, dict[str, Any]] = {}
    for record in records:
        expected[record["id"]] = record

    payloads: dict[str, dict[str, Any]] = {}
    with Path(items_path).open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid item data on line {line_number}: {exc}") from exc
            if not isinstance(item, dict):
                raise ValueError(f"Item record on line {line_number} is not a JSON object")
            item_id = item.get("id")
            if not isinstance(item_id, str) or not item_id:
                raise ValueError(f"Item record on line {line_number} records no item id")
            if item_id not in expected:
                raise ValueError(f"Unexpected item payload {item_id!r} on line {line_number}")
            if item_id in payloads:
                raise ValueError(f"Duplicate item payload {item_id!r} on line {line_number}")
            payload = item.get("payload")
            if not isinstance(payload, dict):
                raise ValueError(f"Malformed item payload for {item_id!r} on line {line_number}")
            digest = hashlib.sha256(canonical_json(payload)).hexdigest()
            if digest != expected[item_id].get("payload_sha256"):
                raise ValueError(f"Item payload hash mismatch for {item_id!r}")
            payloads[item_id] = payload

    missing = sorted(set(expected) - set(payloads))
    if missing:
        raise ValueError(
            f"Item payload file is missing {len(missing)} manifest item(s): {', '.join(missing)}"
        )
    return payloads


def materialize_tasks(manifest: dict[str, Any], items_path: Path) -> list[dict[str, Any]]:
    """Return every frozen item as a runnable task, in manifest order.

    Each task carries the manifest record, its verified ``payload``, the prompt for its suite, its
    ``output_token_cap``, its ``gold`` where the suite defines one, and ``tools`` for BFCL. A
    payload that cannot make a well-formed task for its suite (an MMLU-Pro item without ten options,
    an answer index outside them, a BFCL item with no function list, an AST item with no ground
    truth) refuses by item id rather than producing a task that would be scored against nothing.
    """
    payloads = materialize_manifest_sources(manifest, items_path)
    tasks: list[dict[str, Any]] = []
    for record in manifest["items"]:
        item_id = record["id"]
        suite = record["suite"]
        payload = payloads[item_id]
        task = {
            **record,
            "payload": payload,
            "output_token_cap": output_token_cap(suite),
            "gold": None,
        }
        if suite == "ifeval":
            task["prompt"] = _ifeval_prompt(payload, item_id)
        elif suite == "mmlu_pro":
            task["prompt"] = _mmlu_pro_prompt(payload, item_id)
            task["gold"] = _mmlu_pro_gold(payload, item_id)
        else:
            task["prompt"] = _bfcl_prompt(payload, item_id)
            task["tools"] = _bfcl_tools(payload, item_id)
            if record["stratum"] != BFCL_IRRELEVANCE:
                task["gold"] = _bfcl_gold(payload, item_id)
        tasks.append(task)
    return tasks


def suite_tasks(tasks: list[dict[str, Any]], suite: str) -> list[dict[str, Any]]:
    """Return one suite's tasks in their given order; refuse an unknown suite.

    An unknown suite refuses rather than returning nothing: a typo must not look like a suite with
    no items (R43).
    """
    _known_suite(suite)
    return [task for task in tasks if task.get("suite") == suite]


def output_token_cap(suite: str) -> int:
    """Return the frozen output cap for one suite (512 / 64 / 256); refuse an unknown suite."""
    _known_suite(suite)
    return OUTPUT_TOKEN_CAPS[suite]


def _known_suite(suite: str) -> None:
    if suite not in SUITES:
        raise ValueError(f"Unknown suite: {suite!r}")


def _ifeval_prompt(payload: dict[str, Any], item_id: str) -> str:
    prompt = payload.get("prompt")
    if not isinstance(prompt, str) or not prompt:
        raise ValueError(f"IFEval item {item_id} has no prompt")
    return prompt


def _mmlu_pro_prompt(payload: dict[str, Any], item_id: str) -> str:
    question = payload.get("question")
    options = payload.get("options")
    if not isinstance(question, str) or not question:
        raise ValueError(f"MMLU-Pro item {item_id} has no question")
    if not isinstance(options, list) or len(options) != MMLU_PRO_NUM_CHOICES:
        raise ValueError(
            f"MMLU-Pro item {item_id} must carry exactly {MMLU_PRO_NUM_CHOICES} options"
        )
    labelled = "\n".join(
        f"{letter}. {option}" for letter, option in zip(_OPTION_LETTERS, options)
    )
    return f"{_MMLU_PRO_INSTRUCTION}\n{question}\n{labelled}"


def _mmlu_pro_gold(payload: dict[str, Any], item_id: str) -> str:
    answer_index = payload.get("answer_index")
    if not isinstance(answer_index, int) or isinstance(answer_index, bool):
        raise ValueError(f"MMLU-Pro item {item_id} has no answer index")
    if not 0 <= answer_index < MMLU_PRO_NUM_CHOICES:
        raise ValueError(f"MMLU-Pro item {item_id} has an answer index outside its options")
    return _OPTION_LETTERS[answer_index]


def _bfcl_prompt(payload: dict[str, Any], item_id: str) -> str:
    question = payload.get("question")
    if not isinstance(question, list) or not question:
        raise ValueError(f"BFCL item {item_id} has no question")
    turn = question[-1]
    if not isinstance(turn, list) or not turn:
        raise ValueError(f"BFCL item {item_id} has an empty final turn")
    message = turn[-1]
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str) or not content:
        raise ValueError(f"BFCL item {item_id} has no user request")
    return content


def _bfcl_tools(payload: dict[str, Any], item_id: str) -> list[dict[str, Any]]:
    functions = payload.get("function")
    if not isinstance(functions, list) or not functions:
        raise ValueError(f"BFCL item {item_id} has no function list")
    for function in functions:
        if not isinstance(function, dict) or not function.get("name"):
            raise ValueError(f"BFCL item {item_id} has a function with no name")
    return [{"type": "function", "function": function} for function in functions]


def _bfcl_gold(payload: dict[str, Any], item_id: str) -> Any:
    ground_truth = payload.get("ground_truth")
    if not isinstance(ground_truth, list) or not ground_truth:
        raise ValueError(f"BFCL item {item_id} has no ground truth")
    return ground_truth
