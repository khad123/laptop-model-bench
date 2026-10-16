"""The capability sweep: preflight, per-model contention, split hashing, aborts and identity.

This module runs every selected model's three suites, one model at a time, in a fixed sorted order,
and writes only what the design says it may:

**One discovery implementation (R69).** :func:`discover_models` is the single owner of "which models
exist": every ``*.gguf`` under the hub, a projector dropped by the substring rule
``"mmproj" in name.lower()`` (the prefix test admitted ``Ministral-3-...-mmproj.gguf`` and reported
19 names where §20 requires 18), de-duplicated by resolved path, sorted by
``(external.model_id(p), p.name)``. It deliberately applies no exclusion list -- the models excluded
from *interactive benchmark comparisons* are still measured -- and
``fetch_capability_suite_data.discover_model_names`` is a thin adapter over it, so there is exactly
one answer to the question.

**Preflight, once per sweep** (§9.3 step 1, §9.5, §9.6). :func:`preflight` reads ``/proc/meminfo``
**once** and passes that one reading to the frozen :func:`run_clean_baseline.check_contention`; it
guards the full recorded model set through :func:`run_clean_baseline.guard_unchanged` with
``force=False`` (there is no ``--force``); it loads and verifies the frozen items; it checks the
free-disk floor (:data:`MIN_FREE_GIB`); and it prints the plan through
:func:`capability_suite.report.plan_lines`. ``--dry-run`` writes nothing because preflight writes
nothing.

**Per model, in the fixed sorted order** (§9.3 step 2). One ``/proc/meminfo`` read is taken and the
recorded ``available_ram_pre_gib`` *is* the reading the contention check consumed -- a second read
would let the recorded number differ from the number that caused a refusal. A refusal records
``refused_contended`` with the reading and the message, is retried on resume, and three consecutive
refusals abort the sweep as ``aborted_contended`` with the process-to-close message. Then only that
model's file is re-hashed (``external.sha256_file``) against its recorded ``model_sha256``; a
mismatch aborts that model before a single item is generated, names both digests, and does not stop
the sweep. Then :func:`capability_suite.checkpoint.repair_truncated_tail` and
:func:`capability_suite.checkpoint.resume_or_create` refuse a mismatched resume rather than blending
two runs. Finally :func:`capability_suite.engine.run_one_model` runs the items, and the cooldown is
recorded whether or not the sleep ran.

**The per-model sampling override (R68).** :data:`PER_MODEL_SAMPLING` names the two models §20
re-tests with Liquid's corrected sampling. :func:`effective_settings` returns the run's base settings
with that ``sampling`` entry set for a named model and **no** ``sampling`` key at all otherwise, so a
model with no override fingerprints exactly as it did before the ruling. One model's effective
settings drive three things that must agree: the server argv (the engine already applies
``settings["sampling"]``), the ``settings_fingerprint`` recorded in each of its item records, and the
:class:`capability_suite.checkpoint.ResumeKey` -- so a model can never resume across two sampling
configurations.

**The per-model server flags (R64, generalised).** :data:`PER_MODEL_SERVER_FLAGS` names the models
whose generation the frozen profile would lose to ``reasoning_content`` (Jamba and Ministral; Gemma
stays broken). :func:`effective_settings` adds a ``server_flags`` entry for a named model and **no**
``server_flags`` key otherwise -- the same seam as ``sampling``, so a model with no override keeps a
byte-identical :func:`settings_fingerprint` and the same three things still agree: the argv the
engine builds, the recorded fingerprint and the resume key.

**Run identity (§8.1).** ``suite_digest`` is the comparability key and ``manifest_digest`` the resume
key; ``run_id`` is minted by :func:`dashboard.identity.mint_run_id` and persisted, so a resumed run
reuses its recorded id and never mints a second one. The pilot's smaller counts are a different run,
because the effective counts are part of ``settings_fingerprint`` and of ``suite_digest``.

**Every write merges (R50).** ``run.json`` and the protocol manifest both merge their ``models``
provenance through :func:`run_clean_baseline.merge_provenance`, so a subset re-run never truncates
another model's provenance. ``started_at`` is the only wall-clock value and never enters
``suite_digest`` or ``comparable_group``.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path
from typing import Any, Callable

if __package__ in (None, ""):  # run as ``python3 scripts/capability_suite/runner.py``
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import external_benchmark_runner as external
import run_clean_baseline
from capability_suite import checkpoint, data, engine, manifest, report, telemetry
from dashboard import identity
from run_clean_baseline import (
    CONTENTION_MIN_AVAILABLE_GIB,
    RunError,
    available_gib,
    check_contention,
    guard_unchanged,
    merge_provenance,
    model_entry,
)

DEFAULT_RESULTS_ROOT = Path("results")
DEFAULT_THREADS = 4
DEFAULT_CONTEXT = 4096
DEFAULT_TASK_TIMEOUT = 600
DEFAULT_COOLDOWN_SECONDS = 60
DEFAULT_CONSECUTIVE_FAILURES = 5
#: §9.5: three consecutive pre-run refusals mean the machine is contended, not the model.
CONSECUTIVE_REFUSALS_ABORT = 3
#: §9.1: the sweep refuses rather than filling the disk.
MIN_FREE_GIB = 2.0
GIBI = 1024 ** 3

#: The two models §20 re-tests with Liquid's corrected sampling, keyed by model **file name**:
#: the same three values, so their re-test is a controlled change rather than a re-roll.
PER_MODEL_SAMPLING: dict[str, dict[str, Any]] = {
    "jamba-reasoning-3b-Q4_K_M.gguf": {
        "temperature": 0.1,
        "top_k": 50,
        "repetition_penalty": 1.05,
    },
    "LFM2.5-1.2B-Thinking-Q4_K_M.gguf": {
        "temperature": 0.1,
        "top_k": 50,
        "repetition_penalty": 1.05,
    },
}

#: The two models whose whole generation lands in ``reasoning_content`` under the frozen profile,
#: keyed by model **file name**. ``--reasoning-format none`` makes llama.cpp return it in
#: ``content`` instead, which is what the frozen protocol reads. Gemma is deliberately absent: its
#: raw ``/v1/completions`` output is empty too, so no server flag can rescue it.
PER_MODEL_SERVER_FLAGS: dict[str, tuple[str, ...]] = {
    "jamba-reasoning-3b-Q4_K_M.gguf": ("--reasoning-format", "none"),
    "Ministral-3-3B-Reasoning-2512-Q4_K_M.gguf": ("--reasoning-format", "none"),
}

#: The statuses a model block may carry when it did not complete.
REFUSED_STATUS = "refused_contended"
FILE_CHANGED_STATUS = "aborted_file_changed"
RUN_INCOMPLETE_STATUS = "incomplete"
RUN_COMPLETED_STATUS = "completed"
RUN_ABORTED_STATUS = "aborted_contended"

__all__ = [
    "CONSECUTIVE_REFUSALS_ABORT",
    "DEFAULT_CONSECUTIVE_FAILURES",
    "DEFAULT_CONTEXT",
    "DEFAULT_COOLDOWN_SECONDS",
    "DEFAULT_RESULTS_ROOT",
    "DEFAULT_TASK_TIMEOUT",
    "DEFAULT_THREADS",
    "MIN_FREE_GIB",
    "PER_MODEL_SAMPLING",
    "PER_MODEL_SERVER_FLAGS",
    "build_parser",
    "build_settings",
    "check_contention",
    "choose_models",
    "discover_models",
    "effective_settings",
    "main",
    "preflight",
    "protocol_dir",
    "resolve_run_id",
    "run_sweep",
]


def discover_models(hub: Path | None = None) -> tuple[Path, ...]:
    """Return every non-projector ``*.gguf`` under the hub, in one fixed sorted order (R69).

    The projector rule is the substring test (``"mmproj" in name.lower()``), not a prefix test: the
    prefix test admitted ``Ministral-3-3B-Reasoning-2512-BF16-mmproj.gguf``. No exclusion list is
    applied, because ``model_exclusions`` omits models from *interactive comparisons*, not from
    measurement. Duplicates are removed by resolved path and the order is
    ``(external.model_id(p), p.name)``, so two calls over two filesystem orders give one order.
    """
    root = Path(hub) if hub is not None else Path(
        os.environ.get("HF_HUB_CACHE", str(Path.home() / ".cache" / "huggingface" / "hub"))
    )
    if not root.is_dir():
        return ()
    found: dict[str, Path] = {}
    for path in sorted(root.rglob("*.gguf")):
        if "mmproj" in path.name.lower():
            continue
        try:
            resolved = path.resolve(strict=True)
        except OSError:
            continue
        if resolved.is_file():
            found[str(resolved)] = path
    return tuple(sorted(found.values(), key=lambda item: (external.model_id(item), item.name)))


def choose_models(
    selectors: list[str], all_models: bool, available: tuple[Path, ...]
) -> list[Path]:
    """Return the selected models in the fixed available order, refusing every ambiguity.

    ``--all`` and ``--models`` together refuse, no selector at all refuses, a selector matching no
    model refuses, and a selector matching two models refuses by naming both: an ambiguous selector
    must not silently measure one of two models (R43).
    """
    available = list(available)
    if all_models:
        if selectors:
            raise ValueError("Use --all or --models, not both")
        return available
    if not selectors:
        raise ValueError("Select at least one model with --models, or pass --all")
    chosen: list[Path] = []
    for selector in selectors:
        matches = [path for path in available
                   if selector == path.name or selector.lower() in path.name.lower()]
        if not matches:
            raise ValueError(f"No model matches {selector!r}")
        if len(matches) > 1:
            names = ", ".join(path.name for path in matches)
            raise ValueError(f"{selector!r} matches {len(matches)} models: {names}")
        if matches[0] not in chosen:
            chosen.append(matches[0])
    return [path for path in available if path in chosen]


def effective_settings(model: Path | str, settings: dict[str, Any]) -> dict[str, Any]:
    """Return a model's effective settings: the base settings plus its overrides (R68).

    A model the table does not name gets **no** ``sampling`` and **no** ``server_flags`` key at
    all -- not ``None`` -- so its ``settings_fingerprint`` is byte-identical to what it would have
    been before the ruling.
    """
    name = Path(model).name
    effective = dict(settings)
    sampling = PER_MODEL_SAMPLING.get(name)
    if sampling is None:
        effective.pop("sampling", None)
    else:
        effective["sampling"] = dict(sampling)
    server_flags = PER_MODEL_SERVER_FLAGS.get(name)
    if server_flags is None:
        effective.pop("server_flags", None)
    else:
        effective["server_flags"] = list(server_flags)
    return effective


def build_settings(args: argparse.Namespace, counts: dict[str, int]) -> dict[str, Any]:
    """Return the run's base settings, including the effective per-suite counts (resolution 4).

    The counts are inside the settings on purpose: they are what makes the pilot's ten-item run a
    different run from the frozen sixty-item sweep. ``sampling`` is deliberately absent -- it is a
    per-model override, applied by :func:`effective_settings`, never a base setting.
    """
    return {
        "context": args.context,
        "threads": args.threads,
        "task_timeout_seconds": args.task_timeout,
        "cooldown_seconds": args.cooldown,
        "consecutive_failures": args.consecutive_failures,
        "counts": {name: counts[name] for name in sorted(counts)},
    }


def protocol_dir(results_root: Path) -> Path:
    """Return the protocol's directory: ``<results_root>/<protocol_version>``."""
    return Path(results_root) / manifest.PROTOCOL_VERSION


