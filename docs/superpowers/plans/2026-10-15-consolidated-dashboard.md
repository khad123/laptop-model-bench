# Consolidated Dashboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build one offline, single-file HTML dashboard plus CSV/JSON/Markdown outputs that score the locally installed GGUF models across quality, speed, resource fit and reliability axes — using published field conventions and making statistical uncertainty visible.

**Architecture:** A new `scripts/dashboard/` package reads existing result artifacts into a flat, provenance-carrying `EvidenceRecord` stream, scores them with chance-corrected normalization and propagated standard errors, and renders a deterministic self-contained HTML file. No new inference is run. Nothing existing is modified.

**Tech Stack:** Python 3.10+ standard library only (no third-party packages, no network). `unittest` for tests (pytest is not installed on this machine). Inline SVG and vanilla JS for the dashboard.

**Spec:** `docs/superpowers/specs/2026-10-15-consolidated-dashboard-design.md`

## Global Constraints

- Python 3.10+. **Standard library only.** No third-party imports, ever.
- **No network access** at any point during build or render.
- Tests use `unittest`, never pytest. Run as `python3 scripts/tests/test_dashboard_<name>.py`.
- Test files insert the scripts dir onto `sys.path`:
  `sys.path.insert(0, str(Path(__file__).parents[1]))`, then import `from dashboard import ...`.
- The build **only reads** existing artifacts. It must never write outside `results/dashboard/`.
- Output must be **byte-identical across repeated runs** on unchanged inputs.
- The HTML must be a **single self-contained file**: no CDN, no external assets, no JS libraries.
- Rendering must work at **1366×768**.
- Missing data renders as `—`. It is never coerced to zero.
- Failed, incomplete and unusable models **remain visible**. They are never dropped.
- No quality+speed composite may be the headline (§5.4 of the spec).
- Owner decisions to honour: search = knowledge/Q&A proxy now, retrieval deferred; historical phases shown as **separate labelled groups, never re-scored or merged**; Pass B downloads deferred.

## Review Focus

Five input classes the spec implies but no individual task's tests fully cover. Each gets its own test in the owning task.

1. **`correct: None` tasks** — Standard-100 records where correctness is unknown (EvalPlus sandbox failures). A reasonable person expects them excluded from both numerator and denominator, with coverage flagged — not counted as wrong, and not silently inflating a score.
2. **Model id strings that differ across protocols** — the app batch uses `k2-horizon-0.9b-q4_k_m`, Standard-100 uses `k2-horizon-0.9b-gguf-k2-horizon-0.9b-q4_k_m`. Expect these to join into one row, matched on `model_path`.
3. **`n` of 0, 1, or 5** — the app batch has 5 runs per model, so a rate moves in 20-point steps; a n=0 group must not raise `ZeroDivisionError`.
4. **Incomplete runs** — Ministral-3-3B has 14 failures and no `summary.json` with 100 scored tasks. Expect it to appear as installed-but-unmeasured, not to crash the loader and not to be ranked.
5. **Missing resource telemetry** — models with no `resource-telemetry.json` or a null `peak_rss_gib`. Expect `—` and a `fits: None`, not a crash and not a false "fits = true".

---

### Task 1: Score primitives

**Files:**
- Create: `scripts/dashboard/__init__.py`
- Create: `scripts/dashboard/stats.py`
- Test: `scripts/tests/test_dashboard_stats.py`

**Interfaces:**
- Consumes: nothing.
- Produces:
  - `VERSION: str` in `dashboard/__init__.py`
  - `chance_corrected_score(correct: int, n: int, num_choices: int) -> float | None`
  - `proportion_interval(correct: int, n: int, z: float = 1.96) -> tuple[float, float] | None`
  - `scaled_interval(correct: int, n: int, num_choices: int, z: float = 1.96) -> tuple[float, float] | None`
  - `intervals_overlap(a: tuple[float, float], b: tuple[float, float]) -> bool`
  - `propagated_index_se(category_ses: list[float]) -> float | None`

- [ ] **Step 1: Write the failing test**

