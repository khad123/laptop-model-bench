#!/usr/bin/env python3
"""Run an uncontended ``llama-bench`` baseline and write a provenance-carrying artifact.

This is the runner behind the dashboard's second measurement protocol. It differs from the
legacy Standard-100 run in the two ways the post-Milestone-1 finding (R48) demands:

* it records the **memory-pressure** telemetry the legacy artifacts lack - ``pswpin``
  (swap-*in*) and run-time ``MemAvailable`` - plus the benchmark process's peak RSS and
  ``pswpout`` (swap-*out*);
* it **refuses to run when the machine looks contended**, because the legacy benchmark ran
  alongside a ~5 GiB browser and its swap figures are partly a measurement of co-existing
  with that browser. Every clean run recorded here had ``MemAvailable`` >= 3.3 GiB, and
  that is the threshold the check applies.

Per (model, threads) it writes one entry with the parsed ``llama-bench`` rates and the
sampled telemetry. Re-running is idempotent: an entry already recorded ``ok`` is reused
rather than re-measured, a failed run never overwrites a good entry, a model whose SHA-256
no longer matches the recorded one aborts the whole run, and both files are written with a
temp-file + ``os.replace`` so a partial artifact can never be left behind.

Standard library only. No network access. Run as::

    python3 scripts/run_clean_baseline.py --models MiniCPM5-1B-Q4_K_M.gguf --threads 4 8

The artifact is written to ``results/clean-baseline-20261015`` (``run.json`` +
``measurements.json``) unless ``--out`` says otherwise.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

PROTOCOL = "clean-baseline"
#: The protocol version, the ``comparable_group`` and the default artifact directory all
#: carry the same date, so two protocols can never be confused for one another on the page.
PROTOCOL_VERSION = "clean-baseline-20261015"
DEFAULT_OUT = Path("results") / PROTOCOL_VERSION
DEFAULT_LLAMA_BENCH = "/home/conan/Models/llama.cpp-k2-current/build/bin/llama-bench"
DEFAULT_THREADS = (4, 8)
#: The frozen Standard-100 profile's operations: ``-ngl 0 -p 512 -n 128``. ``-r 5 --delay 5``
#: is the corrected repetition setting (the legacy runs used ``-r 3`` with no cooldown).
DEFAULT_NGL = 0
DEFAULT_P = 512
DEFAULT_N = 128
DEFAULT_REPETITIONS = 5
DEFAULT_DELAY = 5
#: The project's frozen Standard-100 profile is ``-t 4``. It is recorded in the artifact so
#: the store can select the frozen-profile run by its recorded thread count rather than by
#: row position.
DEFAULT_FROZEN_THREADS = 4
#: The contention floor, taken from what the clean runs actually measured: every one of them
#: held at least 3.3 GiB available. Below this the runner refuses rather than record another
#: contended run.
CONTENTION_MIN_AVAILABLE_GIB = 3.3
SAMPLE_INTERVAL_SECONDS = 0.25
HUB_CACHE = Path(".cache") / "huggingface" / "hub"
GGUF = "*.gguf"
MIB = 1024 ** 2
_KIB = 1024
_RATE = re.compile(r"([0-9.]+)\s*(?:\u00b1|\+/-)\s*([0-9.]+)")
_BUILD = re.compile(r"^build:\s*(.+?)\s*$", re.M)


class RunError(Exception):
    """A measurement could not be taken; the message is shown and the exit code is non-zero."""


def page_size() -> int:
    """Return the host page size, which ``/proc/vmstat``'s swap counters are denominated in."""
    try:
        return int(os.sysconf("SC_PAGE_SIZE"))
    except (ValueError, OSError, AttributeError):
        return 4096


def parse_meminfo(text: str) -> dict[str, int]:
    """Return ``{field name: value}`` in KiB for every numeric entry in ``/proc/meminfo``."""
    fields: dict[str, int] = {}
    for line in text.splitlines():
        name, _, rest = line.partition(":")
        parts = rest.split()
        if parts and re.fullmatch(r"-?\d+", parts[0]):
            fields[name.strip()] = int(parts[0])
    return fields


