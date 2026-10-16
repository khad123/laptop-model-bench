"""The capability engine: one model's three suites, item by item, durably.

This module owns acquisition and the item loop. It **scores** nothing itself -- it calls
``capability_suite.scoring.score_item`` (MMLU-Pro scored; IFEval and BFCL left visibly unscored) --
and it never judges a transport failure with the scorer: a failure is the runner's, recorded
``status: "failed"`` with ``correct: False`` and a ``failure_type`` naming the cause (R49).

**Tool acquisition (§6.3, resolution 10).** A native ``message.tool_calls`` list is recorded as
``native``. When there is none and the task carries ``tools``, the response content is parsed for
exactly two shapes -- a fenced ```json`` block and a ``<tool_call>…</tool_call>`` tag, each holding an
object with a ``name`` key -- and recorded as ``fallback``. Anything else is ``none``. Prose is never
guessed into a tool call, because a guess would be recorded as a measurement.

**Post-hoc loop observation (§10.6, resolution 12).** The request is non-streaming, so the loop
detector can only run after the fact: the record says ``loop_detected``/``loop_excerpt`` and never
``loop_stopped``, because no stop happened.

**Durability order (§9.4, Review Focus #4).** :func:`run_one_item` appends and fsyncs the record
*before* it restarts a crashed server, so a restart cannot lose the item. A cap hit
(``finish_reason == "length"`` at the cap) is recorded and counted as a failure (§7/§5.5) and is
never retried: one failure is one failure.

**Telemetry (§9.7).** :func:`run_one_model` starts the sampler before the first item and reads the
temperature before the server starts; every absent measurement is ``None``, never ``0``.

**The whole ``failure_type`` vocabulary, in one place (R49: no two states share one label).** Every
item record carries exactly one of these, and each names a state that no other reason names:

* ``None`` -- ``status: "generated"``, ``correct`` is ``True`` or ``False``: MMLU-Pro scored it and
  it was right or wrong. (An MMLU-Pro item with no extractable letter is *not* ``None`` -- it is
  ``"unparseable_answer"`` below.)
* ``"unparseable_answer"`` -- ``status: "generated"``, ``correct: False``: the scorer extracted no
  answer (the scorer's own cause, decided in :mod:`capability_suite.scoring`).
* ``"awaiting_scorer"`` -- ``status: "generated"``, ``correct: None``: IFEval/BFCL, for which no
  checker exists yet. ``None`` -- never ``False`` and never ``0``.
* ``"output_token_cap"`` -- ``status: "generated"``, ``correct: False``, ``cap_hit: True``: the
  generation was truncated at the output cap. A distinct cause from a wrong answer and from a
  transport failure, so it gets its own label.
* the transport causes -- ``status: "failed"``, ``correct: False``: :func:`_failure_record` writes
  ``"generation_error"`` for every exception :func:`run_one_item` catches from the HTTP client. The
  scorer is never consulted for a failure.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any, Callable

import external_benchmark_runner as external
import standard100.worker as worker
from capability_suite import checkpoint, scoring
from capability_suite.server import DEFAULT_LOAD_MODE, ServerSession
from capability_suite.telemetry import PidSampler, cpu_temperature_c
from loop_detection import OutputLoopDetector

#: The fallback tool-call shape version, recorded beside a ``fallback`` parse.
TOOL_FALLBACK_VERSION = "tool-fallback-json-v1"

#: The transport failure's label: the runner's, never the scorer's (R49).
TRANSPORT_FAILURE_TYPE = "generation_error"
#: A truncated generation's label, distinct from every other cause (the full vocabulary is in the
#: module docstring).
CAP_FAILURE_TYPE = "output_token_cap"

#: The output timeout the engine uses when the caller supplies none. The plan's
#: ``DEFAULT_TASK_TIMEOUT`` is 600 -- a slow model needs ~155 s for one capped IFEval item, so a
#: smaller default would falsely fail it. Task 7 passes the constant explicitly; importing
#: ``standard100.runner`` here would be a cycle.
DEFAULT_TASK_TIMEOUT_SECONDS = 600

#: The one fenced-block shape and the one tag shape a fallback may come from.
_FENCED_JSON = re.compile(r"```json\s*(\{.*?\})\s*```", re.DOTALL)
_TOOL_CALL_TAG = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.DOTALL)

__all__ = [
    "CAP_FAILURE_TYPE",
    "DEFAULT_TASK_TIMEOUT_SECONDS",
    "TOOL_FALLBACK_VERSION",
    "TRANSPORT_FAILURE_TYPE",
    "cap_hit",
    "loop_detected",
    "parse_tool_calls",
    "run_one_item",
    "run_one_model",
    "tool_parse_mode",
]


def parse_tool_calls(content: str) -> list[dict[str, Any]] | None:
    """Parse one content-embedded tool call, or ``None`` when there is no unambiguous one.

    Exactly two shapes are accepted: a fenced ```json`` object and a ``<tool_call>`` tag object,
    each carrying a ``name`` key. A bare JSON object, an array, prose and a malformed block are all
    ``None``: acquisition must not guess.
    """
    if not isinstance(content, str):
        return None
    payload = _object_from(content, _FENCED_JSON)
    if payload is None:
        payload = _object_from(content, _TOOL_CALL_TAG)
    if payload is None:
        return None
    name = payload.get("name")
    if not isinstance(name, str) or not name:
        return None
    return [{"type": "function", "function": {"name": name, "arguments": payload.get("arguments")}}]


def tool_parse_mode(native: Any, fallback: Any) -> str:
    """Return ``native``, ``fallback`` or ``none`` -- the design's three acquisition modes."""
    if isinstance(native, list) and native:
        return "native"
    if isinstance(fallback, list) and fallback:
        return "fallback"
    return "none"


def cap_hit(record: dict[str, Any], output_token_cap: int) -> bool:
    """Return whether the generation was truncated at the output cap.

    ``finish_reason == "length"`` and ``completion_tokens >= output_token_cap``. A missing count or
    cap is ``False``: an unmeasured truncation is not a measured one.
    """
    if record.get("finish_reason") != "length":
        return False
    completion = record.get("completion_tokens")
    if not _is_number(completion) or not _is_number(output_token_cap):
        return False
    return completion >= output_token_cap


def loop_detected(response: str) -> dict[str, Any]:
    """Observe a loop in a finished response, post-hoc; never claim it was stopped.

    ``OutputLoopDetector`` is the tree's one detector, fed once with the whole non-streaming
    response. The returned keys are the record's: ``loop_detected`` and ``loop_excerpt``.
    """
    detector = OutputLoopDetector()
    detector.feed((response or "").encode("utf-8"))
    match = detector.match
    return {
        "loop_detected": match is not None,
        "loop_excerpt": match.excerpt if match is not None else None,
    }


def run_one_item(
    session: ServerSession,
    task: dict[str, Any],
    *,
    timeout_seconds: int,
    model_alias: str,
    checkpoint_path: Path,
    key: checkpoint.ResumeKey,
    run_id: str,
) -> dict[str, Any]:
    """Generate one item, record it durably, and restart the server only after that.

    On success the record is ``status: "generated"`` with the scorer's four-key measurement (and
    the cap-hit override). On any exception the record is ``status: "failed"``, ``correct: False``
    and a transport ``failure_type``; the scorer is never consulted for a failure. Either way the
    record is appended and fsynced before anything else, and only a failed item restarts the server.
    """
    started = time.monotonic()
    try:
        generated = worker.generate_one(session.base_url, task, timeout_seconds, model_alias)
    except Exception as exc:
        record = _failure_record(
            task, exc, round(time.monotonic() - started, 3), key=key, run_id=run_id
        )
        checkpoint.append_record(checkpoint_path, record)
        session.restart()
        return record
    record = _generated_record(task, generated, key=key, run_id=run_id)
    checkpoint.append_record(checkpoint_path, record)
    return record


def run_one_model(
    model: Path,
    tasks: list[dict[str, Any]],
    run_dir: Path,
    settings: dict[str, Any],
    key: checkpoint.ResumeKey,
    run_id: str,
    *,
    consecutive_failure_limit: int,
    progress: Callable[[str], None] = print,
    available_ram_pre_gib: float | None = None,
) -> dict[str, Any]:
    """Run one model's pending items in suite order and return its model block.

    Completed items are re-reported from the checkpoint, never re-measured. The sampler starts
    before the first item and the temperature is read before the server starts. ``consecutive
    failure_limit`` consecutive ``failed`` items abort the model -- ``status:
    "aborted_after_failures"`` with the reason recorded -- while every item it did complete stays in
    the block. ``model.json`` and ``resource.json`` are written through ``checkpoint.write_json``
    and both carry ``scoring.artifact_marker()``.

    ``available_ram_pre_gib`` is the pre-run ``MemAvailable`` the runner's contention check consumed
    for this model (§9.7); it is recorded verbatim and defaults to ``None`` when a caller has no
    such reading, never to a fabricated ``0.0``.
    """
    model = Path(model)
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_path = run_dir / checkpoint.CHECKPOINT_NAME
    alias = settings.get("alias") or external.model_id(model)
    sampling = settings.get("sampling")
    server_flags = settings.get("server_flags")
    started = time.monotonic()

    completed = checkpoint.completed_task_ids(checkpoint_path, key)
    existing = _records_by_id(checkpoint_path)
    records: dict[str, dict[str, Any]] = {
        task["id"]: existing[task["id"]]
        for task in tasks
        if task["id"] in completed and task["id"] in existing
    }
    pending = [task for task in tasks if task["id"] not in records]

    cpu_start: float | None = None
    cpu_start_label: str | None = None
    cpu_end: float | None = None
    cpu_end_label: str | None = None
    telemetry_record = _empty_telemetry()
    server_settings: dict[str, Any] | None = None
    session: ServerSession | None = None
    sampler: PidSampler | None = None
    model_error: str | None = None
    incident: str | None = None
    aborted = False

    try:
        if pending:
            cpu_start, cpu_start_label = cpu_temperature_c()
            port = external.reserve_port()
            session = ServerSession(
                model,
                alias,
                port,
                settings.get("context", 4096),
                settings.get("threads", 4),
                run_dir / checkpoint.SERVER_LOG_NAME,
                cache_prompt=settings.get("cache_prompt", True),
                load_mode=settings.get("load_mode", DEFAULT_LOAD_MODE),
                sampling=sampling,
                server_flags=server_flags,
            )
            session.start()
            sampler = PidSampler(session.pid)
            sampler.start()
            consecutive = 0
            for task in pending:
                run_task = {**task, "sampling": sampling} if sampling is not None else task
                record = run_one_item(
                    session,
                    run_task,
                    timeout_seconds=settings.get("task_timeout_seconds", DEFAULT_TASK_TIMEOUT_SECONDS),
                    model_alias=alias,
                    checkpoint_path=checkpoint_path,
                    key=key,
                    run_id=run_id,
                )
                records[task["id"]] = record
                progress(f"[{alias}] {task['id']}: {record['status']}")
                if record.get("status") == "failed":
                    consecutive += 1
                    if consecutive >= consecutive_failure_limit:
                        aborted = True
                        incident = f"aborted after {consecutive} consecutive item failures"
                        break
                else:
                    consecutive = 0
    except Exception as exc:
        model_error = str(exc)
        progress(f"[{alias}] model failed: {model_error}")
    finally:
        if sampler is not None:
            try:
                telemetry_record = asdict(sampler.stop())
            except Exception as exc:
                incident = incident or f"telemetry sampler failed: {exc}"
        if session is not None:
            try:
                session.stop()
            except Exception as exc:
                incident = incident or f"server stop failed: {exc}"
        if pending:
            cpu_end, cpu_end_label = cpu_temperature_c()
        if session is not None:
            try:
                server_settings = session.settings()
            except Exception:
                server_settings = None

    items = [records[task["id"]] for task in tasks if task["id"] in records]
    items_completed = len(items)
    items_failed = sum(1 for record in items if record.get("status") == "failed")
    if aborted:
        status = "aborted_after_failures"
    elif model_error is not None:
        status = "failed"
    elif len(items) == len(tasks):
        status = "completed"
    else:
        status = "partial"
    error = model_error if model_error is not None else incident

    resource = {
        "model_id": alias,
        "model_file": model.name,
        "model_path": str(model.resolve()),
        "model_sha256": key.model_fingerprint,
        "model_fingerprint": key.model_fingerprint,
        "manifest_digest": key.manifest_digest,
        "settings_fingerprint": key.settings_fingerprint,
        "run_id": run_id,
        "status": status,
        "error": error,
        "cpu_temp_start_c": cpu_start,
        "cpu_temp_start_sensor": cpu_start_label,
        "cpu_temp_end_c": cpu_end,
        "cpu_temp_end_sensor": cpu_end_label,
        # §9.7's flat telemetry fields, one spelling per value: the sampler's summary is written at
        # the top level, never nested under a second name for the same measurement.
        "peak_rss_gib": telemetry_record["peak_rss_gib"],
        "swap_in_gib": telemetry_record["swap_in_gib"],
        "swap_out_gib": telemetry_record["swap_out_gib"],
        "available_ram_gib": telemetry_record["available_ram_gib"],
        "sample_count": telemetry_record["sample_count"],
        "available_ram_pre_gib": available_ram_pre_gib,
        "items_completed": items_completed,
        "items_failed": items_failed,
        "wall_seconds": round(time.monotonic() - started, 3),
        "max_context_used_tokens": _max_context_used(items),
        "cooldown_seconds": settings.get("cooldown_seconds"),
        "server_settings": server_settings,
        "scoring": scoring.artifact_marker(),
    }
    checkpoint.write_json(run_dir / checkpoint.MODEL_JSON_NAME, _model_json(model, alias, key, run_id))
    checkpoint.write_json(run_dir / checkpoint.RESOURCE_NAME, resource)
    return {**resource, "items": items}


def _generated_record(
    task: dict[str, Any],
    generated: dict[str, Any],
    *,
    key: checkpoint.ResumeKey,
    run_id: str,
) -> dict[str, Any]:
    """Build the success record: the scorer's measurement, the acquisition mode, and the cap rule."""
    response = generated.get("response") or ""
    native = generated.get("tool_calls")
    fallback = None
    if not (isinstance(native, list) and native) and task.get("tools"):
        fallback = parse_tool_calls(response)
    score = scoring.score_item(task["suite"], task, response)
    record = {
        "task_id": task["id"],
        "suite": task.get("suite"),
        "status": "generated",
        "response": response,
        "correct": score["correct"],
        "failure_type": score["failure_type"],
        "parsed_answer": score.get("parsed_answer"),
        "expected_answer": score.get("expected_answer"),
        "elapsed_seconds": generated.get("elapsed_seconds"),
        "prompt_tokens": generated.get("prompt_tokens"),
        "completion_tokens": generated.get("completion_tokens"),
        "prompt_tokens_per_second": generated.get("prompt_tokens_per_second"),
        "generation_tokens_per_second": generated.get("generation_tokens_per_second"),
        "tool_parse_mode": tool_parse_mode(native, fallback),
        "manifest_digest": key.manifest_digest,
        "model_fingerprint": key.model_fingerprint,
        "settings_fingerprint": key.settings_fingerprint,
        "run_id": run_id,
        "stratum": task.get("stratum"),
        "cache_n": _cache_n(generated.get("timings")),
        "finish_reason": generated.get("finish_reason"),
        "output_token_cap": task.get("output_token_cap"),
        "cap_hit": False,
        **loop_detected(response),
    }
    cap = task.get("output_token_cap")
    if cap is not None and cap_hit(record, cap):
        record["cap_hit"] = True
        record["correct"] = False
        record["failure_type"] = CAP_FAILURE_TYPE
    return record


def _failure_record(
    task: dict[str, Any],
    exc: Exception,
    elapsed_seconds: float,
    *,
    key: checkpoint.ResumeKey,
    run_id: str,
) -> dict[str, Any]:
    """Build the transport-failure record: wrong, its cause named, and no scorer consulted."""
    return {
        "task_id": task["id"],
        "suite": task.get("suite"),
        "status": "failed",
        "response": "",
        "correct": False,
        "failure_type": TRANSPORT_FAILURE_TYPE,
        "parsed_answer": None,
        "expected_answer": None,
        "error": str(exc)[:2000],
        "elapsed_seconds": elapsed_seconds,
        "prompt_tokens": None,
        "completion_tokens": None,
        "prompt_tokens_per_second": None,
        "generation_tokens_per_second": None,
        "tool_parse_mode": "none",
        "manifest_digest": key.manifest_digest,
        "model_fingerprint": key.model_fingerprint,
        "settings_fingerprint": key.settings_fingerprint,
        "run_id": run_id,
        "stratum": task.get("stratum"),
        "cache_n": None,
        "finish_reason": None,
        "output_token_cap": task.get("output_token_cap"),
        "cap_hit": False,
        "loop_detected": False,
        "loop_excerpt": None,
    }


def _model_json(
    model: Path, alias: str, key: checkpoint.ResumeKey, run_id: str
) -> dict[str, Any]:
    """Return the identity artifact: what this model is and which run measured it."""
    return {
        "model_id": alias,
        "model_file": model.name,
        "model_path": str(model.resolve()),
        "model_sha256": key.model_fingerprint,
        "model_fingerprint": key.model_fingerprint,
        "manifest_digest": key.manifest_digest,
        "settings_fingerprint": key.settings_fingerprint,
        "run_id": run_id,
        "scorer_version": scoring.SCORER_VERSION,
        "checker_version": scoring.CHECKER_VERSION,
        "scoring": scoring.artifact_marker(),
    }


def _object_from(content: str, pattern: re.Pattern) -> dict[str, Any] | None:
    """Return the JSON object inside one fenced/tagged block, or ``None``."""
    match = pattern.search(content)
    if match is None:
        return None
    try:
        value = json.loads(match.group(1))
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def _records_by_id(path: Path) -> dict[str, dict[str, Any]]:
    """Return the checkpoint's records keyed by task id (last write wins)."""
    records: dict[str, dict[str, Any]] = {}
    for record in checkpoint.load_jsonl(path):
        task_id = record.get("task_id")
        if isinstance(task_id, str):
            records[task_id] = record
    return records


def _cache_n(timings: Any) -> int | None:
    """Return ``timings.cache_n`` when it is a count, else ``None``."""
    if isinstance(timings, dict):
        value = timings.get("cache_n")
        if isinstance(value, int) and not isinstance(value, bool):
            return value
    return None


def _max_context_used(items: list[dict[str, Any]]) -> int | None:
    """Return the largest ``prompt_tokens + completion_tokens`` over the items, or ``None``."""
    totals = [
        record["prompt_tokens"] + record["completion_tokens"]
        for record in items
        if _is_number(record.get("prompt_tokens")) and _is_number(record.get("completion_tokens"))
    ]
    return max(totals) if totals else None


def _empty_telemetry() -> dict[str, Any]:
    """Return the absent-telemetry block: every measurement ``None``, never a fabricated zero."""
    return {
        "peak_rss_gib": None,
        "swap_in_gib": None,
        "swap_out_gib": None,
        "available_ram_gib": None,
        "sample_count": 0,
    }


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)