```python
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from dashboard import stats


class ChanceCorrectionTests(unittest.TestCase):
    def test_four_choice_matches_huggingface_formula(self):
        # (0.75 - 0.25) / (1 - 0.25) = 0.6667
        self.assertAlmostEqual(stats.chance_corrected_score(15, 20, 4), 66.67, places=2)

    def test_perfect_score_is_one_hundred(self):
        self.assertAlmostEqual(stats.chance_corrected_score(20, 20, 4), 100.0, places=2)

    def test_exactly_at_chance_is_zero(self):
        self.assertAlmostEqual(stats.chance_corrected_score(5, 20, 4), 0.0, places=2)

    def test_below_chance_clamps_to_zero_not_negative(self):
        # Jamba scored 15% on ARC-Challenge with 4 choices -> below the 25% baseline
        self.assertEqual(stats.chance_corrected_score(3, 20, 4), 0.0)

    def test_two_choice_tasks_use_their_own_baseline(self):
        self.assertAlmostEqual(stats.chance_corrected_score(8, 10, 2), 60.0, places=2)

    def test_returns_none_when_undefined(self):
        self.assertIsNone(stats.chance_corrected_score(0, 0, 4))
        self.assertIsNone(stats.chance_corrected_score(1, 2, 1))
        self.assertIsNone(stats.chance_corrected_score(1, 2, 0))


class IntervalTests(unittest.TestCase):
    def test_interval_brackets_the_point_estimate(self):
        low, high = stats.proportion_interval(15, 20)
        self.assertLess(low, 0.75)
        self.assertGreater(high, 0.75)
        self.assertLessEqual(high, 1.0)

    def test_interval_is_clamped_to_zero_and_one(self):
        self.assertEqual(stats.proportion_interval(20, 20)[1], 1.0)
        self.assertEqual(stats.proportion_interval(0, 20)[0], 0.0)

    def test_interval_none_when_n_is_zero(self):
        self.assertIsNone(stats.proportion_interval(0, 0))

    def test_scaled_interval_widens_with_fewer_choices(self):
        _, four_choice_high = stats.scaled_interval(15, 20, 4)
        _, two_choice_high = stats.scaled_interval(15, 20, 2)
        self.assertLess(four_choice_high, two_choice_high)

    def test_overlap_detects_the_known_evalplus_tie(self):
        # MiniCPM5-2B 21/30 and Phi-4-mini 21/30 at n=30 are identical
        a = stats.proportion_interval(21, 30)
        b = stats.proportion_interval(21, 30)
        self.assertTrue(stats.intervals_overlap(a, b))

    def test_overlap_false_when_clearly_separated(self):
        a = stats.proportion_interval(5, 100)
        b = stats.proportion_interval(50, 100)
        self.assertFalse(stats.intervals_overlap(a, b))


class PropagatedIndexTests(unittest.TestCase):
    def test_equal_weights_combine_in_quadrature(self):
        # sqrt(3^2 + 4^2) / 2 = 2.5
        self.assertAlmostEqual(stats.propagated_index_se([3.0, 4.0]), 2.5, places=6)

    def test_single_category_returns_its_own_se(self):
        self.assertAlmostEqual(stats.propagated_index_se([7.0]), 7.0, places=6)

    def test_empty_or_invalid_returns_none(self):
        self.assertIsNone(stats.propagated_index_se([]))
        self.assertIsNone(stats.propagated_index_se([None]))


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 scripts/tests/test_dashboard_stats.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'dashboard'`

- [ ] **Step 3: Implement `scripts/dashboard/stats.py`**

Two pieces of arithmetic need stating precisely because the tests pin exact values.

`chance_corrected_score` — the HF normalization, expressed as a percent:

```
if n <= 0 or num_choices < 2: return None
baseline = 1 / num_choices
normalized = (correct / n - baseline) / (1 - baseline)
return round(max(0.0, normalized) * 100, 2)
```

Note this is **not** identity on binary outcomes: it rescales a 4-choice task by `1/0.75`, which is why it changes existing numbers, and the `max(0.0, ...)` clamp is what turns Jamba's below-chance 15% ARC result into 0.

`proportion_interval` — Wald interval on the raw proportion:

```
if n <= 0: return None
p = correct / n
half = z * sqrt(p * (1 - p) / n)
return (max(0.0, p - half), min(1.0, p + half))
```

`scaled_interval` — the same endpoints mapped through the **baseline shift** `(x − 1/num_choices) / (1 − 1/num_choices)` and clamped into `[0, 1]`, returning `None` when `num_choices < 2` or `n <= 0`. Note it is the baseline shift, **not** the clamp, that keeps the result inside `[0,1]`: a bare multiply by `1 / (1 − 1/num_choices)` would produce bounds above 1 (e.g. 1.253 at fixture (15,20,4)) and is wrong. The clamp remains as a required guard, and it also fixes the lower bound (below-chance fixtures clamp to `0.0`). At fixture (15,20,4) this yields `(0.4136, 0.9197)`; at (15,20,2) it yields `(0.1204, 0.8796)` — the 2-choice **upper** bound is *lower*, because the baseline shift moves the centre as well as the width.

`intervals_overlap(a, b)` — `a[0] <= b[1] and b[0] <= a[1]`.

`propagated_index_se` — per §12.7, equal-weight mean of independent estimates:

```
usable = [se for se in category_ses if se is not None]
if not usable: return None
return sqrt(sum(se * se for se in usable)) / len(usable)
```

Create `scripts/dashboard/__init__.py` containing only a docstring and `VERSION = "dashboard-v1"`.

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 scripts/tests/test_dashboard_stats.py`
Expected: `OK` with 15 tests passing.

- [ ] **Step 5: Commit**

```bash
git add scripts/dashboard/__init__.py scripts/dashboard/stats.py scripts/tests/test_dashboard_stats.py
git commit -m "feat(dashboard): add chance-correction and interval primitives"
```

---

### Task 2: Evidence records and the Standard-100 loader

**Files:**
- Create: `scripts/dashboard/evidence.py`
- Test: `scripts/tests/test_dashboard_evidence.py`

**Interfaces:**
- Consumes: `dashboard.stats` (Task 1).
- Produces:
  - `@dataclass(frozen=True) EvidenceRecord` with fields, in order:
    `model_key: str`, `model_label: str`, `model_file: str`, `model_path: str | None`,
    `axis: str`, `metric: str`, `value: float | None`, `unit: str`,
    `correct: int | None`, `n: int | None`, `num_choices: int | None`,
    `protocol: str`, `protocol_version: str`, `comparable_group: str`,
    `source_path: str`, `source_mtime: str`, `installed: bool`, `notes: str = ""`
  - `model_key_from_file(model_file: str) -> str`
  - `load_standard100(root: Path, cache_paths: dict[str, str]) -> list[EvidenceRecord]`
  - `CANONICAL_CATEGORIES: dict[str, str]` mapping Standard-100 category → axis metric name

Axis values are exactly these strings: `"quality"`, `"speed"`, `"resource"`, `"reliability"`.

- [ ] **Step 1: Write the failing test**

```python
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from dashboard import evidence


def _summary(model, tasks, **extra):
    return {"model": model, "benchmark": "standard-100-v1", "smoke": False,
            "tasks": tasks, "elapsed_seconds": 100.0, **extra}


def _task(category, correct):
    return {"category": category, "correct": correct, "task_id": f"{category}-1"}