def parse_vmstat(text: str) -> dict[str, int]:
    """Return ``{counter: pages}`` for a ``/proc/vmstat`` dump."""
    fields: dict[str, int] = {}
    for line in text.splitlines():
        name, _, value = line.partition(" ")
        if value.strip().isdigit():
            fields[name] = int(value.strip())
    return fields


def parse_vmhwm(text: str) -> int | None:
    """Return a ``/proc/<pid>/status`` ``VmHWM`` in bytes, or ``None`` when absent.

    ``VmHWM`` is the kernel's own peak-resident-set high-water mark, so it is the peak RSS of
    the benchmark process and not a sample that could miss the peak.
    """
    for line in text.splitlines():
        if line.startswith("VmHWM:"):
            parts = line.split()
            if len(parts) >= 2 and parts[1].isdigit():
                return int(parts[1]) * _KIB
    return None


def parse_llama_bench(text: str) -> dict[str, float]:
    """Return the parsed ``llama-bench`` rates from its default markdown table.

    Prefill (``pp512``) and decode (``tg128``) are selected by the test **name**, never by
    row position, and each carries its own reported standard deviation. The build string is
    read from the ``build:`` trailer. A missing row is absent from the result rather than
    zero, and a run with neither rate raises, because there is nothing to record.
    """
    values: dict[str, float] = {}
    build = _BUILD.search(text)
    if build:
        values["build_number"] = build.group(1)
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 7:
            continue
        test = cells[5]
        match = _RATE.search(cells[6])
        if match is None:
            continue
        rate, spread = float(match.group(1)), float(match.group(2))
        if test == "pp512":
            values["prefill_tokens_per_second"] = rate
            values["prefill_stddev"] = spread
        elif test == "tg128":
            values["decode_tokens_per_second"] = rate
            values["decode_stddev"] = spread
    if "prefill_tokens_per_second" not in values and "decode_tokens_per_second" not in values:
        raise RunError("llama-bench output carries neither a pp512 nor a tg128 row")
    return values


def parse_model_row(text: str) -> dict[str, str]:
    """Return the reported model label, quantisation, parameter count and file size."""
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 7 or cells[5] not in ("pp512", "tg128"):
            continue
        return {"architecture": cells[0], "model_size": cells[1], "params": cells[2],
                "backend": cells[3]}
    return {}


def available_gib(meminfo: dict[str, int]) -> float | None:
    """Return ``MemAvailable`` in GiB, or ``None`` when the kernel did not report it."""
    kib = meminfo.get("MemAvailable")
    return None if kib is None else kib / (1024 * 1024)


def check_contention(available: float | None, threshold: float = CONTENTION_MIN_AVAILABLE_GIB
                     ) -> str | None:
    """Return the refusal message when the machine looks contended, else ``None``.

    ``available`` is ``MemAvailable`` in GiB. When the kernel does not report it the check
    cannot clear the machine, so it refuses: an unverifiable clean run is not a clean run.
    """
    if available is None:
        return ("cannot read MemAvailable from /proc/meminfo, so the machine's contention "
                "state is unknown and the run is refused rather than recorded unverified")
    if available < threshold:
        return (f"only {available:.2f} GiB of RAM available, below the {threshold:.1f} GiB "
                f"floor; the clean baseline runs all held available >= {threshold:.1f} GiB, so "
                f"another process (a browser is the usual one) is resident. Close it and "
                f"re-run.")
    return None


