"""Sequential, checkpointed Standard-100 v1 runner."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import external_benchmark_runner as external
from standard100 import data, manifest, scoring, worker

try:
    from v12.runtime_metrics import ResourceSampler
except ImportError:  # pragma: no cover - direct package import in isolated tests
    from scripts.v12.runtime_metrics import ResourceSampler


ROOT = Path(__file__).resolve().parents[2]
MANIFEST_PATH = ROOT / "tasks" / "standard-100-v1" / "manifest.json"
ITEMS_PATH = ROOT / "tasks" / "standard-100-v1" / "items.jsonl"
RESULTS_ROOT = ROOT / "results" / "standard-100-v1"
DEFAULT_CONTEXT = 4096
DEFAULT_THREADS = 4
DEFAULT_TASK_TIMEOUT = 180


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _append_jsonl(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def completed_task_ids(path: Path, manifest_digest: str, model_fingerprint: str,
                       settings_fingerprint: str) -> set[str]:
    """Return compatible durable records; tolerate only a truncated final line."""
    if not path.exists():
        return set()
    lines = path.read_text(encoding="utf-8").splitlines()
    completed: set[str] = set()
    for index, line in enumerate(lines):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            if index == len(lines) - 1:
                continue
            raise ValueError(f"Corrupt task checkpoint at line {index + 1}") from exc
        if not isinstance(record, dict) or not isinstance(record.get("task_id"), str):
            if index == len(lines) - 1:
                continue
            raise ValueError(f"Malformed task checkpoint at line {index + 1}")
        if (record.get("manifest_digest") == manifest_digest
                and record.get("model_fingerprint") == model_fingerprint
                and record.get("settings_fingerprint") == settings_fingerprint
                and record.get("status") in ("generated", "failed")):
            if record["task_id"] in completed:
                raise ValueError(f"Duplicate checkpoint record for task {record['task_id']}")
            completed.add(record["task_id"])
    return completed


def repair_truncated_tail(path: Path) -> bool:
    """Remove only a malformed final JSONL record so future appends stay parseable."""
    if not path.exists():
        return False
    content = path.read_bytes()
    lines = content.splitlines(keepends=True)
    nonempty = [index for index, line in enumerate(lines) if line.strip()]
    if not nonempty:
        return False
    last_nonempty = nonempty[-1]
    offset = 0
    for index, line in enumerate(lines):
        if line.strip():
            try:
                json.loads(line)
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                if index != last_nonempty:
                    raise ValueError(f"Corrupt task checkpoint at line {index + 1}") from exc
                path.write_bytes(content[:offset])
                return True
        offset += len(line)
    return False


def choose_models(selectors: list[str], all_models: bool) -> list[Path]:
    available = external.find_models()
    if all_models:
        if selectors:
            raise ValueError("Use --all or --model, not both")
        return available
    if not selectors:
        raise ValueError("Choose one or more --model selectors, or pass --all")
    selected = []
    for selector in selectors:
        matches = [path for path in available if selector in (path.name, external.model_id(path))]
        if len(matches) != 1:
            raise ValueError(f"Model selector {selector!r} matched {len(matches)} eligible models")
        if matches[0] not in selected:
            selected.append(matches[0])
    return selected


def _smoke_tasks(tasks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    selected = []
    categories = ("evalplus", "gsm8k", "arc_challenge", "hellaswag", "practical")
    for category in categories:
        selected.append(next(task for task in tasks if task["category"] == category))
    return selected


def _print_plan(models: list[Path], tasks: list[dict[str, Any]], settings: dict[str, Any],
                digest: str, output_root: Path, smoke: bool) -> None:
    print("STANDARD-100 v1" + (" · 5-task smoke" if smoke else ""))
    print(f"Models: {len(models)}")
    for model in models:
        print(f"  {external.model_id(model)} · {model.name}")
    counts = {category: sum(task["category"] == category for task in tasks)
              for category in manifest.EXPECTED_COUNTS}
    print("Tasks: " + ", ".join(f"{name}={count}" for name, count in counts.items())
          + f" · total={len(tasks)}")
    for category in manifest.EXPECTED_COUNTS:
        print(f"  {category}:")
        for task in tasks:
            if task["category"] == category:
                print(f"    {task['id']}")
    print(
        f"Settings: threads={settings['threads']}, context={settings['context']}, "
        f"GPU layers=0, temperature=0, seed=42, reasoning=off, "
        f"output caps={settings['output_token_caps']}, task timeout={settings['task_timeout_seconds']}s"
    )
    print(f"Manifest SHA-256: {digest}")
    print(f"Results: {output_root}")


def resolve_evalplus_image() -> str:
    configured = os.environ.get("LMB_EVALPLUS_IMAGE")
    if configured:
        return configured
    versions = external.TOOLS_DIR / "tool-versions.json"
    if versions.is_file():
        try:
            revision = json.loads(versions.read_text(encoding="utf-8"))["evalplus"]["revision"]
            return f"local-lmb-evalplus:{revision[:12]}"
        except (OSError, KeyError, json.JSONDecodeError, TypeError):
            pass
    result = subprocess.run(
        ["docker", "image", "ls", "--format", "{{.Repository}}:{{.Tag}}"],
        capture_output=True, text=True, check=False,
    )
    images = sorted({line.strip() for line in result.stdout.splitlines()
                     if line.strip().startswith("local-lmb-evalplus:")})
    if len(images) == 1:
        return images[0]
    raise RuntimeError(
        "Could not identify a single pinned EvalPlus Docker image. Run the existing "
        "external benchmark setup, or set LMB_EVALPLUS_IMAGE to its exact image tag."
    )


def _preflight() -> str:
    server = external.llama_binary("llama-server")
    if not server.is_file() or not os.access(server, os.X_OK):
        raise RuntimeError(f"llama-server is missing or not executable: {server}")
    if not external.docker_accessible():
        raise RuntimeError("Docker is required for sandboxed EvalPlus scoring and is not accessible.")
    image = resolve_evalplus_image()
    probe = subprocess.run(["docker", "image", "inspect", image],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    if probe.returncode:
        raise RuntimeError(f"EvalPlus sandbox image is not installed: {image}")
    return image


def _score_evalplus(model_dir: Path, model_alias: str, tasks: list[dict[str, Any]],
                    payloads: dict[str, dict[str, Any]], image: str) -> dict[str, dict[str, Any]]:
    results_path = model_dir / "tasks.jsonl"
    records = _load_records(results_path)
    candidates = []
    for task in tasks:
        record = records.get(task["id"])
        if task["category"] != "evalplus" or not record or record.get("status") != "generated":
            continue
        if record.get("correct") is not None:
            continue
        candidates.append({"id": task["id"], "payload": payloads[task["id"]],
                           "response": record.get("response", "")})
    if not candidates:
        return records
    sandbox_dir = model_dir / "evalplus-sandbox"
    sandbox_dir.mkdir(parents=True, exist_ok=True)
    input_path = sandbox_dir / "candidates.jsonl"
    output_path = sandbox_dir / "scores.jsonl"
    log_path = sandbox_dir / "run.log"
    input_path.write_text("".join(json.dumps(item, ensure_ascii=False) + "\n" for item in candidates), encoding="utf-8")
    script = Path(__file__).with_name("evalplus_sandbox.py").resolve()
    command = [
        "docker", "run", "--rm", "--pull=never", "--network=none", "--cpus=2",
        "--memory=2g", "--pids-limit=128", "--read-only", "--tmpfs",
        "/tmp:rw,noexec,nosuid,size=256m", "--user", f"{os.getuid()}:{os.getgid()}",
        "--volume", f"{script}:/bench-scripts/evalplus_sandbox.py:ro",
        "--volume", f"{input_path.resolve()}:/bench-data/candidates.jsonl:ro",
        "--volume", f"{sandbox_dir.resolve()}:/results:rw", "--workdir", "/tmp", image,
        "python", "/bench-scripts/evalplus_sandbox.py", "--candidates",
        "/bench-data/candidates.jsonl", "--results", "/results/scores.jsonl",
    ]
    timeout = max(90, 20 * len(candidates))
    started = time.monotonic()
    try:
        result = subprocess.run(command, capture_output=True, text=True,
                                timeout=timeout, check=False)
        log_path.write_text(
            "$ " + " ".join(command) + "\n\n" + result.stdout + result.stderr,
            encoding="utf-8",
        )
        if result.returncode != 0:
            raise RuntimeError(f"EvalPlus sandbox exited {result.returncode}; see {log_path}")
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"EvalPlus sandbox exceeded {timeout}s; see {log_path}") from exc
    score_rows = _load_jsonl(output_path)
    for row in score_rows:
        record = records.get(row.get("id"))
        if record is None:
            continue
        record["correct"] = bool(row.get("correct"))
        record["failure_type"] = row.get("failure_type")
        record["sandbox_detail"] = row.get("detail", "")[-1000:]
        record["scoring_elapsed_seconds"] = round(time.monotonic() - started, 3)
    _write_records(results_path, records)
    return records


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    if not path.exists():
        return rows
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return rows


def _load_records(path: Path) -> dict[str, dict[str, Any]]:
    records = {}
    for row in _load_jsonl(path):
        task_id = row.get("task_id")
        if not isinstance(task_id, str):
            continue
        if task_id in records:
            raise ValueError(f"Duplicate checkpoint record for task {task_id}")
        records[task_id] = row
    return records


def _load_compatible_records(path: Path, completed: set[str], allowed: set[str]) -> dict[str, dict[str, Any]]:
    all_records = _load_jsonl(path)
    compatible: dict[str, dict[str, Any]] = {}
    for record in all_records:
        task_id = record.get("task_id")
        if task_id not in completed or task_id not in allowed:
            continue
        if task_id in compatible:
            raise ValueError(f"Duplicate compatible checkpoint record for task {task_id}")
        compatible[task_id] = record
    if len(compatible) != len(all_records):
        _write_records(path, compatible)
    return compatible


def _write_records(path: Path, records: dict[str, dict[str, Any]]) -> None:
    temporary = path.with_suffix(".jsonl.tmp")
    temporary.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in records.values()), encoding="utf-8")
    temporary.replace(path)


def _resource_summary(model_dir: Path, current: dict[str, Any] | None = None) -> dict[str, Any]:
    sessions_path = model_dir / "resource-sessions.jsonl"
    if current is not None:
        _append_jsonl(sessions_path, current)
    sessions = _load_jsonl(sessions_path)
    if not sessions:
        return {}
    summary: dict[str, Any] = {
        "wall_seconds": round(sum(float(row.get("wall_seconds") or 0) for row in sessions), 3),
        "sample_count": sum(int(row.get("sample_count") or 0) for row in sessions),
        "sample_interval_s": sessions[-1].get("sample_interval_s"),
        "logical_cpu_count": sessions[-1].get("logical_cpu_count"),
        "cpu_temperature_sensor": next((row.get("cpu_temperature_sensor") for row in sessions
                                         if row.get("cpu_temperature_sensor")), None),
    }
    for key in ("peak_process_rss_bytes", "peak_process_rss_gib", "peak_system_ram_used_bytes",
                "peak_system_ram_used_gib", "peak_swap_used_bytes", "peak_swap_used_gib",
                "cpu_temperature_max_c", "cpu_temperature_min_c"):
        values = [row[key] for row in sessions if isinstance(row.get(key), (float, int))]
        summary[key] = (max(values) if key not in ("cpu_temperature_min_c",) else min(values)) if values else None
    total_wall = sum(float(row.get("wall_seconds") or 0) for row in sessions)
    for key in ("avg_cpu_percent", "avg_cpu_percent_of_system", "avg_cpu_cores_used"):
        values = [(float(row[key]), float(row.get("wall_seconds") or 0)) for row in sessions
                  if isinstance(row.get(key), (float, int))]
        summary[key] = round(sum(value * weight for value, weight in values) / sum(weight for _, weight in values), 3) \
            if values and sum(weight for _, weight in values) > 0 else None
    temp_values = [(float(row["cpu_temperature_avg_c"]), int(row.get("cpu_temperature_sample_count") or 0))
                   for row in sessions if isinstance(row.get("cpu_temperature_avg_c"), (float, int))]
    summary["cpu_temperature_avg_c"] = round(
        sum(value * count for value, count in temp_values) / sum(count for _, count in temp_values), 2
    ) if temp_values and sum(count for _, count in temp_values) else None
    summary["cpu_temperature_sample_count"] = sum(int(row.get("cpu_temperature_sample_count") or 0) for row in sessions)
    return summary


def _normalize_model_version(value: str) -> str:
    """Drop volatile llama.cpp log prefixes while retaining build identity."""
    lines = [line.strip() for line in value.splitlines() if line.strip()]
    version = next((line for line in lines if line.startswith("version:")), None)
    if version is None:
        return value.strip()
    build = next((line for line in lines if line.startswith("built with ")), None)
    return "\n".join(line for line in (version, build) if line is not None)


def _model_version() -> str:
    result = subprocess.run([str(external.llama_binary("llama-server")), "--version"],
                            capture_output=True, text=True, check=False)
    return _normalize_model_version(result.stdout or result.stderr)


def _model_versions_match(saved: str, current: str) -> bool:
    return saved == current or _normalize_model_version(saved) == current


def _run_one_model(model: Path, tasks: list[dict[str, Any]], payloads: dict[str, dict[str, Any]],
                   output_root: Path, settings: dict[str, Any], digest: str,
                   settings_fingerprint: str, image: str, resume: bool) -> dict[str, Any]:
    alias = external.model_id(model)
    model_dir = output_root / alias
    model_dir.mkdir(parents=True, exist_ok=True)
    model_fingerprint = external.sha256_file(model)
    version = _model_version()
    metadata_path = model_dir / "model.json"
    expected_metadata = {
        "model_id": alias,
        "model_file": model.name,
        "model_path": str(model.resolve()),
        "model_sha256": model_fingerprint,
        "llama_cpp_version": version,
        "manifest_digest": digest,
        "settings_fingerprint": settings_fingerprint,
        **settings,
    }
    if metadata_path.exists():
        if not resume:
            raise FileExistsError(f"Existing model results require --resume: {model_dir}")
        previous = json.loads(metadata_path.read_text(encoding="utf-8"))
        metadata_normalized = False
        for key, value in expected_metadata.items():
            if previous.get(key) != value:
                if key == "llama_cpp_version" and _model_versions_match(
                    str(previous.get(key) or ""), value
                ):
                    previous[key] = value
                    metadata_normalized = True
                    continue
                raise ValueError(f"Cannot resume {alias}: {key} differs from the saved run")
        if metadata_normalized:
            metadata_path.write_text(json.dumps(previous, indent=2) + "\n", encoding="utf-8")
    else:
        metadata_path.write_text(json.dumps(expected_metadata, indent=2) + "\n", encoding="utf-8")
    checkpoint = model_dir / "tasks.jsonl"
    allowed_task_ids = {task["id"] for task in tasks}
    if resume:
        repair_truncated_tail(checkpoint)
        completed = completed_task_ids(checkpoint, digest, model_fingerprint, settings_fingerprint)
        saved = _load_compatible_records(checkpoint, completed, allowed_task_ids)
    else:
        completed, saved = set(), {}
    pending = [task for task in tasks if task["id"] not in completed]
    model_error = None
    sampler = ResourceSampler(os.getpid(), interval_s=1.0)
    sampler.start()
    try:
        if pending:
            port = external.reserve_port()
            with external.run_server(model, alias, port, settings["context"], settings["threads"],
                                     model_dir / "llama-server.log") as server:
                for index, task in enumerate(tasks, 1):
                    if task["id"] in completed:
                        record = saved[task["id"]]
                        print(f"[{alias}] [{index}/{len(tasks)}] {task['id']}: resumed {record['status']}", flush=True)
                        continue
                    started = time.monotonic()
                    print(f"[{alias}] [{index}/{len(tasks)}] {task['id']} …", flush=True)
                    try:
                        generated = worker.generate_one(
                            server.base_url, task, settings["task_timeout_seconds"], model_alias=alias,
                        )
                        score = scoring.score_task(task, generated["response"])
                        record = {
                            "task_id": task["id"], "category": task["category"], "status": "generated",
                            "correct": score["correct"], "parsed_answer": score["parsed_answer"],
                            "expected_answer": score["expected_answer"], "failure_type": score["failure_type"],
                            **{key: generated.get(key) for key in (
                                "response", "elapsed_seconds", "prompt_tokens", "completion_tokens",
                                "prompt_tokens_per_second", "generation_tokens_per_second", "usage", "timings",
                            )},
                        }
                        elapsed = generated["elapsed_seconds"]
                        display = "awaiting sandbox" if record["correct"] is None else (
                            "PASS" if record["correct"] else "FAIL"
                        )
                    except Exception as exc:
                        elapsed = time.monotonic() - started
                        record = {
                            "task_id": task["id"], "category": task["category"], "status": "failed",
                            "correct": False, "failure_type": "generation_error",
                            "error": str(exc)[:2000], "elapsed_seconds": round(elapsed, 3),
                            "response": "", "prompt_tokens": None, "completion_tokens": None,
                            "prompt_tokens_per_second": None, "generation_tokens_per_second": None,
                        }
                        try:
                            server.restart()
                        except Exception as restart_error:
                            record["server_restart_error"] = str(restart_error)[:1000]
                        display = "FAILED"
                    record.update({
                        "manifest_digest": digest,
                        "model_fingerprint": model_fingerprint,
                        "settings_fingerprint": settings_fingerprint,
                    })
                    _append_jsonl(checkpoint, record)
                    saved[task["id"]] = record
                    completed.add(task["id"])
                    print(
                        f"[{alias}] [{index}/{len(tasks)}] {task['id']}: {display} · "
                        f"{elapsed:.1f}s · gen {record.get('generation_tokens_per_second') or 'n/a'} tok/s",
                        flush=True,
                    )
    except Exception as exc:
        model_error = str(exc)
        print(f"[{alias}] model failed: {model_error}", file=sys.stderr, flush=True)
    try:
        if model_error is None:
            saved = _score_evalplus(model_dir, alias, tasks, payloads, image)
    except Exception as exc:
        model_error = f"EvalPlus sandbox scoring failed: {exc}"
        print(f"[{alias}] {model_error}", file=sys.stderr, flush=True)
    finally:
        current_resources = sampler.stop()
    resources = _resource_summary(model_dir, current_resources)
    (model_dir / "resource-telemetry.json").write_text(json.dumps(resources, indent=2) + "\n", encoding="utf-8")
    records = [saved[task["id"]] for task in tasks if task["id"] in saved]
    model_summary = {
        "benchmark": "standard-100-v1",
        "model": alias,
        "model_sha256": model_fingerprint,
        "manifest_digest": digest,
        "smoke": settings.get("smoke", False),
        "status": "failed" if model_error else ("completed" if len(records) == len(tasks) else "partial"),
        "error": model_error,
        "tasks": records,
        "elapsed_seconds": resources.get("wall_seconds"),
        "peak_rss_gib": resources.get("peak_process_rss_gib"),
        "resource_metrics": resources,
    }
    (model_dir / "summary.json").write_text(json.dumps(model_summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return model_summary


def run_standard100(models: list[Path], output_root: Path, settings: dict[str, Any],
                    resume: bool = False, smoke: bool = False) -> dict[str, Any]:
    frozen = manifest.load_manifest(MANIFEST_PATH)
    digest = frozen["manifest_sha256"]
    tasks = data.materialize_tasks(frozen, ITEMS_PATH)
    if smoke:
        tasks = _smoke_tasks(tasks)
    image = _preflight()
    output_root.mkdir(parents=True, exist_ok=True)
    run_metadata = {
        "benchmark": "standard-100-v1", "manifest_digest": digest,
        "smoke": smoke, "models": [external.model_id(model) for model in models],
        "settings": settings, "started_at": dt.datetime.now().astimezone().isoformat(),
    }
    metadata_path = output_root / "run.json"
    if metadata_path.exists():
        if not resume:
            raise FileExistsError(f"Output directory exists; use a new path or --resume: {output_root}")
        previous = json.loads(metadata_path.read_text(encoding="utf-8"))
        for key in ("benchmark", "manifest_digest", "smoke", "settings"):
            if previous.get(key) != run_metadata[key]:
                raise ValueError(f"Cannot resume this run: {key} differs from saved run metadata")
        previous_models = set(previous.get("models", []))
        requested_models = set(run_metadata["models"])
        if not requested_models.issubset(previous_models):
            raise ValueError("Cannot resume this run: selected models are not all part of the original run")
        # Preserve the original all-model run identity while allowing an
        # operator to resume selected model checkpoints one at a time.
        run_metadata = previous
    else:
        metadata_path.write_text(json.dumps(run_metadata, indent=2) + "\n", encoding="utf-8")
    settings_fingerprint = __import__("hashlib").sha256(_canonical(settings).encode("utf-8")).hexdigest()
    payloads = data.materialize_manifest_sources(frozen, ITEMS_PATH)
    summaries = []
    for model in models:
        try:
            summary = _run_one_model(model, tasks, payloads, output_root, settings, digest,
                                     settings_fingerprint, image, resume)
        except Exception as exc:
            summary = {"benchmark": "standard-100-v1", "model": external.model_id(model),
                       "status": "failed", "error": str(exc), "tasks": [], "smoke": smoke}
            model_dir = output_root / external.model_id(model)
            model_dir.mkdir(parents=True, exist_ok=True)
            (model_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        summaries.append(summary)
    aggregate_path = output_root / "summary.json"
    model_summaries: dict[str, dict[str, Any]] = {}
    if resume:
        if aggregate_path.is_file():
            previous_aggregate = json.loads(aggregate_path.read_text(encoding="utf-8"))
            for item in previous_aggregate.get("model_summaries", []):
                if isinstance(item, dict) and isinstance(item.get("model"), str):
                    model_summaries[item["model"]] = item
        # Recover per-model summaries when the prior process stopped before
        # writing the aggregate file.
        for model_id in run_metadata["models"]:
            model_summary_path = output_root / model_id / "summary.json"
            if model_summary_path.is_file():
                item = json.loads(model_summary_path.read_text(encoding="utf-8"))
                if isinstance(item.get("model"), str):
                    model_summaries[model_id] = item
    for item in summaries:
        model_summaries[item["model"]] = item
    planned_models = run_metadata["models"]
    ordered_summaries = [model_summaries[model_id] for model_id in planned_models
                         if model_id in model_summaries]
    planned_set = set(planned_models)
    ordered_summaries.extend(item for model_id, item in model_summaries.items()
                             if model_id not in planned_set)
    aggregate = {**run_metadata, "finished_at": dt.datetime.now().astimezone().isoformat(),
                 "model_summaries": ordered_summaries}
    aggregate_path.write_text(json.dumps(aggregate, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return aggregate


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the frozen Standard-100 v1 benchmark sequentially.")
    parser.add_argument("--model", action="append", default=[], help="eligible model filename or model ID; repeatable")
    parser.add_argument("--all", action="store_true", help="run every eligible model found in the Hugging Face cache")
    parser.add_argument("--dry-run", action="store_true", help="show model/task plan without inference or result files")
    parser.add_argument("--resume", action="store_true", help="resume only records matching model, manifest, and settings")
    parser.add_argument("--smoke", action="store_true", help="run one task per category in a separate smoke namespace")
    parser.add_argument("--output", type=Path, default=None, help="result directory; defaults under results/standard-100-v1")
    parser.add_argument("--context", type=int, default=DEFAULT_CONTEXT)
    parser.add_argument("--threads", type=int, default=DEFAULT_THREADS)
    parser.add_argument("--task-timeout", type=int, default=DEFAULT_TASK_TIMEOUT)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        models = choose_models(args.model, args.all)
        if not models:
            raise ValueError("No eligible GGUF models were found in the Hugging Face cache")
        frozen = manifest.load_manifest(MANIFEST_PATH)
        tasks = data.materialize_tasks(frozen, ITEMS_PATH)
        if args.smoke:
            tasks = _smoke_tasks(tasks)
        timestamp = dt.datetime.now().astimezone().strftime("%Y%m%dT%H%M%S")
        default_name = f"smoke-{timestamp}" if args.smoke else timestamp
        output_root = args.output or (RESULTS_ROOT / default_name)
        if not output_root.is_absolute():
            output_root = ROOT / output_root
        settings = {
            "threads": args.threads,
            "context": args.context,
            "gpu_layers": 0,
            "temperature": 0,
            "top_p": 1,
            "seed": 42,
            "reasoning": "off",
            "output_token_caps": worker.OUTPUT_TOKEN_CAPS,
            "task_timeout_seconds": args.task_timeout,
            "smoke": args.smoke,
        }
        if args.threads < 1 or args.context < 1 or args.task_timeout < 1:
            raise ValueError("threads, context, and task timeout must be positive")
        _print_plan(models, tasks, settings, frozen["manifest_sha256"], output_root, args.smoke)
        if args.dry_run:
            print("Dry run only: no model or benchmark results were started.")
            return 0
        if output_root.exists() and not args.resume:
            raise FileExistsError(f"Output directory exists; choose a new --output or pass --resume: {output_root}")
        print("The selected run is sequential and may take a long time.")
        if input("Start? [y/N] ").strip().lower() not in ("y", "yes"):
            print("Cancelled; no models were loaded.")
            return 0
        summary = run_standard100(models, output_root, settings, resume=args.resume, smoke=args.smoke)
        failed = sum(item.get("status") == "failed" for item in summary["model_summaries"])
        print(f"Run finished: {summary['finished_at']} · failed models {failed}/{len(models)}")
        print(f"Summary: {output_root / 'summary.json'}")
        return 1 if failed else 0
    except (ValueError, RuntimeError, FileExistsError, OSError) as exc:
        print(f"Standard-100 setup failed: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