def resolve_run_id(
    protocol: Path, suite: str, settings_fp: str, *, resume: bool
) -> str:
    """Return the run id for one ``(suite_digest, settings_fingerprint)`` pair.

    Under ``--resume`` an existing run whose manifest records the same pair and whose ``run.json``
    status is not ``completed`` is reused -- **minting nothing**, so a resumed run keeps its recorded
    id. Without ``--resume`` an existing run for the same pair is a ``FileExistsError``: two runs of
    one protocol must never be silently blended. Only when no run matches is a new id minted, through
    :func:`dashboard.identity.mint_run_id`.
    """
    protocol = Path(protocol)
    identities = identity.read_run_identities(protocol)
    recorded = [item.run_id for item in identities if item.run_id]
    for item in identities:
        if not item.run_id or item.error:
            continue
        payload = _load_json(Path(item.path))
        if payload.get("suite_digest") != suite or payload.get("settings_fingerprint") != settings_fp:
            continue
        path = Path(item.path).parent
        if resume:
            status = _load_json(path / checkpoint.RUN_JSON_NAME).get("status")
            if status != RUN_COMPLETED_STATUS:
                return item.run_id
        else:
            raise FileExistsError(
                f"a run of this protocol and settings already exists at {path}; "
                f"pass --resume to continue it"
            )
    return identity.mint_run_id(suite, settings_fp, recorded)