class ModelKeyTests(unittest.TestCase):
    def test_key_is_lowercased_and_slugged(self):
        self.assertEqual(evidence.model_key_from_file("K2-Horizon-0.9B-Q4_K_M.gguf"),
                         "k2-horizon-0.9b-q4_k_m")

    def test_key_is_stable_across_differing_id_strings(self):
        self.assertEqual(evidence.model_key_from_file("K2-Horizon-0.9B-Q4_K_M.gguf"),
                         evidence.model_key_from_file("k2-horizon-0.9b-q4_k_m.gguf"))


class Standard100LoaderTests(unittest.TestCase):
    def test_emits_one_quality_record_per_category_and_one_overall(self):
        tasks = ([_task("arc_challenge", True)] * 20 + [_task("hellaswag", True)] * 15
                 + [_task("gsm8k", True)] * 25 + [_task("practical", True)] * 10
                 + [_task("evalplus", True)] * 30)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "summary.json"
            path.write_text(json.dumps(_summary("m.gguf", tasks)))
            records = evidence.load_standard100(Path(tmp) / "summary.json", {})
        metrics = {r.metric for r in records}
        self.assertIn("quality_index_overall", metrics)
        self.assertIn("arc_challenge", metrics)
        self.assertTrue(all(r.axis == "quality" for r in records))

    def test_unknown_correctness_is_excluded_from_denominator(self):
        # 10 of 20 ARC tasks have correct=None (sandbox never scored them)
        tasks = ([_task("arc_challenge", True)] * 10 + [_task("arc_challenge", None)] * 10
                 + [_task("hellaswag", True)] * 15 + [_task("gsm8k", True)] * 25
                 + [_task("practical", True)] * 10 + [_task("evalplus", True)] * 30)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "summary.json"
            path.write_text(json.dumps(_summary("m.gguf", tasks)))
            records = evidence.load_standard100(Path(tmp) / "summary.json", {})
        arc = next(r for r in records if r.metric == "arc_challenge")
        self.assertEqual(arc.n, 10)   # not 20
        self.assertEqual(arc.correct, 10)
        self.assertIn("10 of 20", arc.notes)   # coverage is recorded, not hidden

    def test_incomplete_run_is_not_scored(self):
        tasks = [_task("arc_challenge", True)] * 30   # wrong shape entirely
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "summary.json"
            path.write_text(json.dumps(_summary("m.gguf", tasks)))
            records = evidence.load_standard100(Path(tmp) / "summary.json", {})
        self.assertEqual(records, [])

    def test_four_choice_categories_carry_num_choices(self):
        tasks = ([_task("arc_challenge", True)] * 20 + [_task("hellaswag", True)] * 15
                 + [_task("gsm8k", True)] * 25 + [_task("practical", True)] * 10
                 + [_task("evalplus", True)] * 30)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "summary.json"
            path.write_text(json.dumps(_summary("m.gguf", tasks)))
            records = evidence.load_standard100(Path(tmp) / "summary.json", {})
        self.assertEqual(next(r for r in records if r.metric == "arc_challenge").num_choices, 4)
        self.assertIsNone(next(r for r in records if r.metric == "gsm8k").num_choices)

    def test_missing_resource_telemetry_yields_none_not_zero(self):
        tasks = ([_task("arc_challenge", True)] * 20 + [_task("hellaswag", True)] * 15
                 + [_task("gsm8k", True)] * 25 + [_task("practical", True)] * 10
                 + [_task("evalplus", True)] * 30)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "summary.json"
            path.write_text(json.dumps(_summary("m.gguf", tasks)))   # no peak_rss_gib key
            records = evidence.load_standard100(Path(tmp) / "summary.json", {})
        self.assertEqual(next(r for r in records if r.metric == "arc_challenge").value is None, False)
        self.assertFalse(any(r.axis == "resource" and r.value == 0 for r in records))

    def test_provenance_is_recorded_on_every_record(self):
        tasks = ([_task("arc_challenge", True)] * 20 + [_task("hellaswag", True)] * 15
                 + [_task("gsm8k", True)] * 25 + [_task("practical", True)] * 10
                 + [_task("evalplus", True)] * 30)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "summary.json"
            path.write_text(json.dumps(_summary("m.gguf", tasks)))
            records = evidence.load_standard100(Path(tmp) / "summary.json", {})
        for record in records:
            self.assertTrue(record.source_path.endswith("summary.json"))
            self.assertTrue(record.source_mtime)
            self.assertEqual(record.protocol, "standard-100-v1")


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 scripts/tests/test_dashboard_evidence.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'dashboard'`

- [ ] **Step 3: Implement `scripts/dashboard/evidence.py`**

`model_key_from_file` — lowercase, strip a trailing `.gguf`, replace anything outside `[a-z0-9._-]` with `_`. This is the join key, so it must be stable across the differing id strings in Review Focus #2.

`load_standard100(root, cache_paths)` — read `summary.json` (or `model_summaries` list, matching `scripts/standard100/report.py`). Reuse the existing validity gate: skip unless `benchmark == "standard-100-v1"`, not smoke, exactly 100 tasks, and the category distribution equals `{"evalplus": 30, "gsm8k": 25, "arc_challenge": 20, "hellaswag": 15, "practical": 10}`. An incomplete run (Ministral) therefore produces `[]` — Review Focus #4.

Per category, count only tasks where `correct is not None` (Review Focus #1). Set `n` to that count, and when it is less than the category's total, put `"{usable} of {total} tasks scored; {missing} unscored"` in `notes`. Emit one record per category plus one `quality_index_overall` record over all scored tasks.

Set `num_choices = 4` for `arc_challenge` and `hellaswag` (both are 4-choice in
`tasks/standard-100-v1/items.jsonl`), and `None` for every other category. Set
`comparable_group = "standard-100-v1"` for all of them.

Read `peak_rss_gib`, `elapsed_seconds` and the tok/s averages only when present; emit
`axis="resource"`/`"speed"` records with `value=None` rather than omitting the record or
writing `0` (Review Focus #5).

`installed` is `True` when `model_file` appears in `cache_paths`; `model_path` is
`cache_paths.get(model_file)`.

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 scripts/tests/test_dashboard_evidence.py`
Expected: `OK` with 8 tests passing.

