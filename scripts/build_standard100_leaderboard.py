#!/usr/bin/env python3
"""Build a sortable Standard-100 v1 leaderboard from complete non-smoke runs."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from standard100.report import aggregate_runs, write_leaderboard


ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results" / "standard-100-v1"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="append", type=Path, default=[],
                        help="specific Standard-100 run directory or summary.json; repeatable")
    parser.add_argument("--output", type=Path, default=RESULTS / "leaderboard")
    args = parser.parse_args()
    runs = args.run or [path for path in sorted(RESULTS.iterdir())
                        if path.is_dir() and (path / "run.json").is_file() and (path / "summary.json").is_file()]
    if not runs:
        print("No Standard-100 run summaries found.", file=sys.stderr)
        return 2
    aggregate = aggregate_runs(runs)
    html_path, csv_path, json_path = write_leaderboard(aggregate, args.output)
    print(f"Full compatible runs ranked: {len(aggregate['models'])}")
    print(f"HTML: {html_path}\nCSV:  {csv_path}\nJSON: {json_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