def preflight(
    models: list[Path],
    manifest_payload: dict[str, Any],
    run_json_path: Path,
    *,
    progress: Callable[[str], None] = print,
    settings: dict[str, Any] | None = None,
    run_id: str | None = None,
    threshold: float = CONTENTION_MIN_AVAILABLE_GIB,
) -> dict[str, Any]:
    """Check everything a sweep needs before its first model, and print the plan (§9.3 step 1).

    The frozen items are verified (``manifest.validate_manifest`` and ``data.materialize_tasks``),
    ``/proc/meminfo`` is read exactly once and that one reading is what the contention check
    consumes, the full recorded model set is guarded with ``force=False``, the free-disk floor is
    checked, and :func:`capability_suite.report.plan_lines` is printed. Nothing is written.
    """
    manifest_path = Path(manifest.MANIFEST_PATH)
    items_path = Path(manifest.ITEMS_PATH)
    if not manifest_path.is_file() or not items_path.is_file():
        raise RunError(
            "the frozen capability-suite items are absent; run "
            "`python3 scripts/fetch_capability_suite_data.py --download` first"
        )
    manifest.validate_manifest(manifest_payload)
    settings = dict(settings or {})
    subsampled = manifest.subsample_manifest(manifest_payload, settings.get("counts") or {})
    tasks = _materialize_tasks(subsampled, manifest_payload, items_path)

    meminfo = telemetry.read_meminfo()
    available = available_gib(meminfo)
    refusal = check_contention(available, threshold)
    if refusal is not None:
        raise RunError(refusal)

    run_json_path = Path(run_json_path)
    guard_unchanged(_load_json(run_json_path), [model_entry(path) for path in models], False)

    disk_free_bytes = _free_bytes(run_json_path.parent)
    if disk_free_bytes is None:
        raise RunError(
            "cannot read the free disk space where the run writes, so the "
            f"{MIN_FREE_GIB} GiB floor cannot be verified"
        )
    if disk_free_bytes < MIN_FREE_GIB * GIBI:
        raise RunError(
            f"only {disk_free_bytes / GIBI:.2f} GiB free where the run writes, below the "
            f"{MIN_FREE_GIB} GiB floor"
        )

    settings = dict(settings or {})
    run_id = run_id if run_id is not None else run_json_path.parent.name
    results_root = run_json_path.parents[3] if len(run_json_path.parents) > 3 else run_json_path.parent
    progress(f"results root: {results_root}")
    progress(f"run directory: {run_json_path.parent}")
    for line in report.plan_lines(subsampled, tasks, tuple(models), settings, run_id,
                                  disk_free_bytes, available):
        progress(line)
    return {
        "tasks": tasks,
        "available_gib": available,
        "disk_free_bytes": disk_free_bytes,
        "meminfo": meminfo,
    }