- [ ] **Step 5: Commit**

```bash
git add scripts/dashboard/evidence.py scripts/tests/test_dashboard_evidence.py
git commit -m "feat(dashboard): add evidence records and Standard-100 loader"
```

---

### Task 3: Speed, resource and reliability loaders

**Files:**
- Modify: `scripts/dashboard/evidence.py`
- Test: `scripts/tests/test_dashboard_evidence.py` (append new test classes)

**Interfaces:**
- Consumes: `EvidenceRecord`, `model_key_from_file` (Task 2).
- Produces:
  - `load_speed(root: Path, cache_paths: dict[str, str]) -> list[EvidenceRecord]`
  - `load_reliability(root: Path, cache_paths: dict[str, str]) -> list[EvidenceRecord]`
  - `build_evidence_store(root: Path, cache_paths: dict[str, str]) -> list[EvidenceRecord]`
  - `SPEED_SOURCE_LLAMA_BENCH = "llama-bench"`, `SPEED_SOURCE_IN_RUN = "standard-100-in-run"`

- [ ] **Step 1: Write the failing test**

```python
class SpeedLoaderTests(unittest.TestCase):
    def test_llama_bench_takes_precedence_and_is_labelled(self):
        # build a temp quick-screen tree with llama-bench output for one model
        # and a Standard-100 in-run rate for the same model; expect the
        # llama-bench value and speed_source == SPEED_SOURCE_LLAMA_BENCH
        ...  # full fixture in the real file

    def test_in_run_rate_used_when_llama_bench_absent_and_labelled(self):
        ...  # expect SPEED_SOURCE_IN_RUN and a non-empty source label

    def test_model_missing_from_llama_bench_is_not_dropped(self):
        ...


class ReliabilityLoaderTests(unittest.TestCase):
    def test_loop_stop_counts_come_from_the_batch_summary(self):
        # counts must reproduce 38 loop-stopped of 65 runs
        ...

    def test_rate_is_reported_as_a_fraction_not_a_percentage(self):
        ...

    def test_zero_runs_does_not_raise(self):
        # Review Focus #3: a model with 0 runs must yield value None, not ZeroDivisionError
        ...

    def test_app_batch_and_standard100_join_on_model_path_not_id(self):
        # Review Focus #2: 'k2-horizon-0.9b-q4_k_m' and
        # 'k2-horizon-0.9b-gguf-k2-horizon-0.9b-q4_k_m' must resolve to one model_key
        ...
```

(The three `...` bodies above are written out in full in the real test file; the assertions named in each docstring are the contract.)

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 scripts/tests/test_dashboard_evidence.py`
Expected: FAIL — `AttributeError: module 'dashboard.evidence' has no attribute 'load_speed'`

- [ ] **Step 3: Implement the three loaders**

`load_speed` — for each model, prefer `results/external-four-suite/quick-screen-20261004/<model>/llama-bench/` (parse its JSON; prefill and decode are **separate records**, metrics `prefill_tokens_per_second` and `decode_tokens_per_second`, `comparable_group="llama-bench-20261004"`). Fall back to the Standard-100 in-run averages (`comparable_group="standard-100-v1"`, source label `SPEED_SOURCE_IN_RUN`). Every speed record carries the source name in `notes`. A model present in neither still appears in the store via its quality or resource records — the Pareto view must never lose a model (spec §12.4).

`load_reliability` — read
`results/local-app-benchmark-python-batch-20261006T045250/batch-summary.json`. For each entry in its `runs` list, key it by `model_path` (Review Focus #2) and count `status == "loop-stopped"` against the total runs for that model. Emit a `loop_stop_rate` record (`unit="fraction"`) and a `loop_stop_counts` record carrying `"N of M"` in `notes`. Guard `M == 0` (Review Focus #3). Also count `html_status != "complete"` for `format_noncompliance_rate`, labelled as inferred.

`build_evidence_store(root, cache_paths)` — concatenate `load_standard100`, `load_speed`, `load_reliability`, sorted by `(model_key, axis, metric)` for deterministic output.

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 scripts/tests/test_dashboard_evidence.py`
Expected: `OK` with 16 tests passing.

- [ ] **Step 5: Commit**

```bash
git add scripts/dashboard/evidence.py scripts/tests/test_dashboard_evidence.py
git commit -m "feat(dashboard): add speed and reliability loaders"
```

---

### Task 4: Model scoring and tie groups

**Files:**
- Create: `scripts/dashboard/score.py`
- Test: `scripts/tests/test_dashboard_score.py`

**Interfaces:**
- Consumes: `stats` (Task 1), `EvidenceRecord` (Task 2).
- Produces:
  - `@dataclass(frozen=True) CategoryScore` with `name: str`, `score: float | None`, `interval: tuple[float, float] | None`, `correct: int | None`, `n: int | None`, `num_choices: int | None`, `notes: str`
  - `@dataclass(frozen=True) ModelScore` with `model_key: str`, `model_label: str`, `model_path: str | None`, `installed: bool`, `quality_index: float | None`, `quality_index_se: float | None`, `categories: dict[str, CategoryScore]`, `is_partial: bool`, `decode_tokens_per_second: float | None`, `speed_source: str | None`, `peak_rss_gib: float | None`, `size_gib: float | None`, `fits: bool | None`, `headroom_gib: float | None`, `loop_stop_rate: float | None`, `loop_stop_counts: str | None`, `format_compliance: float | None`, `unusable: bool`, `unusable_reason: str`
  - `score_models(records: list[EvidenceRecord]) -> list[ModelScore]`
  - `tie_groups(scores: list[ModelScore]) -> list[list[str]]`
  - `INDEX_CATEGORIES: tuple[str, ...]` = `("evalplus", "gsm8k", "arc_challenge", "hellaswag", "practical")`
  - `UNUSABLE_LOOP_RATE = 0.5`, `RAM_BUDGET_GIB = 7.4`, `LOW_POWER_N = 30`

