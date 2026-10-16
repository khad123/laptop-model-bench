"""The capability report: the printed plan, the resolution and the sweep projection.

Three jobs, and each one has a rule that a signature cannot state (plan §Task 7):

**The plan is a list of strings, not a print** (:func:`plan_lines`). Everything it shows is read
from the manifest or from the tasks -- the per-suite ``n``, every per-stratum count, the token
budget (summed from each task's own ``output_token_cap``), the ``suite_digest`` and the
``comparable_group`` -- so a changed item set changes the printed plan rather than a caption. It
returns a list so a test can assert its content without capturing stdout.

**The resolution reproduces §7's table through the frozen function** (:func:`resolution_table`).
Each count goes through ``manifest.resolution_pp`` at ``p = 0.5, z = 1.96`` and an ``n`` below one
is ``None`` -- a sample that was never taken is absent, never perfectly resolved. §7's two-decimal
figures (12.65 / 8.00 / 8.95 / 21.90) round to 12.7 / 8.0 / 8.9 / 21.9 under that one-decimal
function; the printed per-BFCL-category figure is what §10.5 requires, because pooled BFCL's spread
exceeds the binomial standard error.

**Legacy rates prefer the clean baseline** (:func:`legacy_decode_rates`). R48's whole point is that
``results/clean-baseline-20261015/measurements.json`` is the uncontended, frozen-profile
measurement (``threads == 4``, ``status == "ok"``), so it wins over the newest Standard-100 run
whose per-model ``tasks`` list carries at least :data:`MIN_LEGACY_RATES` numeric
``generation_tokens_per_second`` values (the median per model). An absent tree yields ``{}`` and
never a zero-filled table: a model with no recorded rate has no rate, and inventing one would make
the projection look measured.

**The projection states its own approximation** (:func:`project_sweep`). It uses the pilot's
measured per-suite prompt/completion tokens and each model's **recorded** decode rate; where only a
decode rate is recorded, the prefill term scales the pilot's measured ``prompt_tokens_per_second``
by the ratio of the model's decode rate to the pilot model's, and that scaling is named in the
payload as :data:`PREFILL_BASIS`. A model with no recorded rate contributes no estimate: it is
listed in ``unestimated`` by name and counted, never interpolated and never dropped. The payload
reports a range (``seconds_min``/``seconds_max``) and the total rather than one number.

**The pilot report composes the three** (:func:`build_pilot_report`). Task 8 appends it: it reads
the pilot run's per-item records, reports the measured per-suite costs and -- the revision note's
whole point -- the pilot's **real MMLU-Pro capability number** through
:func:`capability_suite.scoring.mmlu_pro_summary`, then composes the projection at the counts the
manifest proposes to freeze and the resolution those counts buy, so the owner's §15-Q1 choice is
made with both numbers visible. :func:`write_pilot_report` merges by ``run_id`` (R50: a second pilot
run merges, never replaces) and writes atomically.

Nothing here reads the clock. Every collection is sorted, so no iteration order reaches a rendered
value; the pilot report's only time-like values are the ``mtime``\\ s of the artifacts it cites, so
two runs on the same inputs produce byte-identical output.
"""

from __future__ import annotations

import json
import statistics
from pathlib import Path
from typing import Any, Iterable

import external_benchmark_runner as external
from capability_suite import checkpoint, manifest, scoring

#: The clean baseline directory and file that R48 prefers, relative to the results root.
CLEAN_BASELINE_DIR = "clean-baseline-20261015"
CLEAN_BASELINE_FILE = "measurements.json"
#: The Standard-100 tree and the per-model file the fallback reads.
STANDARD_100_DIR = "standard-100-v1"
#: The minimum number of numeric ``generation_tokens_per_second`` values a model's task list must
#: carry before its median is a rate rather than an anecdote.
MIN_LEGACY_RATES = 50
#: The stated basis of the projection's prefill term (§7's own table got this wrong by leaving it
#: unstated).
PREFILL_BASIS = "scaled from the pilot model; not measured for this model"
#: The stated basis of ``proposed_counts``: an unstated approximation is what §7's table already got
#: wrong, and the owner's window (§15-Q1) is not an argument this function receives, so no search
#: over it is performed.
PROPOSED_BASIS = (
    "the proposed counts are the frozen manifest's suite_counts; no search over the owner's "
    "window is performed"
)