def run_sweep(
    models: list[Path],
    manifest_payload: dict[str, Any],
    settings: dict[str, Any],
    counts: dict[str, int],
    results_root: Path,
    *,
    resume: bool,
    progress: Callable[[str], None] = print,
    threshold: float = CONTENTION_MIN_AVAILABLE_GIB,
) -> dict[str, Any]:
    """Run every model's suites, in the fixed order, returning the sweep's model blocks.

    See the module docstring for the per-model order. Every model is present in the returned
    ``models`` list whatever its status -- completed, partial, failed, aborted_after_failures,
    refused_contended or aborted_file_changed -- because a dropped model is a silent gap.
    """
    models = [Path(path) for path in models]
    results_root = Path(results_root)
    if not models:
        raise RunError(
            "no models were selected, so there is nothing to measure; name one with --models or "
            "check that the hub holds a non-mmproj *.gguf"
        )
    settings = dict(settings)
    requested = {name: counts[name] for name in counts}
    if isinstance(settings.get("counts"), dict):
        if dict(settings["counts"]) != requested:
            raise ValueError("settings['counts'] disagrees with the run's counts")
    else:
        settings["counts"] = requested

    protocol = protocol_dir(results_root)
    subsampled = manifest.subsample_manifest(manifest_payload, counts)
    suite_digest = manifest.suite_digest(subsampled)
    comparable_group = manifest.comparable_group(subsampled)
    manifest_digest = manifest.manifest_digest(subsampled)
    settings_fingerprint = checkpoint.settings_fingerprint(settings)
    run_id = resolve_run_id(protocol, suite_digest, settings_fingerprint, resume=resume)

    run_dir = protocol / identity.RUNS_DIR / run_id
    run_json_path = run_dir / checkpoint.RUN_JSON_NAME
    readings = preflight(models, manifest_payload, run_json_path, progress=progress,
                         settings=settings, run_id=run_id, threshold=threshold)
    tasks = readings["tasks"]

    existing_run = _load_json(run_json_path)
    started_at = existing_run.get("started_at") or run_clean_baseline.utc_now()
    entries = [model_entry(path) for path in models]

    checkpoint.write_json(run_dir / checkpoint.RUN_MANIFEST_NAME, {
        "run_id": run_id,
        "manifest_digest": manifest_digest,
        "suite_digest": suite_digest,
        "comparable_group": comparable_group,
        "protocol_version": manifest.PROTOCOL_VERSION,
        "settings": settings,
        "settings_fingerprint": settings_fingerprint,
        "models": merge_provenance(_load_json(run_dir / checkpoint.RUN_MANIFEST_NAME).get("models") or [], entries),
        # the counts actually drawn (never a requested count the frozen set could not supply)
        "counts": _drawn_counts(subsampled),
        "started_at": started_at,
    })
    _write_protocol_manifest(protocol, run_id, entries)
    _write_run_json(run_json_path, run_id, suite_digest, comparable_group, settings_fingerprint,
                    entries, [], readings, RUN_INCOMPLETE_STATUS, started_at)

    blocks: list[dict[str, Any]] = []
    refusals: list[dict[str, Any]] = []
    consecutive_refusals = 0
    aborted_contended = False
    for index, model in enumerate(models):
        last = index == len(models) - 1
        meminfo = telemetry.read_meminfo()
        available = available_gib(meminfo)
        refusal = check_contention(available, threshold)
        if refusal is not None:
            consecutive_refusals += 1
            refusals.append({"model_file": model.name, "available_ram_pre_gib": available,
                             "message": refusal})
            blocks.append(_block(model, REFUSED_STATUS, error=refusal, run_id=run_id,
                                 available_ram_pre_gib=available))
            progress(f"[{model.name}] refused: {refusal}")
            _write_run_json(run_json_path, run_id, suite_digest, comparable_group,
                            settings_fingerprint, entries, refusals, readings,
                            RUN_INCOMPLETE_STATUS, started_at)
            if consecutive_refusals >= CONSECUTIVE_REFUSALS_ABORT:
                aborted_contended = True
                progress(
                    f"aborting: {consecutive_refusals} consecutive refusals; close the process "
                    f"named above and re-run"
                )
                break
            continue
        consecutive_refusals = 0

        model_key = external.model_id(model)
        model_dir = run_dir / model_key
        try:
            model_dir.mkdir(parents=True, exist_ok=True)
            digest = external.sha256_file(model)
        except OSError as exc:
            # a model moved or a cache pruned mid-sweep aborts *this model*, never the sweep
            message = f"filesystem error for {model.name}: {exc}"
            blocks.append(_block(model, "failed", error=message, run_id=run_id,
                                 available_ram_pre_gib=available))
            progress(f"[{model.name}] {message}")
            _write_run_json(run_json_path, run_id, suite_digest, comparable_group,
                            settings_fingerprint, entries, refusals, readings,
                            RUN_INCOMPLETE_STATUS, started_at)
            continue

        model_settings = effective_settings(model, settings)
        model_fingerprint = checkpoint.settings_fingerprint(model_settings)
        expected = {
            "model_id": model_key,
            "model_file": model.name,
            "model_path": str(model.resolve()),
            "model_sha256": digest,
            "model_fingerprint": digest,
            "manifest_digest": manifest_digest,
            "settings_fingerprint": model_fingerprint,
            "run_id": run_id,
        }
        recorded = _load_json(model_dir / checkpoint.MODEL_JSON_NAME)
        previous = recorded.get("model_sha256")
        if isinstance(previous, str) and previous and previous != digest:
            message = (
                f"{model.name} has changed since it was recorded (sha256 {previous} -> {digest}); "
                f"refusing to measure it, because its recorded measurements would then be presented "
                f"under a different file's digest"
            )
            blocks.append(_block(model, FILE_CHANGED_STATUS, error=message, run_id=run_id,
                                 available_ram_pre_gib=available,
                                 model_sha256_recorded=previous, model_sha256_on_disk=digest))
            progress(f"[{model.name}] {message}")
            _write_run_json(run_json_path, run_id, suite_digest, comparable_group,
                            settings_fingerprint, entries, refusals, readings,
                            RUN_INCOMPLETE_STATUS, started_at)
            continue

        key = checkpoint.ResumeKey(
            manifest_digest=manifest_digest,
            model_fingerprint=digest,
            settings_fingerprint=model_fingerprint,
        )
        checkpoint_path = model_dir / checkpoint.CHECKPOINT_NAME
        try:
            # the resume path: a mismatched resume (or a corrupt interior checkpoint line found
            # repairing the tail) is a refusal to start, never downgraded to a per-model failure
            checkpoint.repair_truncated_tail(checkpoint_path)
            checkpoint.resume_or_create(model_dir / checkpoint.MODEL_JSON_NAME, expected,
                                        what=model_key)
        except ValueError:
            raise
        except OSError as exc:
            block = _block(model, "failed", error=f"filesystem error for {model.name}: {exc}",
                           run_id=run_id, available_ram_pre_gib=available)
            progress(f"[{model.name}] filesystem error: {exc}")
        except Exception as exc:
            block = _block(model, "failed", error=str(exc), run_id=run_id,
                           available_ram_pre_gib=available)
            progress(f"[{model.name}] model failed: {exc}")
        else:
            try:
                block = engine.run_one_model(
                    model, tasks, model_dir, model_settings, key, run_id,
                    consecutive_failure_limit=settings.get("consecutive_failures",
                                                           DEFAULT_CONSECUTIVE_FAILURES),
                    progress=progress,
                    available_ram_pre_gib=available,
                )
            except Exception as exc:
                # an engine-raised failure -- a ValueError from a corrupt checkpoint included --
                # fails *this model* loudly and the sweep continues (exit 1, never 2)
                block = _block(model, "failed", error=str(exc), run_id=run_id,
                               available_ram_pre_gib=available)
                progress(f"[{model.name}] model failed: {exc}")
        block = dict(block)
        block.setdefault("model_file", model.name)
        block["model_key"] = model_key
        blocks.append(block)
        _write_run_json(run_json_path, run_id, suite_digest, comparable_group,
                        settings_fingerprint, entries, refusals, readings,
                        RUN_INCOMPLETE_STATUS, started_at)
        if not last:
            time.sleep(settings.get("cooldown_seconds", DEFAULT_COOLDOWN_SECONDS) or 0)

    if aborted_contended:
        status = RUN_ABORTED_STATUS
    elif len(blocks) == len(models) and all(
            block.get("status") == RUN_COMPLETED_STATUS for block in blocks):
        status = RUN_COMPLETED_STATUS
    else:
        status = RUN_INCOMPLETE_STATUS
    _write_run_json(run_json_path, run_id, suite_digest, comparable_group, settings_fingerprint,
                    entries, refusals, readings, status, started_at)
    return {
        "run_id": run_id,
        "status": status,
        "models": blocks,
        "refusals": refusals,
        "suite_digest": suite_digest,
        "comparable_group": comparable_group,
        "settings_fingerprint": settings_fingerprint,
        "manifest_digest": manifest_digest,
        "run_dir": str(run_dir),
        "disk_free_bytes": readings["disk_free_bytes"],
        "available_gib": readings["available_gib"],
    }