def sha256_of(path: Path) -> str:
    """Return the SHA-256 of ``path``, read in chunks so a large GGUF is not buffered."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def scan_cache(hub: Path) -> dict[str, str]:
    """Return ``{file name: path}`` for every GGUF under the Hugging Face hub cache."""
    if not hub.is_dir():
        return {}
    paths: dict[str, str] = {}
    for path in sorted(hub.rglob(GGUF)):
        paths.setdefault(path.name, str(path))
    return paths


def resolve_model(argument: str, cache: dict[str, str]) -> Path:
    """Return the file a ``--models`` argument names, or raise with the reason it cannot."""
    direct = Path(argument).expanduser()
    if direct.is_file():
        return direct
    if argument in cache:
        return Path(cache[argument])
    raise RunError(f"model {argument!r} is neither a readable file nor a GGUF in the Hugging "
                   f"Face cache")


def read_text(path: str) -> str:
    with open(path, encoding="utf-8") as stream:
        return stream.read()


def measure(command: list[str], interval: float = SAMPLE_INTERVAL_SECONDS) -> tuple[str, dict]:
    """Run ``command``, sampling telemetry, and return ``(stdout, telemetry)``.

    The benchmark's peak RSS comes from its own ``VmHWM``; swap-out/swap-in are the
    ``pswpout``/``pswpin`` deltas across the run; available RAM is the minimum
    ``MemAvailable`` observed. Output goes to temp files rather than pipes so a chatty child
    cannot fill a pipe buffer while the sampler is polling, and the child gets its own
    session so a failure can take the whole tree down rather than leave an orphan holding
    memory that would corrupt the next run's telemetry.
    """
    vmstat_before = parse_vmstat(read_text("/proc/vmstat"))
    with tempfile.TemporaryFile("w+", encoding="utf-8") as out, \
            tempfile.TemporaryFile("w+", encoding="utf-8") as err:
        process = subprocess.Popen(command, stdout=out, stderr=err, text=True,
                                   start_new_session=True)
        status_path = f"/proc/{process.pid}/status"
        peak_rss = 0
        min_available_kib: int | None = None
        try:
            while process.poll() is None:
                try:
                    peak = parse_vmhwm(read_text(status_path))
                    if peak is not None:
                        peak_rss = max(peak_rss, peak)
                    kib = parse_meminfo(read_text("/proc/meminfo")).get("MemAvailable")
                    if kib is not None:
                        min_available_kib = (kib if min_available_kib is None
                                             else min(min_available_kib, kib))
                except (OSError, ValueError):
                    pass
                time.sleep(interval)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
        out.seek(0)
        err.seek(0)
        stdout, stderr = out.read(), err.read()
    vmstat_after = parse_vmstat(read_text("/proc/vmstat"))
    pages = page_size()
    telemetry = {
        "peak_rss_bytes": peak_rss,
        "peak_rss_mib": round(peak_rss / MIB, 2),
        "swap_out_mib": round((vmstat_after.get("pswpout", 0) - vmstat_before.get("pswpout", 0))
                              * pages / MIB, 2),
        "swap_in_mib": round((vmstat_after.get("pswpin", 0) - vmstat_before.get("pswpin", 0))
                             * pages / MIB, 2),
        "available_min_mib": None if min_available_kib is None else round(
            min_available_kib / 1024, 2),
        "exit_code": process.returncode,
        "stderr_tail": stderr.strip().splitlines()[-1] if stderr.strip() else "",
    }
    if process.returncode != 0:
        raise RunError(f"llama-bench exited {process.returncode}: {telemetry['stderr_tail']}")
    return stdout, telemetry


def benchmark_command(binary: str, model: Path, threads: int, *, ngl: int, p: int, n: int,
                      repetitions: int, delay: int) -> list[str]:
    """Return the exact ``llama-bench`` argv, so the settings are never implicit."""
    return [binary, "-m", str(model), "-ngl", str(ngl), "-p", str(p), "-n", str(n),
            "-r", str(repetitions), "--delay", str(delay), "-t", str(threads)]


def run_one(binary: str, model: Path, threads: int, settings: dict[str, int]) -> dict:
    """Measure one (model, threads) pair and return its measurement entry."""
    command = benchmark_command(binary, model, threads, **settings)
    stdout, telemetry = measure(command)
    rates = parse_llama_bench(stdout)
    reported = parse_model_row(stdout)
    entry: dict = {"model_file": model.name, "threads": threads, "status": "ok",
                   "command": command, "reported": reported}
    entry.update(rates)
    entry.update(telemetry)
    return entry


def load_existing(path: Path) -> dict:
    """Return the parseable contents of ``path``, or ``{}``.

    A corrupt or absent file yields an empty table rather than an exception: the caller then
    measures from scratch. The file itself is never deleted, so a corrupt artifact is still
    there to be inspected rather than silently replaced.
    """
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def merge_runs(existing: list, measured: list, force: bool) -> list:
    """Return the merged run list, ordered by ``(model_file, threads)``.

    A recorded ``ok`` entry is kept unless ``force`` says otherwise, so re-running is
    idempotent and a failed or aborted run can never overwrite a measurement that was
    already taken. Any entry - existing or new - that is not ``ok`` stays visible rather
    than being dropped, so a write is never a silent truncation.
    """
    merged: dict[tuple, dict] = {}
    for entry in existing:
        if isinstance(entry, dict):
            merged[(entry.get("model_file"), entry.get("threads"))] = entry
    for entry in measured:
        key = (entry.get("model_file"), entry.get("threads"))
        previous = merged.get(key)
        if previous is not None and previous.get("status") == "ok" and not force:
            continue
        merged[key] = entry
    return [merged[key] for key in sorted(merged,
                                          key=lambda item: (str(item[0]), item[1] or 0))]


def atomic_write_json(path: Path, payload: dict) -> None:
    """Write ``payload`` as JSON via a temp file and ``os.replace``.

    The rename is atomic within the directory, so a crash mid-write leaves the previous
    artifact intact and never a half-written one.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=str(path.parent), prefix=path.name, suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, indent=2, sort_keys=False)
            stream.write("\n")
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def model_entry(path: Path, cache_name: str | None = None) -> dict:
    """Return the provenance block for one model file: name, SHA-256 and size."""
    return {
        "model_file": path.name,
        "model_path": str(path),
        "sha256": sha256_of(path),
        "size_bytes": path.stat().st_size,
        "size_gib": round(path.stat().st_size / (1024 ** 3), 4),
    }