#: The one frozen thread count the clean baseline's frozen profile records.
FROZEN_THREADS = 4

_ITEM_COST_FIELDS = (
    "prompt_tokens",
    "completion_tokens",
    "elapsed_seconds",
    "prompt_tokens_per_second",
    "generation_tokens_per_second",
)

__all__ = [
    "CLEAN_BASELINE_DIR",
    "MIN_LEGACY_RATES",
    "PREFILL_BASIS",
    "PROPOSED_BASIS",
    "STANDARD_100_DIR",
    "build_pilot_report",
    "legacy_decode_rates",
    "per_suite_counts",
    "plan_lines",
    "project_sweep",
    "resolution_table",
    "suite_item_costs",
    "write_pilot_report",
]


def per_suite_counts(tasks: list[dict[str, Any]]) -> dict[str, int]:
    """Return ``{suite: item count}`` over ``tasks``, sorted by suite name.

    The count is of the tasks that will actually run, so a smaller ``--*-items`` run prints its own
    ``n`` rather than the manifest's allocation.
    """
    counts: dict[str, int] = {}
    for task in tasks:
        suite = task.get("suite")
        if isinstance(suite, str) and suite:
            counts[suite] = counts.get(suite, 0) + 1
    return {suite: counts[suite] for suite in sorted(counts)}