def build_parser() -> argparse.ArgumentParser:
    """Return the sweep's command line, with every knob the design names."""
    parser = argparse.ArgumentParser(
        description="Run the capability suite across the installed models.",
    )
    parser.add_argument("--models", action="append", default=[],
                        help="a model file name or path; repeat for several models")
    parser.add_argument("--all", action="store_true",
                        help="measure every discovered model")
    parser.add_argument("--resume", action="store_true",
                        help="continue an existing run rather than minting a new one")
    parser.add_argument("--dry-run", action="store_true",
                        help="run preflight and print the plan, then stop without writing")
    parser.add_argument("--results-root", type=Path, default=DEFAULT_RESULTS_ROOT,
                        help=f"the results directory (default: {DEFAULT_RESULTS_ROOT})")
    parser.add_argument("--context", type=int, default=DEFAULT_CONTEXT)
    parser.add_argument("--threads", type=int, default=DEFAULT_THREADS)
    parser.add_argument("--task-timeout", type=int, default=DEFAULT_TASK_TIMEOUT)
    parser.add_argument("--cooldown", type=int, default=DEFAULT_COOLDOWN_SECONDS)
    parser.add_argument("--consecutive-failures", type=int, default=DEFAULT_CONSECUTIVE_FAILURES)
    parser.add_argument("--available-min-gib", type=float, default=CONTENTION_MIN_AVAILABLE_GIB,
                        help="the contention floor on MemAvailable (default: %(default)s)")
    parser.add_argument("--ifeval-items", type=int, default=None)
    parser.add_argument("--mmlu-pro-items", type=int, default=None)
    parser.add_argument("--bfcl-items", type=int, default=None)
    parser.add_argument("--bfcl-irrelevance-items", type=int, default=None)
    parser.add_argument("--pilot-report", action="store_true",
                        help="write the pilot report after the sweep")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the sweep, returning ``0`` on success, ``1`` on a failed model and ``2`` on refusal.

    Exit ``1`` reads failures and not only status (R70): a model that finished ``completed`` but
    failed items, was refused, or aborted all mean the sweep did not do what was asked. Exit ``2``
    is a refusal to start: contested memory, absent frozen items, a mismatched resume or a full
    disk.
    """
    args = build_parser().parse_args(argv)
    try:
        return _run(args)
    except (RunError, FileExistsError, ValueError, OSError) as exc:
        print(f"Refusing to run: {exc}", file=sys.stderr)
        return 2


def _run(args: argparse.Namespace) -> int:
    """Load the frozen contract, resolve the run's identity, then preflight and sweep."""
    if not Path(manifest.MANIFEST_PATH).is_file() or not Path(manifest.ITEMS_PATH).is_file():
        raise RunError(
            "the frozen capability-suite items are absent; run "
            "`python3 scripts/fetch_capability_suite_data.py --download` first"
        )
    frozen = manifest.load_manifest(Path(manifest.MANIFEST_PATH))
    counts = _counts_from_args(args, frozen)
    settings = build_settings(args, counts)
    models = choose_models(args.models, args.all, discover_models())
    if not models:
        # an empty model set is a refusal to start: it must never record a primary run id
        raise RunError(
            "no models were selected, so there is nothing to measure; name one with --models or "
            "check that the hub holds a non-mmproj *.gguf"
        )

    results_root = Path(args.results_root)
    protocol = protocol_dir(results_root)
    # the run's identity is the subsampled run's, so the dry run describes the run it would start
    suite_digest = manifest.suite_digest(manifest.subsample_manifest(frozen, counts))
    settings_fingerprint = checkpoint.settings_fingerprint(settings)
    run_id = resolve_run_id(protocol, suite_digest, settings_fingerprint, resume=args.resume)

    if args.dry_run:
        run_json_path = protocol / identity.RUNS_DIR / run_id / checkpoint.RUN_JSON_NAME
        preflight(models, frozen, run_json_path, progress=print, settings=settings, run_id=run_id,
                  threshold=args.available_min_gib)
        return 0
    result = run_sweep(models, frozen, settings, counts, results_root, resume=args.resume,
                       progress=print, threshold=args.available_min_gib)
    if args.pilot_report:
        # the report is built from the run the sweep just wrote, and lands beside the protocol
        # manifest; ``run_sweep``'s signature is untouched -- the pilot is not a special case
        run_dir = protocol / identity.RUNS_DIR / result["run_id"]
        report.write_pilot_report(
            protocol / "pilot.json",
            report.build_pilot_report(run_dir, frozen, counts, results_root),
        )
    return 1 if _sweep_failed(result) else 0