def guard_unchanged(existing: dict, models: list[dict], force: bool) -> None:
    """Raise when a requested model's SHA-256 differs from the recorded one.

    Recording a new measurement of a *different* file under an old model's name would blend
    two models into one artifact, so it is refused rather than written.
    """
    if force:
        return
    recorded = {item.get("model_file"): item for item in existing.get("models") or []
                if isinstance(item, dict)}
    for model in models:
        previous = recorded.get(model["model_file"])
        if previous is None:
            continue
        if previous.get("sha256") != model["sha256"]:
            raise RunError(f"{model['model_file']} has changed since it was recorded "
                           f"(sha256 {previous.get('sha256')} -> {model['sha256']}); refusing "
                           f"to blend two different model files into one artifact. Re-run "
                           f"with --force if the change is intended.")


def utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def plan(requests: list[tuple[str, int]], existing: list, force: bool) -> list[tuple[str, int]]:
    """Return the (model_file, threads) pairs that still need measuring, in order."""
    done = {(entry.get("model_file"), entry.get("threads")) for entry in existing
            if isinstance(entry, dict) and entry.get("status") == "ok"}
    return [item for item in requests if force or item not in done]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--models", nargs="+", required=True,
                        help="GGUF paths, or file names resolved against the HF hub cache")
    parser.add_argument("--threads", nargs="+", type=int, default=list(DEFAULT_THREADS),
                        help=f"thread counts to measure (default: {list(DEFAULT_THREADS)})")
    parser.add_argument("--frozen-threads", type=int, default=DEFAULT_FROZEN_THREADS,
                        help="the thread count recorded as the project's frozen profile "
                             "(default: %(default)s)")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT,
                        help=f"artifact directory (default: {DEFAULT_OUT})")
    parser.add_argument("--llama-bench", default=DEFAULT_LLAMA_BENCH,
                        help="llama-bench binary (default: %(default)s)")
    parser.add_argument("--ngl", type=int, default=DEFAULT_NGL)
    parser.add_argument("--p", type=int, default=DEFAULT_P)
    parser.add_argument("--n", type=int, default=DEFAULT_N)
    parser.add_argument("--repetitions", type=int, default=DEFAULT_REPETITIONS)
    parser.add_argument("--delay", type=int, default=DEFAULT_DELAY)
    parser.add_argument("--available-min-gib", type=float, default=CONTENTION_MIN_AVAILABLE_GIB,
                        help="contention floor on MemAvailable (default: %(default)s)")
    parser.add_argument("--force", action="store_true",
                        help="re-measure and replace entries already recorded ok")
    parser.add_argument("--dry-run", action="store_true",
                        help="print the plan and the contention check, then stop")
    args = parser.parse_args(argv)
    out = Path(args.out)
    settings = {"ngl": args.ngl, "p": args.p, "n": args.n, "repetitions": args.repetitions,
                "delay": args.delay}
    try:
        cache = scan_cache(Path.home() / HUB_CACHE)
        binary = args.llama_bench if Path(args.llama_bench).is_file() else None
        if binary is None:
            raise RunError(f"llama-bench binary not found at {args.llama_bench}")
        models = [resolve_model(argument, cache) for argument in args.models]
        available = available_gib(parse_meminfo(read_text("/proc/meminfo")))
        refusal = check_contention(available, args.available_min_gib)
        if refusal is not None:
            raise RunError(refusal)
        run_json = load_existing(out / "run.json")
        measurements = load_existing(out / "measurements.json")
        existing_runs = measurements.get("runs") if isinstance(measurements.get("runs"),
                                                               list) else []
        entries = [model_entry(path) for path in models]
        guard_unchanged(run_json, entries, args.force)
        requests = [(path.name, threads) for path in models for threads in args.threads]
        todo = plan(requests, existing_runs, args.force)
        print(f"Available: {available:.2f} GiB (floor {args.available_min_gib:.1f} GiB) - clean")
        print(f"Models: {len(models)}; threads: {list(args.threads)}; "
              f"{len(requests) - len(todo)} already recorded ok, {len(todo)} to measure")
        for name, threads in todo:
            print(f"  measuring {name} -t {threads}")
        if args.dry_run:
            print("Dry run: nothing measured and nothing written.")
            return 0
        by_name = {path.name: path for path in models}
        measured: list[dict] = []
        failures: list[str] = []
        for name, threads in todo:
            try:
                entry = run_one(binary, by_name[name], threads, settings)
                print(f"  {name} -t {threads}: peak RSS {entry['peak_rss_mib']:.0f} MiB, "
                      f"swap-out {entry['swap_out_mib']:.0f} MiB, swap-in "
                      f"{entry['swap_in_mib']:.0f} MiB, avail-min "
                      f"{entry['available_min_mib']:.0f} MiB, pp512 "
                      f"{entry.get('prefill_tokens_per_second')}, tg128 "
                      f"{entry.get('decode_tokens_per_second')}")
                measured.append(entry)
            except RunError as error:
                print(f"  FAILED {name} -t {threads}: {error}", file=sys.stderr)
                failures.append(f"{name} -t {threads}: {error}")
                measured.append({"model_file": name, "threads": threads, "status": "error",
                                 "error": str(error)})
        merged = merge_runs(existing_runs, measured, args.force)
        run_payload = {
            "protocol": PROTOCOL,
            "protocol_version": PROTOCOL_VERSION,
            "comparable_group": PROTOCOL_VERSION,
            "measured_at": utc_now(),
            "runner": "scripts/run_clean_baseline.py",
            "llama_bench": {"binary": str(binary), "build": _build_string(merged)},
            "settings": {**settings, "threads": list(args.threads),
                         "frozen_threads": args.frozen_threads},
            "host": {"contention_floor_gib": args.available_min_gib,
                     "contended": False},
            "models": entries,
        }
        measurements_payload = {"protocol": PROTOCOL, "protocol_version": PROTOCOL_VERSION,
                               "comparable_group": PROTOCOL_VERSION, "runs": merged}
        atomic_write_json(out / "run.json", run_payload)
        atomic_write_json(out / "measurements.json", measurements_payload)
        print(f"Wrote {out / 'run.json'}")
        print(f"Wrote {out / 'measurements.json'} ({len(merged)} runs)")
        if failures:
            print(f"{len(failures)} run(s) failed; the artifact records them as errors and "
                  f"keeps any previously ok entry.", file=sys.stderr)
            return 1
        return 0
    except RunError as error:
        print(f"Refusing to run: {error}", file=sys.stderr)
        return 2


def _build_string(runs: list) -> str:
    for entry in runs:
        build = entry.get("build_number") if isinstance(entry, dict) else None
        if isinstance(build, str) and build:
            return build
    return ""


if __name__ == "__main__":
    raise SystemExit(main())
