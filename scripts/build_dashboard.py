#!/usr/bin/env python3
"""Build the consolidated model dashboard from the existing benchmark artifacts.

Reads the Standard-100 summary, the external quick-screen llama-bench CSVs, the app-batch
summary and the Hugging Face cache, then writes a self-contained page plus CSV, JSON and
audit markdown to ``results/dashboard``. The build only reads: nothing outside the output
directory is written (acceptance criterion 11).

``generated_at`` is the newest mtime among the artifacts the evidence store actually cites,
never wall-clock time, so two runs on unchanged inputs produce byte-identical output
(acceptance criterion 2).

The terminal summary ends with the two acceptance-checkable lines: the app batch's
loop-stop reproduction count (criterion 8, 38 of 65) and the installed-but-unmeasured model
list (criterion 7).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from dashboard import audit, evidence, render, score
from dashboard.evidence import EvidenceRecord
from dashboard.score import ModelScore


ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = "results"
DASHBOARD_DIR = "dashboard"
HUB_CACHE = Path(".cache") / "huggingface" / "hub"
GGUF = "*.gguf"
LOOP_COUNTS = "loop_stop_counts"


def scan_cache_paths(hub: Path) -> dict[str, str]:
    """Return ``{file name: path}`` for every GGUF under the Hugging Face hub cache.

    Keyed by plain file name, because that is how both source protocols name a model (R15).
    An absent cache yields an empty table, so every model is then ``installed=False`` and
    the build still succeeds.
    """
    if not hub.is_dir():
        return {}
    paths: dict[str, str] = {}
    for path in sorted(hub.rglob(GGUF)):
        paths.setdefault(path.name, str(path))
    return paths


def newest_artifact_mtime(records: list[EvidenceRecord]) -> str:
    """Return the newest cited artifact mtime.

    ``main`` rejects an empty store before calling this, so ``records`` is never empty. The
    stamps are ISO-8601 UTC to the second, so the lexicographic maximum is the newest.
    """
    return max(record.source_mtime for record in records)


def loop_stop_reproduction(records: list[EvidenceRecord]) -> tuple[int, int]:
    """Return the app batch's reproduced loop-stop total as ``(stopped, runs)``."""
    counts = [record for record in records if record.metric == LOOP_COUNTS]
    stopped = sum(int(record.value) for record in counts if record.value is not None)
    runs = sum(record.n for record in counts if record.n is not None)
    return stopped, runs


def installed_but_unmeasured(scores: list[ModelScore]) -> list[str]:
    """Return the keys of installed models with no quality measurement, ordered."""
    return sorted(item.model_key for item in scores
                  if item.installed and item.quality_index is None)


def _names(keys: list[str]) -> str:
    return ", ".join(keys) if keys else "none"


def _missing_inputs(root: Path) -> str | None:
    """Return the message to print when ``root`` cannot supply the loaders, else ``None``."""
    if not (root / RESULTS_DIR).is_dir():
        return f"No results directory under {root}: expected {root / RESULTS_DIR}."
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT,
                        help="project root containing results/ (default: the repository root)")
    parser.add_argument("--output", type=Path, default=None,
                        help=f"output directory (default: <root>/{RESULTS_DIR}/{DASHBOARD_DIR})")
    parser.add_argument("--dry-run", action="store_true",
                        help="print the counts without writing anything")
    args = parser.parse_args(argv)

    root = args.root
    output = args.output if args.output is not None else root / RESULTS_DIR / DASHBOARD_DIR
    missing = _missing_inputs(root)
    if missing is not None:
        print(missing, file=sys.stderr)
        return 2

    records = evidence.build_evidence_store(root, scan_cache_paths(Path.home() / HUB_CACHE))
    if not records:
        print(f"No readable benchmark artifacts under {root / RESULTS_DIR}.", file=sys.stderr)
        return 2
    scores = score.score_models(records, evidence.load_truncation(root))
    groups = score.tie_groups(scores)
    findings = audit.find_audit_findings(records, scores)
    historical = evidence.load_historical(root)
    clean_baseline = evidence.load_clean_baseline_artifact(root)
    clean_repeats = evidence.load_clean_repeats(root)
    stopped, runs = loop_stop_reproduction(records)
    unmeasured = installed_but_unmeasured(scores)

    print(f"Models: {len(scores)}")
    print(f"Records: {len(records)}")
    print(f"Tie groups: {len(groups)}")
    print(f"Clusters: {len(groups)}")
    print(f"Audit findings: {len(findings)}")
    print(f"Historical/separate groups: {len(historical)}")
    print(f"Clean-baseline models: "
          f"{0 if clean_baseline is None else len(clean_baseline.models)} "
          f"(+ {len(clean_repeats)} repeat run{'s' if len(clean_repeats) != 1 else ''})")
    if args.dry_run:
        print("Dry run: nothing written.")
    else:
        html_path, csv_path, json_path, audit_path = render.write_outputs(
            scores, groups, findings, output, newest_artifact_mtime(records), records,
            historical, clean_baseline, clean_repeats)
        print(f"HTML:  {html_path}")
        print(f"CSV:   {csv_path}")
        print(f"JSON:  {json_path}")
        print(f"Audit: {audit_path}")
    print(f"Loop-stop reproduction: {stopped} of {runs}")
    print(f"Installed but unmeasured ({len(unmeasured)}): {_names(unmeasured)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