def _counts_from_args(args: argparse.Namespace, frozen: dict[str, Any]) -> dict[str, int]:
    """Return the effective counts: the manifest's own allocation unless a flag overrides it."""
    recorded = frozen.get("suite_counts") if isinstance(frozen.get("suite_counts"), dict) else {}
    counts: dict[str, int] = {}
    for name, value in (("ifeval", args.ifeval_items), ("mmlu_pro", args.mmlu_pro_items),
                        ("bfcl", args.bfcl_items),
                        ("bfcl_irrelevance", args.bfcl_irrelevance_items)):
        if value is not None:
            counts[name] = value
        else:
            counts[name] = recorded.get(name, manifest.DEFAULT_COUNTS[name])
    return counts


def _sweep_failed(result: dict[str, Any]) -> bool:
    """Return whether the sweep should exit 1: any model that failed, was refused or aborted (R70)."""
    if result.get("status") == RUN_ABORTED_STATUS:
        return True
    for block in result.get("models", []):
        if block.get("status") != RUN_COMPLETED_STATUS:
            return True
        if isinstance(block.get("items_failed"), int) and block["items_failed"] > 0:
            return True
    return False


def _block(model: Path, status: str, *, error: str | None = None, run_id: str | None = None,
           **extra: Any) -> dict[str, Any]:
    """Return a model block for a model that never reached the engine."""
    block = {
        "model_file": model.name,
        "model_key": external.model_id(model),
        "status": status,
        "error": error,
        "items": [],
        "items_completed": 0,
        "items_failed": 0,
        "run_id": run_id,
    }
    block.update(extra)
    return block


