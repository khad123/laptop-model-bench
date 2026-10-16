"""Container-side evaluator for frozen HumanEval+ task tests.

This file uses only the Python standard library. It is mounted read-only inside a
network-disabled, resource-limited Docker container; generated model code runs in
short-lived child interpreters in that container.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path


def _candidate_source(payload: dict, response: str) -> str:
    text = response.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    prefix = payload["prompt"]
    entry = payload["entry_point"]
    if text.startswith("def ") or f"def {entry}" in text:
        source = text
    elif not text:
        source = prefix
    else:
        # Model output is a continuation after the function/docstring prefix.
        # Add one function-body indent to every non-empty line while preserving
        # any indentation the model used for nested statements.
        body = "\n".join("    " + line if line.strip() else "" for line in text.splitlines())
        source = prefix + body + "\n"
    return source + "\n" + payload["test"] + f"\ncheck({entry})\n"


def score_file(candidates_path: Path, results_path: Path, per_task_timeout: int = 15) -> None:
    results_path.parent.mkdir(parents=True, exist_ok=True)
    candidates = [json.loads(line) for line in candidates_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    with results_path.open("w", encoding="utf-8") as output:
        for item in candidates:
            task_id = item["id"]
            payload = item["payload"]
            code = _candidate_source(payload, item.get("response", ""))
            try:
                # HumanEval completions and embedded tests can exceed the
                # operating system's argument-size limit. Keep code in the
                # container's private tmpfs and pass only its short path.
                with tempfile.TemporaryDirectory(prefix="lmb-evalplus-", dir="/tmp") as task_dir:
                    script_path = Path(task_dir) / "candidate.py"
                    script_path.write_text(code, encoding="utf-8")
                    result = subprocess.run(
                        [sys.executable, "-I", str(script_path)],
                        cwd="/tmp",
                        capture_output=True,
                        text=True,
                        timeout=per_task_timeout,
                        check=False,
                    )
                correct = result.returncode == 0
                detail = (result.stderr or result.stdout)[-2000:]
                failure = None if correct else "test_failure"
            except subprocess.TimeoutExpired:
                correct, detail, failure = False, f"test execution exceeded {per_task_timeout}s", "sandbox_timeout"
            row = {"id": task_id, "correct": correct, "failure_type": failure, "detail": detail}
            output.write(json.dumps(row, ensure_ascii=False) + "\n")
            output.flush()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidates", required=True, type=Path)
    parser.add_argument("--results", required=True, type=Path)
    parser.add_argument("--per-task-timeout", type=int, default=15)
    args = parser.parse_args()
    score_file(args.candidates, args.results, args.per_task_timeout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