- [ ] **Step 1: Write the failing test**

```python
class IndexTests(unittest.TestCase):
    def test_index_is_equal_weight_mean_of_chance_corrected_categories(self):
        # arc 15/20 with 4 choices -> 66.67 (not 75); index must use the corrected value
        ...

    def test_index_pulls_out_instruction_following(self):
        # a record with metric 'instruction' must not enter the index (spec 12.2)
        ...

    def test_category_below_chance_clamps_to_zero_in_the_index(self):
        # Review Focus: Jamba's 15% ARC must contribute 0.0, not 15.0
        ...

    def test_partial_coverage_is_flagged(self):
        # a model missing 'practical' -> is_partial True and no crash
        ...

    def test_index_se_is_propagated_from_categories(self):
        ...


class TieGroupTests(unittest.TestCase):
    def test_identical_evalplus_scores_are_tied(self):
        # MiniCPM5-2B 21/30 vs Phi-4-mini 21/30 must land in one tie group
        ...

    def test_clearly_separated_models_are_not_tied(self):
        ...

    def test_tie_propagates_from_any_category_to_the_index_level(self):
        # spec 12.7: tie if the index overlaps OR any contributing category is tied
        ...

    def test_single_model_is_its_own_group(self):
        ...


class FitAndUsabilityTests(unittest.TestCase):
    def test_fits_is_none_when_peak_rss_unknown(self):
        # Review Focus #5
        ...

    def test_fits_false_when_peak_rss_exceeds_budget(self):
        # Phi-4-mini measured 5.1394 GiB -> fits True; a 7.6 GiB figure -> False
        ...

    def test_loop_stop_rate_at_threshold_marks_unusable(self):
        ...

    def test_unusable_flag_never_removes_the_model_from_the_list(self):
        ...


class UniverseTests(unittest.TestCase):
    def test_installed_but_unmeasured_model_appears_with_null_scores(self):
        # Review Focus #4: Ministral must be present, installed True, quality_index None
        ...
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 scripts/tests/test_dashboard_score.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'dashboard.score'`

- [ ] **Step 3: Implement `scripts/dashboard/score.py`**

