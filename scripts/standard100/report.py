"""Build isolated Standard-100 score tables from completed run records."""

from __future__ import annotations

import csv
import html
import json
from pathlib import Path
from typing import Any


CATEGORIES = ("evalplus", "gsm8k", "arc_challenge", "hellaswag", "practical")


def _read_run(value: dict[str, Any] | Path) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if value.is_dir():
        value = value / "summary.json"
    return json.loads(value.read_text(encoding="utf-8"))


def aggregate_runs(run_dirs: list[dict[str, Any] | Path]) -> dict[str, Any]:
    models = []
    for source in run_dirs:
        root = _read_run(source)
        run_models = root.get("model_summaries") or [root]
        for run in run_models:
            run = {**run, "smoke": run.get("smoke", root.get("smoke"))}
            if run.get("benchmark") != "standard-100-v1" or run.get("smoke"):
                continue
            tasks = run.get("tasks", [])
            if len(tasks) != 100:
                continue
            category_counts = {name: sum(item.get("category") == name for item in tasks) for name in CATEGORIES}
            if category_counts != {"evalplus": 30, "gsm8k": 25, "arc_challenge": 20,
                                   "hellaswag": 15, "practical": 10}:
                continue
            scored = [item for item in tasks if item.get("correct") is not None]
            if len(scored) != 100:
                continue
            row: dict[str, Any] = {
            "model": run.get("model", run.get("model_id", "unknown")),
            "task_count": len(tasks),
            "correct_count": sum(bool(item["correct"]) for item in scored),
            "overall_percent": round(100 * sum(bool(item["correct"]) for item in scored) / len(scored), 2),
            "generation_tokens_per_second": _average(
                item.get("generation_tokens_per_second") for item in tasks
            ),
            "prompt_tokens_per_second": _average(
                item.get("prompt_tokens_per_second") for item in tasks
            ),
            "peak_rss_gib": run.get("peak_rss_gib"),
            "elapsed_seconds": run.get("elapsed_seconds"),
            "categories": {},
        }
            for category in CATEGORIES:
                values = [item for item in tasks if item.get("category") == category]
                row["categories"][category] = {
                    "correct": sum(bool(item["correct"]) for item in values),
                    "count": len(values),
                    "percent": round(100 * sum(bool(item["correct"]) for item in values) / len(values), 2),
                }
            models.append(row)
    models.sort(key=lambda row: (
        row["overall_percent"],
        row["categories"]["evalplus"]["percent"] if row["categories"]["evalplus"]["percent"] is not None else -1,
        row["generation_tokens_per_second"] if row["generation_tokens_per_second"] is not None else -1,
    ), reverse=True)
    return {"benchmark": "standard-100-v1", "models": models}


def _average(values) -> float | None:
    numbers = [float(value) for value in values if isinstance(value, (int, float))]
    return round(sum(numbers) / len(numbers), 2) if numbers else None


def write_leaderboard(aggregate: dict[str, Any], output_dir: Path) -> tuple[Path, Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "leaderboard.json"
    csv_path = output_dir / "leaderboard.csv"
    html_path = output_dir / "leaderboard.html"
    json_path.write_text(json.dumps(aggregate, indent=2) + "\n", encoding="utf-8")
    fields = ["rank", "model", "overall_percent", "evalplus", "gsm8k", "arc_challenge",
              "hellaswag", "practical", "generation_tokens_per_second", "prompt_tokens_per_second",
              "peak_rss_gib", "elapsed_seconds"]
    with csv_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for rank, model in enumerate(aggregate["models"], 1):
            writer.writerow({
                "rank": rank,
                "model": model["model"],
                "overall_percent": model["overall_percent"],
                **{name: model["categories"][name]["percent"] for name in CATEGORIES},
                **{key: model.get(key) for key in fields if key in model},
            })
    rows = []
    for rank, model in enumerate(aggregate["models"], 1):
        cells = [rank, html.escape(str(model["model"])), f"{model['overall_percent']:.2f}"]
        cells.extend(
            "—" if model["categories"][name]["percent"] is None
            else f"{model['categories'][name]['percent']:.2f}"
            for name in CATEGORIES
        )
        cells.extend("—" if model.get(key) is None else str(model[key]) for key in (
            "generation_tokens_per_second", "prompt_tokens_per_second", "peak_rss_gib", "elapsed_seconds"
        ))
        rows.append("<tr>" + "".join(f"<td>{item}</td>" for item in cells) + "</tr>")
    headers = ["#", "Model", "Overall %", *[item.replace("_", " ").title() + " %" for item in CATEGORIES],
               "Gen tok/s", "Prompt tok/s", "Peak RAM GiB", "Runtime s"]
    header_html = "".join(f"<th>{html.escape(value)}</th>" for value in headers)
    html_path.write_text(
        "<!doctype html><html lang='en'><meta charset='utf-8'><meta name='viewport' content='width=device-width'>"
        "<title>Standard-100 v1 leaderboard</title><style>body{font:15px system-ui;margin:2rem;color:#17202a}"
        "table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}th,td{padding:.55rem;border-bottom:1px solid #ddd;text-align:right}"
        "td:nth-child(2),th:nth-child(2){text-align:left}th{position:sticky;top:0;background:#f4f6f7}</style>"
        "<h1>Standard-100 v1</h1><p>Only full, non-smoke runs are included. Missing measurements are shown as —.</p>"
        f"<table id='leaderboard'><thead><tr>{header_html}</tr></thead><tbody>{''.join(rows)}</tbody></table>"
        "<script>document.querySelectorAll('th').forEach((h,i)=>{h.style.cursor='pointer';"
        "h.title='Click to sort';h.addEventListener('click',()=>{const b=document.querySelector('#leaderboard tbody');"
        "const r=[...b.rows],d=h.dataset.dir!=='asc';h.dataset.dir=d?'asc':'desc';"
        "r.sort((x,y)=>{const a=x.cells[i].textContent.trim(),c=y.cells[i].textContent.trim();"
        "const n=Number(a),m=Number(c);const v=Number.isFinite(n)&&Number.isFinite(m)?n-m:a.localeCompare(c);"
        "return d?v:-v});r.forEach(x=>b.appendChild(x))})});</script></html>\n",
        encoding="utf-8",
    )
    return html_path, csv_path, json_path