def _per_stratum_counts(tasks: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    """Return ``{suite: {stratum: count}}`` over ``tasks``, both levels sorted."""
    counts: dict[str, dict[str, int]] = {}
    for task in tasks:
        suite = task.get("suite")
        stratum = task.get("stratum")
        if not isinstance(suite, str) or not suite:
            continue
        if not isinstance(stratum, str) or not stratum:
            continue
        counts.setdefault(suite, {})
        counts[suite][stratum] = counts[suite].get(stratum, 0) + 1
    return {suite: {stratum: counts[suite][stratum] for stratum in sorted(counts[suite])}
            for suite in sorted(counts)}


def _token_budget(tasks: list[dict[str, Any]]) -> dict[str, int]:
    """Return ``{suite: sum of output_token_cap}``: the budget, summed from the tasks themselves."""
    budget: dict[str, int] = {}
    for task in tasks:
        suite = task.get("suite")
        cap = task.get("output_token_cap")
        if isinstance(suite, str) and suite and _is_number(cap):
            budget[suite] = budget.get(suite, 0) + int(cap)
    return {suite: budget[suite] for suite in sorted(budget)}


def resolution_table(counts: dict[str, int]) -> dict[str, float | None]:
    """Return the 95% half-width in percentage points for each named count.

    Every named count goes through :func:`manifest.resolution_pp` -- the tree's one resolution rule
    -- so a printed figure can never disagree with the manifest. A count below one has no
    resolution and is ``None``, never ``0.0``.
    """
    table: dict[str, float | None] = {}
    for name in sorted(counts):
        value = counts[name]
        if not _is_number(value) or value < 1:
            table[name] = None
        else:
            table[name] = manifest.resolution_pp(int(value))
    return table


def plan_lines(
    manifest_payload: dict[str, Any],
    tasks: list[dict[str, Any]],
    models: tuple[Path, ...],
    settings: dict[str, Any],
    run_id: str,
    disk_free_bytes: int | None,
    available_gib: float | None,
) -> list[str]:
    """Return the printed plan as a list of strings: every number read, never a literal.

    ``manifest_payload`` is the manifest the run measures (the *effective* one when counts were
    overridden), so the printed ``suite_digest`` is the run's own comparability key.
    """
    lines: list[str] = []
    lines.append(
        f"protocol: {manifest_payload.get('protocol')} {manifest_payload.get('protocol_version')}"
    )
    lines.append(f"run_id: {run_id}")
    lines.append(f"manifest_sha256: {manifest_payload.get('manifest_sha256')}")
    lines.append(f"manifest_digest: {manifest.manifest_digest(manifest_payload)}")
    lines.append(f"suite_digest: {manifest.suite_digest(manifest_payload)}")
    lines.append(f"comparable_group: {manifest.comparable_group(manifest_payload)}")
    lines.append(f"settings: {json.dumps(settings, sort_keys=True, ensure_ascii=False)}")

    lines.append(f"models ({len(models)}):")
    for model in models:
        lines.append(f"  {external.model_id(model)}  {model.name}")

    counts = per_suite_counts(tasks)
    for suite in counts:
        lines.append(f"n[{suite}]: {counts[suite]}")

    strata = _per_stratum_counts(tasks)
    for suite in strata:
        for stratum in strata[suite]:
            lines.append(f"  {suite} {stratum}: {strata[suite][stratum]}")

    budget = _token_budget(tasks)
    for suite in budget:
        lines.append(f"token budget[{suite}]: {budget[suite]}")

    resolution_input = {suite: counts[suite] for suite in counts}
    categories = manifest.BFCL_AST_CATEGORIES
    ast_count = counts.get("bfcl", 0) - strata.get("bfcl", {}).get(manifest.BFCL_IRRELEVANCE, 0)
    if "bfcl" in counts:
        # the pooled-AST figure is the six categories, not the AST total plus irrelevance (§7)
        resolution_input["bfcl"] = ast_count
    if ast_count >= len(categories):
        resolution_input["bfcl_category"] = ast_count // len(categories)
    resolution = resolution_table(resolution_input)
    for name in resolution:
        value = resolution[name]
        lines.append(f"resolution[{name}]: {'absent' if value is None else value}")

    lines.append(
        f"disk_free_bytes: {'absent' if disk_free_bytes is None else disk_free_bytes}"
    )
    lines.append(
        f"available_gib: {'absent' if available_gib is None else f'{available_gib:.2f}'}"
    )
    return lines


def legacy_decode_rates(root: Path) -> dict[str, tuple[float, str]]:
    """Return ``{model_file: (decode_tokens_per_second, source_path)}``.

    The clean baseline wins over the Standard-100 fallback because it is the uncontended,
    frozen-profile measurement (R48). An absent tree returns ``{}``: a rate that was never
    recorded is absent, never a fabricated zero.
    """
    results = _resolve_results_root(root)
    table = dict(_standard_100_rates(results))
    table.update(_clean_baseline_rates(results))
    return {name: table[name] for name in sorted(table)}


def suite_item_costs(records: list[dict[str, Any]]) -> dict[str, dict[str, float | None]]:
    """Return per-suite medians of the five measured item fields; ``None`` when unmeasured.

    Only records carrying a numeric value for a field contribute to that field's median, so a
    failed item (whose token fields are ``None``) cannot drag an average toward zero: it simply
    contributes nothing.
    """
    by_suite: dict[str, list[dict[str, Any]]] = {}
    for record in records:
        if not isinstance(record, dict):
            continue
        suite = record.get("suite")
        if not isinstance(suite, str) or not suite:
            continue
        by_suite.setdefault(suite, []).append(record)
    costs: dict[str, dict[str, float | None]] = {}
    for suite in sorted(by_suite):
        rows = by_suite[suite]
        costs[suite] = {
            field: _median([row.get(field) for row in rows if _is_number(row.get(field))])
            for field in _ITEM_COST_FIELDS
        }
    return costs


def project_sweep(
    items_by_model: dict[str, list[dict[str, Any]]],
    rates: dict[str, tuple[float, str]],
    counts: dict[str, int],
    model_universe: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Return the projected sweep: a range and a total, with the unestimated models named.

    The per-suite token costs are the pilot's measured medians pooled over every record it
    carries; each model's seconds are those tokens divided by its **recorded** decode rate (and a
    prefill rate scaled from the pilot model, named in :data:`PREFILL_BASIS`). A model with no
    recorded rate is unestimated -- listed and counted, never interpolated and never dropped.

    ``model_universe`` is the full model universe to project for -- the frozen manifest's set (§20).
    Every name in it is in ``model_count`` and in ``models``, and one the pilot never ran and the
    legacy table never rated is named in ``unestimated`` rather than silently absent. When it is
    omitted the universe is the models the records and the rates already name. (It is deliberately
    not named ``models``: the loop below builds a ``models`` list of per-model entries, and a
    shadowed name would let a future edit bind the wrong one.)
    """
    records = [record for name in sorted(items_by_model)
               for record in (items_by_model[name] or [])]
    costs = suite_item_costs(records)
    pilot_decode = _median([
        record.get("generation_tokens_per_second") for record in records
        if isinstance(record, dict) and _is_number(record.get("generation_tokens_per_second"))
    ])

    universe = {name for name in (model_universe or ()) if isinstance(name, str) and name}
    model_names = sorted(set(items_by_model) | set(rates) | universe)
    models: list[dict[str, Any]] = []
    unestimated: list[str] = []
    estimable: list[float] = []
    for name in model_names:
        entry = rates.get(name)
        if entry is None or not _is_number(entry[0]):
            unestimated.append(name)
            models.append({"model_file": name, "estimated": False, "seconds": None,
                           "decode_tokens_per_second": None, "rate_source": None})
            continue
        rate = float(entry[0])
        seconds = _projected_seconds(costs, counts, rate, pilot_decode)
        if seconds is None:
            # nothing could be costed (a missing pilot token rate, or no measured tokens at all):
            # the model is unestimated, never reported as a measured zero
            unestimated.append(name)
            models.append({"model_file": name, "estimated": False, "seconds": None,
                           "decode_tokens_per_second": rate, "rate_source": entry[1]})
            continue
        estimable.append(seconds)
        models.append({"model_file": name, "estimated": True, "seconds": seconds,
                       "decode_tokens_per_second": rate, "rate_source": entry[1]})

    return {
        "model_count": len(model_names),
        "models": models,
        "unestimated": unestimated,
        "seconds_min": min(estimable) if estimable else None,
        "seconds_max": max(estimable) if estimable else None,
        "total_seconds": sum(estimable) if estimable else None,
        "suite_costs": costs,
        "counts": {name: counts[name] for name in sorted(counts)},
        "prefill_basis": PREFILL_BASIS,
    }


def _projected_seconds(
    costs: dict[str, dict[str, float | None]],
    counts: dict[str, int],
    decode_rate: float,
    pilot_decode: float | None,
) -> float | None:
    """Return one model's projected seconds, or ``None`` when no suite could be costed.

    ``None`` -- never ``0.0`` -- when the decode rate is unusable or no suite carries both a
    measured token cost and a scalable prefill rate: missing data must not be read as a measured
    zero-second model.
    """
    if decode_rate <= 0:
        return None
    seconds = 0.0
    contributed = False
    for suite in sorted(costs):
        cost = costs[suite]
        n = _suite_n(counts, suite)
        prompt = cost.get("prompt_tokens")
        completion = cost.get("completion_tokens")
        if n <= 0 or not _is_number(prompt) or not _is_number(completion):
            continue
        prefill = _scaled_prefill(cost.get("prompt_tokens_per_second"), decode_rate, pilot_decode)
        if prefill is None or prefill <= 0:
            continue
        seconds += n * (prompt / prefill + completion / decode_rate)
        contributed = True
    return round(seconds, 3) if contributed else None


def _scaled_prefill(
    pilot_prompt_tps: float | None, decode_rate: float, pilot_decode: float | None
) -> float | None:
    """Return the prefill rate scaled from the pilot's measured prompt rate, or ``None``.

    ``None`` when the pilot never measured a prompt rate or a decode rate, because an unscaled
    prefill term would be a fabricated measurement.
    """
    if not _is_number(pilot_prompt_tps) or not _is_number(pilot_decode) or pilot_decode <= 0:
        return None
    return pilot_prompt_tps * (decode_rate / pilot_decode)


def _suite_n(counts: dict[str, Any], suite: str) -> int:
    """Return one suite's run count, folding BFCL's separately-recorded irrelevance items in.

    ``counts`` may be the manifest's allocation knobs (``bfcl`` and ``bfcl_irrelevance`` separate)
    or the per-suite task counts (``bfcl`` already inclusive); either shape gives the same number.
    """
    if not isinstance(counts, dict):
        return 0
    if suite == "bfcl":
        base = counts.get("bfcl", 0)
        extra = counts.get("bfcl_irrelevance", 0)
        return (base if _is_number(base) else 0) + (extra if _is_number(extra) else 0)
    value = counts.get(suite, 0)
    return value if _is_number(value) else 0


def _resolve_results_root(root: Path) -> Path:
    """Return the results directory: ``root/results`` when it exists, else ``root`` itself.

    Accepts either the project root (the directory holding ``results/``) or the results directory,
    so a caller cannot get the two mixed up and silently read an empty table.
    """
    candidate = Path(root) / "results"
    return candidate if candidate.is_dir() else Path(root)


def _clean_baseline_rates(results: Path) -> dict[str, tuple[float, str]]:
    """Return the clean baseline's frozen-profile decode rates, keyed by ``model_file``."""
    path = results / CLEAN_BASELINE_DIR / CLEAN_BASELINE_FILE
    payload = _load_json(path)
    runs = payload.get("runs")
    if not isinstance(runs, list):
        return {}
    table: dict[str, tuple[float, str]] = {}
    for entry in runs:
        if not isinstance(entry, dict):
            continue
        if entry.get("threads") != FROZEN_THREADS or entry.get("status") != "ok":
            continue
        name = entry.get("model_file")
        rate = entry.get("decode_tokens_per_second")
        if isinstance(name, str) and name and _is_number(rate):
            table[name] = (float(rate), str(path))
    return table


def _standard_100_rates(results: Path) -> dict[str, tuple[float, str]]:
    """Return the newest qualifying Standard-100 run's per-model median decode rates.

    A run qualifies when at least one of its per-model ``tasks`` lists carries
    :data:`MIN_LEGACY_RATES` numeric ``generation_tokens_per_second`` values; runs are tried newest
    first by directory name, so a smoke run with ten items cannot displace the real one. A model's
    key is its recorded ``model_file``, read from the run's own ``model.json``: the slug is not the
    file name and guessing one from the other would be a second rule.
    """
    base = results / STANDARD_100_DIR
    if not base.is_dir():
        return {}
    summaries = sorted(base.glob(f"*/summary.json"),
                       key=lambda path: path.parent.name, reverse=True)
    for path in summaries:
        run_dir = path.parent
        payload = _load_json(path)
        model_summaries = payload.get("model_summaries")
        if not isinstance(model_summaries, list):
            continue
        table: dict[str, tuple[float, str]] = {}
        for summary in model_summaries:
            if not isinstance(summary, dict):
                continue
            tasks = summary.get("tasks")
            if not isinstance(tasks, list):
                continue
            values = [task.get("generation_tokens_per_second") for task in tasks
                      if isinstance(task, dict)
                      and _is_number(task.get("generation_tokens_per_second"))]
            if len(values) < MIN_LEGACY_RATES:
                continue
            slug = summary.get("model")
            if not isinstance(slug, str) or not slug:
                continue
            model_file = _load_json(run_dir / slug / "model.json").get("model_file")
            if not isinstance(model_file, str) or not model_file:
                continue
            table[model_file] = (float(statistics.median(values)), str(path))
        if table:
            return table
    return {}


def _median(values: list[float]) -> float | None:
    """Return the median of ``values``, or ``None`` when there is no measurement."""
    return statistics.median(values) if values else None


def _load_json(path: Path) -> dict[str, Any]:
    """Return ``path``'s JSON object, or ``{}``: a malformed artifact is not a measurement."""
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def build_pilot_report(
    run_dir: Path,
    manifest_payload: dict[str, Any],
    counts: dict[str, int],
    root: Path,
) -> dict[str, Any]:
    """Return the pilot's report: the measured costs, the real capability number and the projection.

    ``run_dir`` is the pilot run's directory (``runs/<run_id>``); every ``<model_key>/items.jsonl``
    under it is read with :func:`capability_suite.checkpoint.load_jsonl`. ``counts`` are the counts
    the pilot actually ran (recorded as ``candidate_counts``); ``manifest_payload``'s
    ``suite_counts`` are the counts the manifest proposes to freeze, and the projection and the
    resolution are computed at **those** counts, because §9.9 asks for the projected sweep time of
    the row §15-Q1 chooses -- the owner then sees the cost and the resolution together.

    ``capability`` is §10.2's number, per model and pooled, through
    :func:`capability_suite.scoring.mmlu_pro_summary`; an absent measurement stays ``None``. Every
    model the run recorded is accounted for: a directory with a ``model.json`` but no
    ``items.jsonl`` (a refusal, an abort before the first item, a file-changed abort) is listed in
    ``unmeasured`` **and** added to the projection's model set, so it is named in ``unestimated``
    rather than silently absent. The manifest's own ``models`` set (§20) is fed to the projection
    too, so a model this pilot never ran and no legacy table ever rated is named in
    ``unestimated`` rather than dropped from the plan. ``run_status`` is the status the cited
    ``run.json`` recorded, and ``None`` when there is none -- never a fabricated ``"completed"``. No
    wall-clock is recorded, so two runs on the same inputs produce the same payload.
    """
    run_dir = Path(run_dir)
    models: list[dict[str, Any]] = []
    unmeasured: list[dict[str, Any]] = []
    records_by_model: list[list[dict[str, Any]]] = []
    items_by_model: dict[str, list[dict[str, Any]]] = {}
    cited: list[Path] = []

    for model_dir in _model_directories(run_dir):
        checkpoint_path = model_dir / checkpoint.CHECKPOINT_NAME
        identity_path = model_dir / checkpoint.MODEL_JSON_NAME
        resource_path = model_dir / checkpoint.RESOURCE_NAME
        model_key = model_dir.name
        model_file = _load_json(identity_path).get("model_file")
        if not isinstance(model_file, str) or not model_file:
            # the model directory's key is the recorded alias, not the file name; a run whose
            # identity artifact is absent is named by the key rather than by a fabricated file name
            model_file = model_key
        if not checkpoint_path.is_file():
            # R75: recorded but never measured -- it must not vanish from either list
            status = _load_json(resource_path).get("status")
            unmeasured.append({
                "model_key": model_key,
                "model_file": model_file,
                "status": status if isinstance(status, str) else None,
            })
            items_by_model.setdefault(model_file, [])
            if identity_path.is_file():
                cited.append(identity_path)
            if resource_path.is_file():
                cited.append(resource_path)
            continue
        records = checkpoint.load_jsonl(checkpoint_path)
        models.append({
            "model_key": model_key,
            "model_file": model_file,
            "suite_costs": suite_item_costs(records),
            "capability": scoring.mmlu_pro_summary(records),
        })
        records_by_model.append(records)
        items_by_model[model_file] = records
        cited.append(checkpoint_path)
        if identity_path.is_file():
            cited.append(identity_path)

    run_json_path = run_dir / checkpoint.RUN_JSON_NAME
    run_json = _load_json(run_json_path)
    run_id = run_json.get("run_id")
    if not isinstance(run_id, str) or not run_id:
        run_id = run_dir.name
    run_status = run_json.get("status")
    if not isinstance(run_status, str) or not run_status:
        run_status = None
    if run_json_path.is_file():
        cited.append(run_json_path)

    all_records = [record for records in records_by_model for record in records]
    rates = legacy_decode_rates(root)
    proposed_counts = _sorted_counts(manifest_payload.get("suite_counts"))
    projected = project_sweep(items_by_model, rates, proposed_counts,
                              model_universe=_manifest_models(manifest_payload))

    return {
        "protocol_version": manifest_payload.get("protocol_version"),
        "run_id": run_id,
        "run_status": run_status,
        "models": models,
        "unmeasured": unmeasured,
        "suite_costs": suite_item_costs(all_records),
        "capability": {"mmlu_pro": scoring.mmlu_pro_summary(all_records)},
        "candidate_counts": _sorted_counts(counts),
        "proposed_counts": proposed_counts,
        "proposed_basis": PROPOSED_BASIS,
        "projected": projected,
        "unestimated": list(projected["unestimated"]),
        "resolution": resolution_table(proposed_counts),
        "source_artifacts": _source_artifacts(cited, rates),
    }


def write_pilot_report(path: Path, payload: dict[str, Any]) -> None:
    """Merge one run's report into ``path`` by ``run_id`` and write it atomically.

    R50's rule, applied to the pilot report: a second pilot run must merge rather than replace, so
    the existing runs are kept and this payload's entry (keyed by its ``run_id``) is added or
    replaced, sorted by ``run_id``. :func:`capability_suite.checkpoint.write_json` is the tree's one
    atomic writer.

    R74: the merge is keyed on ``run_id`` here rather than delegated to
    ``run_clean_baseline.merge_provenance``, which hardcodes ``model_file`` -- importing it for a
    ``run_id``-keyed merge would silently drop every prior pilot. Accepted exception; carried to the
    final whole-branch review.
    """
    path = Path(path)
    recorded = _load_json(path).get("runs")
    runs = recorded if isinstance(recorded, list) else []
    merged: dict[str, dict[str, Any]] = {}
    for run in runs:
        if isinstance(run, dict) and isinstance(run.get("run_id"), str):
            merged.setdefault(run["run_id"], run)
    run_id = payload.get("run_id")
    if isinstance(run_id, str) and run_id:
        merged[run_id] = payload
    checkpoint.write_json(path, {
        "protocol_version": payload.get("protocol_version"),
        "runs": [merged[key] for key in sorted(merged)],
    })


def _model_directories(run_dir: Path) -> list[Path]:
    """Return the run's model directories that carry an ``items.jsonl`` **or** a ``model.json``.

    A directory with only a ``model.json`` is a model the run recorded but never measured -- an
    abort before the first item, or a file-changed abort -- so it is returned too rather than
    gated out; R75 requires that no recorded model vanish.
    """
    if not run_dir.is_dir():
        return []
    return [path for path in sorted(run_dir.iterdir())
            if path.is_dir() and ((path / checkpoint.CHECKPOINT_NAME).is_file()
                                  or (path / checkpoint.MODEL_JSON_NAME).is_file())]


def _sorted_counts(value: Any) -> dict[str, int]:
    """Return ``{name: count}`` for the recorded integer counts, sorted; a non-integer is absent."""
    if not isinstance(value, dict):
        return {}
    return {name: value[name] for name in sorted(value)
            if isinstance(value[name], int) and not isinstance(value[name], bool)}


def _manifest_models(manifest_payload: dict[str, Any]) -> list[str]:
    """Return the manifest's frozen model set as names, or ``[]`` when it records none.

    This is the projection's universe (§20): a manifest model the pilot never ran and the legacy
    table never rated is still named in ``unestimated`` rather than silently absent from the plan.
    A non-list or a non-string entry is skipped rather than fabricated -- an empty universe leaves
    the models the records and the rates already name untouched.
    """
    models = manifest_payload.get("models")
    if not isinstance(models, list):
        return []
    return [name for name in models if isinstance(name, str) and name]


def _source_artifacts(
    cited: list[Path], rates: dict[str, tuple[float, str]]
) -> list[dict[str, Any]]:
    """Return the cited artifacts with their mtime and SHA-256, sorted by path.

    The evidence the report rests on: the item records it read and the rate artifacts it read them
    against. An artifact that is not on disk is not cited rather than recorded with a fabricated
    mtime; the ``mtime``\\ s are the artifacts' own, which is what keeps two runs on the same inputs
    byte-identical.
    """
    paths = {Path(item) for item in cited}
    paths.update(Path(source) for _, source in rates.values())
    entries: list[dict[str, Any]] = []
    for path in sorted(paths, key=lambda item: str(item)):
        if not path.is_file():
            continue
        entries.append({
            "path": str(path),
            "mtime": path.stat().st_mtime,
            "sha256": external.sha256_file(path),
        })
    return entries