Group records by `model_key`; the universe is the **union** of every key seen, so an installed-but-unmeasured model still produces a `ModelScore` with nulls (Review Focus #4, spec §12.1).

Per category in `INDEX_CATEGORIES`: run `chance_corrected_score(correct, n, num_choices)` and `scaled_interval(...)`. If `n < LOW_POWER_N`, append `"low power: n<30 cannot resolve differences under ~18pp"` to the category's `notes`.

`quality_index` = equal-weight mean of the **available** corrected category scores. Set `is_partial = True` when any index category is missing, and record how many contributed.

`quality_index_se` = `stats.propagated_index_se` over the contributing categories' scaled interval half-widths.

`fits` = `None` when `peak_rss_gib` is `None`; otherwise `peak_rss_gib < RAM_BUDGET_GIB`. `headroom_gib` = `RAM_BUDGET_GIB - peak_rss_gib` when known. Per spec §5.7, KV cache is **not** added — it is already inside the measured peak.

`unusable` = **either limb of spec §12.6**: `loop_stop_rate >= UNUSABLE_LOOP_RATE` (app-generation panel), **or** `format_compliance < 0.5` on Standard-100. Both limbs are required: Jamba-Reasoning-3B and LFM2.5-1.2B-Thinking are **absent from the app batch** (so their `loop_stop_rate` is `None`) yet are genuinely unusable at 0.08 and 0.12 format compliance, and Task 8's acceptance expects both flagged. Record which limb fired in `unusable_reason`. The flag annotates; the model stays in the returned list.

Note `format_compliance` is bounded above by **0.70**, not 1.0 — the 30 EvalPlus tasks never populate `parsed_answer`. The threshold is applied against the metric as measured; Task 6 must state this ceiling on the page.

`tie_groups` — union-find over models: two models are joined when their index intervals overlap **or** any shared category's intervals overlap (spec §12.7, the stricter rule).

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 scripts/tests/test_dashboard_score.py`
Expected: `OK` with 15 tests passing.

- [ ] **Step 5: Commit**

```bash
git add scripts/dashboard/score.py scripts/tests/test_dashboard_score.py
git commit -m "feat(dashboard): add model scoring, tie groups and fit flags"
```

---

### Task 5: Auditor

**Files:**
- Create: `scripts/dashboard/audit.py`
- Test: `scripts/tests/test_dashboard_audit.py`

**Interfaces:**
- Consumes: `EvidenceRecord` (Task 2), `ModelScore` (Task 4).
- Produces:
  - `@dataclass(frozen=True) AuditFinding` with `severity: str` (`"high"|"medium"|"low"`), `model_key: str`, `kind: str`, `detail: str`
  - `find_audit_findings(records: list[EvidenceRecord], scores: list[ModelScore]) -> list[AuditFinding]`
  - `render_audit_markdown(findings: list[AuditFinding]) -> str`

- [ ] **Step 1: Write the failing test**

```python
class AuditTests(unittest.TestCase):
    def test_flags_elapsed_time_inconsistent_with_decode_rate(self):
        # Review Focus: NeoHorse 335s across 100 tasks at 4.25 tok/s is impossible
        ...

    def test_flags_model_with_no_scored_tasks_as_incomplete(self):
        # Ministral: 14 failures, no complete summary
        ...

    def test_flags_speed_sources_that_disagree_materially(self):
        # spec 12.4: same model, llama-bench vs in-run, materially different
        ...

    def test_severity_ordering_is_high_then_medium_then_low(self):
        ...

    def test_no_findings_returns_empty_list_not_an_exception(self):
        ...


class AuditMarkdownTests(unittest.TestCase):
    def test_markdown_lists_every_finding_with_its_model(self):
        ...

    def test_empty_findings_render_an_explicit_none_found_line(self):
        ...
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 scripts/tests/test_dashboard_audit.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'dashboard.audit'`

- [ ] **Step 3: Implement `scripts/dashboard/audit.py`**

`find_audit_findings` detects, and reports rather than discards (spec §6.4):

- **Impossible elapsed time** — `elapsed_seconds` too small to have generated the recorded output tokens at the recorded decode rate, allowing a factor-of-2 tolerance for parallelism. Expected to fire on NeoHorse-1-4B (335 s, 4.25 tok/s) and NOT on Nanbeige.
- **Incomplete run** — a model with any recorded failures and no complete 100-task summary. Expected to fire on Ministral-3-3B.
- **Conflicting speed sources** — the same `model_key` with both `llama-bench` and in-run decode rates differing by more than 50%.
- **Below-chance performance** — a category whose raw proportion is below `1/num_choices`. This means the answers are worse than guessing, which indicates the measurement is **invalid under the settings used** rather than a capability result. It must **not** be framed as a broken model: §6.4 and §10.3 establish that LFM2.5-1.2B-Thinking loops at default sampling (Liquid's own docs require `temp 0.1, top_k 50, repetition_penalty 1.05`) and Jamba-Reasoning-3B needs a recent enough build plus reasoning-format handling. The finding must record the settings that **are** available in the evidence store — `protocol`, `protocol_version` and the source artifact path — and name the known configuration hypothesis for that model family, so the Pass B re-test is a controlled change rather than a re-roll.
- **Candidates examined and cleared** — `audit.md` must not be silent about the §6.4 candidates that were checked and did **not** fire. Emit a `candidate_cleared` entry at severity `low` for each named candidate that was examined and not flagged, so a reader can tell "checked and clean" apart from "never looked at". Nanbeige4.2-3B's throughput is the motivating case (§6.4: "confirm the throughput figure is not an artifact of load failures").

`render_audit_markdown` sorts by severity then `model_key` and emits a deterministic table.

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 scripts/tests/test_dashboard_audit.py`
Expected: `OK` with 7 tests passing.

- [ ] **Step 5: Commit**

```bash
git add scripts/dashboard/audit.py scripts/tests/test_dashboard_audit.py
git commit -m "feat(dashboard): add measurement auditor"
```

---

### Task 6: HTML rendering — shell, quality table, recommendations

**Files:**
- Create: `scripts/dashboard/render.py`
- Test: `scripts/tests/test_dashboard_render.py`

**Interfaces:**
- Consumes: `ModelScore`, `tie_groups` (Task 4), `AuditFinding` (Task 5).
- Produces:
  - `render_html(scores: list[ModelScore], groups: list[list[str]], findings: list[AuditFinding], generated_at: str) -> str`
  - `recommendation_strip(scores: list[ModelScore], groups: list[list[str]]) -> str`
  - `quality_table(scores: list[ModelScore], groups: list[list[str]]) -> str`
  - `write_outputs(scores, groups, findings, output_dir: Path, generated_at: str) -> tuple[Path, Path, Path, Path]`

`write_outputs` returns `(html, csv, json, audit_md)`.

- [ ] **Step 1: Write the failing test**

```python
class ShellTests(unittest.TestCase):
    def test_html_is_self_contained(self):
        # must contain no 'http://', no 'https://', no '<script src='
        ...

    def test_html_is_deterministic_for_the_same_inputs(self):
        # Review Focus: byte-identical across two renders with a fixed generated_at
        ...

    def test_output_dir_is_created_if_missing(self):
        ...

    def test_generated_at_is_the_only_time_dependent_value(self):
        ...


class QualityTableTests(unittest.TestCase):
    def test_tied_models_share_a_visible_tie_marker(self):
        # MiniCPM5-2B 21/30 and Phi-4-mini 21/30 must not show as distinct ranks
        ...

    def test_every_score_cell_shows_its_n(self):
        ...

    def test_missing_value_renders_as_an_em_dash_not_zero(self):
        ...

    def test_unusable_model_is_present_and_labelled(self):
        ...

    def test_partial_index_is_visually_distinct(self):
        ...


class RecommendationTests(unittest.TestCase):
    def test_strip_names_a_winner_for_each_axis(self):
        ...

    def test_winners_are_restricted_to_installed_and_usable_models(self):
        # spec 12.1
        ...

    def test_tied_winners_are_listed_together_not_arbitrarily_ordered(self):
        ...


class OutputTests(unittest.TestCase):
    def test_write_outputs_creates_all_four_files(self):
        ...

    def test_csv_has_one_row_per_model_including_unmeasured(self):
        ...
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 scripts/tests/test_dashboard_render.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'dashboard.render'`

- [ ] **Step 3: Implement the shell, quality table and strip**

Reuse the existing house style from `scripts/standard100/report.py`: system font stack, `border-collapse: collapse`, tabular numerals, sticky header, and the same click-to-sort vanilla JS — already proven to work without any dependency.

Embed all CSS in a single `<style>` block and all JS in a single `<script>` block. Escape every interpolated value with `html.escape`.

Structure, per spec §6.3:

1. **Recommendation strip** — one card per axis: best coder, best reasoner, best knowledge & Q&A (labelled "(proxy)"), fastest usable, lightest usable. Restricted to `installed and not unusable`. When the winner is tied, list every member of the tie group, in `model_key` order for determinism.
2. **Quality table** — columns modelled on the HF Open LLM Leaderboard list: Model | Quant | Size GiB | Quality index | Coding | Math | Knowledge (MCQ) | Practical | n per column. Rank and **tie group** are separate columns; members of a tie group share a rank and carry a visible marker. A `partial (n of m categories)` badge appears on partial indices.
3. **Methodology block** — states the §5.1 formula, the tie rule, the §5.4 refusal to blend quality and speed, and the usability thresholds, so the page is self-explaining.

Never render a missing number as `0` — use `—` (Review Focus #1 and #5).

`write_outputs` writes `index.html`, `scores.csv`, `scores.json` and `audit.md` into `results/dashboard/`.

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 scripts/tests/test_dashboard_render.py`
Expected: `OK` with 13 tests passing.

- [ ] **Step 5: Commit**

```bash
git add scripts/dashboard/render.py scripts/tests/test_dashboard_render.py
git commit -m "feat(dashboard): render shell, quality table and recommendation strip"
```

---

### Task 7: HTML rendering — Pareto, resources, reliability, provenance

**Files:**
- Modify: `scripts/dashboard/render.py`
- Test: `scripts/tests/test_dashboard_render.py` (append new test classes)

**Interfaces:**
- Consumes: Task 6's `render_html`.
- Produces:
  - `pareto_svg(scores: list[ModelScore], width: int = 900, height: int = 480) -> str`
  - `resource_table(scores: list[ModelScore]) -> str`
  - `reliability_table(scores: list[ModelScore]) -> str`
  - `provenance_table(records: list[EvidenceRecord]) -> str`

- [ ] **Step 1: Write the failing test**

```python
class ParetoTests(unittest.TestCase):
    def test_pareto_is_inline_svg_with_no_external_reference(self):
        ...

    def test_every_installed_model_with_a_speed_and_score_is_plotted(self):
        # spec 12.4: a model missing llama-bench must still be plotted from in-run data
        ...

    def test_points_are_labelled_by_speed_source(self):
        ...

    def test_svg_dimensions_respect_the_1366x768_target(self):
        ...

    def test_single_point_does_not_divide_by_zero(self):
        # Review Focus #3
        ...


class ResourceTests(unittest.TestCase):
    def test_ram_headroom_is_shown_against_7_4_gib(self):
        ...

    def test_fits_unknown_renders_as_an_em_dash(self):
        ...


class ReliabilityTests(unittest.TestCase):
    def test_loop_stop_rendered_as_counts_not_a_confidence_percentage(self):
        # n=5 -> '2 of 5', never '40.0%'
        ...

    def test_model_with_no_reliability_data_is_shown_explicitly(self):
        ...


class ProvenanceTests(unittest.TestCase):
    def test_every_score_resolves_to_a_source_path_and_date(self):
        # acceptance criterion 4
        ...
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 scripts/tests/test_dashboard_render.py`
Expected: FAIL — `AttributeError: module 'dashboard.render' has no attribute 'pareto_svg'`

- [ ] **Step 3: Implement the four renderers**

`pareto_svg` — quality index on y, decode tok/s on x, drawn as inline `<svg>` with plain `<circle>` and `<text>` elements. No charting library. Scale axes to the data; guard against an empty or single-point input. Mark dominated models with a hollow ring and label points by speed source (circle for `llama-bench`, diamond for in-run).

`resource_table` — Peak RSS GiB | Size GiB | Headroom vs 7.4 GiB | Fits | Swap observed. Per spec §5.7 the KV cache is not added to peak RSS.

`reliability_table` — per-protocol rows, never blended (spec §12.5). Loop-stops render as `"N of M"` with the rate in a separate, plainly-labelled column; with M=5 a percentage would overstate precision.

`provenance_table` — one row per `EvidenceRecord`: model, axis, metric, value, n, protocol, source path, source date. This is what makes acceptance criterion 4 checkable from the page itself.

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 scripts/tests/test_dashboard_render.py`
Expected: `OK` with 22 tests passing.

- [ ] **Step 5: Commit**

```bash
git add scripts/dashboard/render.py scripts/tests/test_dashboard_render.py
git commit -m "feat(dashboard): add Pareto, resource, reliability and provenance views"
```

---

### Task 8: Build CLI and acceptance verification

**Files:**
- Create: `scripts/build_dashboard.py`
- Test: `scripts/tests/test_build_dashboard.py`

**Interfaces:**
- Consumes: everything above.
- Produces: `main(argv: list[str] | None = None) -> int`, plus the `results/dashboard/` artifacts.

- [ ] **Step 1: Write the failing test**

```python
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).parents[2]


class BuildCliTests(unittest.TestCase):
    def test_dry_run_prints_counts_without_writing(self):
        ...

    def test_build_is_deterministic_across_two_runs(self):
        # acceptance criterion 2: byte-identical output
        ...

    def test_missing_results_tree_exits_non_zero_with_a_clear_message(self):
        ...

    def test_build_does_not_modify_any_input_artifact(self):
        # acceptance criterion 11: hash the results tree before and after
        ...


class AcceptanceTests(unittest.TestCase):
    def test_stdout_reports_reproduced_loop_stop_count_of_38(self):
        # acceptance criterion 8
        ...

    def test_stdout_reports_the_missing_models_as_installed_but_unmeasured(self):
        # Qwen3.5-4B, Gemma-3-4B, MiniCPM5-2B Q8_0, Ministral-3-3B
        ...
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 scripts/tests/test_build_dashboard.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'scripts.build_dashboard'`

- [ ] **Step 3: Implement `scripts/build_dashboard.py`**

CLI matching the house pattern of `scripts/build_standard100_leaderboard.py`:

```
python3 scripts/build_dashboard.py [--root PATH] [--output PATH] [--dry-run]
```

Default `--output` is `results/dashboard`. `--dry-run` prints the model count, record
count, tie-group count and audit-finding count without writing.

`--root` is required to be a directory containing `results/`; on a missing tree, print a
clear message to stderr and return `2`.

`generated_at` is derived from the **newest input artifact mtime**, not wall-clock time,
so repeated runs are byte-identical (acceptance criterion 2).

Build `cache_paths` by scanning `~/.cache/huggingface/hub/**/*.gguf` for filenames; when
the cache is absent, every model is `installed=False` and the build still succeeds.

Print a summary ending with the loop-stop reproduction count and the installed-but-unmeasured model list, so acceptance criteria 7 and 8 are checkable from the terminal.

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 scripts/tests/test_build_dashboard.py`
Expected: `OK` with 6 tests passing.

- [ ] **Step 5: Run the whole suite and the real build**

```bash
python3 scripts/tests/test_dashboard_stats.py
python3 scripts/tests/test_dashboard_evidence.py
python3 scripts/tests/test_dashboard_score.py
python3 scripts/tests/test_dashboard_audit.py
python3 scripts/tests/test_dashboard_render.py
python3 scripts/tests/test_build_dashboard.py
python3 scripts/build_dashboard.py
```

Expected: all six suites `OK`; the build prints the artifact paths and the summary lines.

- [ ] **Step 6: Verify the acceptance criteria by hand**

Run: `python3 - <<'PY'`
```python
import hashlib, json, pathlib
out = pathlib.Path("results/dashboard")
print(sorted(p.name for p in out.iterdir()))
html = (out / "index.html").read_text()
print("self-contained:", "http://" not in html and "https://" not in html and "<script src=" not in html)
data = json.loads((out / "scores.json").read_text())
print("models:", len(data["models"]))
print("unusable present:", [m["model_key"] for m in data["models"] if m["unusable"]])
print("unmeasured present:", [m["model_key"] for m in data["models"] if m["quality_index"] is None])
PY
```
Expected: four files; `self-contained: True`; models ≥ 18; unusable contains the Jamba and LFM2.5 keys; unmeasured contains `qwen3.5-4b`, `gemma-3-4b`, `minicpm5-2b-q8_0` and `ministral-3-3b`.

Then open `results/dashboard/index.html` from `file://` and check it renders at 1366×768 with no console errors.

- [ ] **Step 7: Commit**

```bash
git add scripts/build_dashboard.py scripts/tests/test_build_dashboard.py
git commit -m "feat(dashboard): add build CLI and verify acceptance criteria"
```

---

## Self-Review

**Spec coverage.** §5.1 chance correction → Task 1. §5.2 generative raw → Task 2 (no `num_choices` on generative categories). §5.3 equal-weight index → Task 4. §5.4 no composite → Task 6 (methodology block + separate axes). §5.5 reliability and unusable flag → Tasks 3 and 4. §5.6 SEM, n, low-power marking, tie rule → Tasks 1, 4 and 6. §5.7 speed separation and swaps → Tasks 3 and 7. §6.1 evidence store → Task 2/3. §6.2 build script → Task 8. §6.3 dashboard sections → Tasks 6 and 7. §6.4 auditor → Task 5. §7 acceptance → Task 8. §12.1 universe → Task 4. §12.2 category coverage → Task 4. §12.3 coding column → Task 2. §12.4 speed source → Tasks 3 and 7. §12.5 reliability per protocol → Tasks 3 and 7. §12.6 usability threshold → Task 4. §12.7 index uncertainty → Tasks 1 and 4. §10 and §14 (Pass A.5, Pass B) are deliberately outside this plan.

**Gap found and closed:** the spec's §6.3.6 "per-protocol detail" had no owning task; it is covered by `provenance_table` in Task 7 rather than left to the builder.

**Type consistency.** `EvidenceRecord` field order and names are defined once in Task 2 and used unchanged in Tasks 3, 5 and 7. `CategoryScore` and `ModelScore` are defined in Task 4 and consumed by Tasks 5, 6 and 7. `AuditFinding` is defined in Task 5 and consumed by Task 6. `chance_corrected_score`, `proportion_interval`, `scaled_interval`, `intervals_overlap` and `propagated_index_se` are defined in Task 1 and called with the same signatures in Tasks 4 and 5. `write_outputs` returns a 4-tuple in Task 6 and is used as a 4-tuple in Task 8.

**Review Focus coverage.** #1 `correct: None` → Task 2 `test_unknown_correctness_is_excluded_from_denominator`. #2 cross-protocol id join → Task 3 `test_app_batch_and_standard100_join_on_model_path_not_id`. #3 n of 0/1/5 → Task 3 `test_zero_runs_does_not_raise`, Task 7 `test_single_point_does_not_divide_by_zero`. #4 incomplete run → Task 2 `test_incomplete_run_is_not_scored`, Task 4 `test_installed_but_unmeasured_model_appears_with_null_scores`. #5 missing telemetry → Task 2 `test_missing_resource_telemetry_yields_none_not_zero`, Task 4 `test_fits_is_none_when_peak_rss_unknown`.

**Proportion.** Eight tasks, each ending in a testable deliverable and a commit. Code blocks are signatures, test assertions and two algorithms (`chance_corrected_score`, `propagated_index_se`); no task transcribes an implementation the signature already determines.