def _write_protocol_manifest(protocol: Path, run_id: str, entries: list[dict[str, Any]]) -> None:
    """Write the protocol manifest, recording ``primary_run_id`` once and merging its models."""
    path = protocol / identity.PROTOCOL_MANIFEST
    existing = _load_json(path)
    payload = {
        "protocol": manifest.PROTOCOL,
        "protocol_version": manifest.PROTOCOL_VERSION,
        "primary_run_id": existing.get("primary_run_id") or run_id,
        # A recorded absence, never a read failure: no tolerance is recorded, so every metric is
        # compared exactly.
        "metric_tolerances": {},
        "metric_tolerances_note": "no recorded tolerances: every metric is compared exactly",
        "models": merge_provenance(existing.get("models") or [], entries),
    }
    checkpoint.write_json(path, payload)


def _write_run_json(
    run_json_path: Path,
    run_id: str,
    suite_digest: str,
    comparable_group: str,
    settings_fingerprint: str,
    entries: list[dict[str, Any]],
    refusals: list[dict[str, Any]],
    readings: dict[str, Any],
    status: str,
    started_at: str,
) -> None:
    """Write ``run.json``, merging the model provenance and recording every preflight reading."""
    existing = _load_json(run_json_path)
    payload = {
        "protocol": manifest.PROTOCOL,
        "protocol_version": manifest.PROTOCOL_VERSION,
        "run_id": run_id,
        "status": status,
        "suite_digest": suite_digest,
        "comparable_group": comparable_group,
        "settings_fingerprint": settings_fingerprint,
        "preflight": {"available_ram_pre_gib": readings.get("available_gib"),
                      "meminfo_reads": 1},
        "disk_free_bytes": readings.get("disk_free_bytes"),
        "refusals": list(refusals),
        "models": merge_provenance(existing.get("models") or [], entries),
        "started_at": started_at,
    }
    checkpoint.write_json(run_json_path, payload)


def _free_bytes(path: Path) -> int | None:
    """Return the free bytes at ``path``'s nearest existing ancestor, or ``None``."""
    target = Path(path)
    while not target.exists() and target != target.parent:
        target = target.parent
    try:
        return shutil.disk_usage(target).free
    except OSError:
        return None


def _materialize_tasks(
    subsampled: dict[str, Any], frozen: dict[str, Any], items_path: Path
) -> list[dict[str, Any]]:
    """Return the drawn subset of the frozen tasks, the whole frozen contract verified first.

    ``data.materialize_tasks`` refuses an items-file line the manifest does not carry, so a
    subsampled manifest cannot be materialized against the full frozen file directly (R72's own
    test pins that). The runner therefore verifies every frozen payload hash and then keeps exactly
    the drawn items, so the tasks are the subsampled item set and the run cannot claim one item set
    and measure another.
    """
    verified = {task["id"]: task for task in data.materialize_tasks(frozen, items_path)}
    return [verified[item["id"]] for item in subsampled.get("items", []) if item["id"] in verified]


def _drawn_counts(subsampled: dict[str, Any]) -> dict[str, int]:
    """Return the per-suite counts the subsampled manifest actually drew, sorted."""
    suite_counts = subsampled.get("suite_counts")
    if not isinstance(suite_counts, dict):
        return {}
    return {name: suite_counts[name] for name in sorted(suite_counts)
            if isinstance(suite_counts[name], int) and not isinstance(suite_counts[name], bool)}


def _load_json(path: Path) -> dict[str, Any]:
    """Return ``path``'s JSON object, or ``{}``: a malformed artifact is not a measurement."""
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


if __name__ == "__main__":
    raise SystemExit(main())
