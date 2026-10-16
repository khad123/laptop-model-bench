"""Tests for the capability report: the printed plan, the resolution and the projection.

No test here reads this host's results tree or the network: every artifact is a ``tmp_path``
fixture built to the shape the runner's modules define. Design references: §7 (the resolution
table and the projection), §9.3 step 1 (the printed plan), §10.5 (the per-category figure),
resolution 4 (the pilot's counts are a different run) and R48 (the clean baseline is the
uncontended, frozen-profile measurement).
"""

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parents[1]))

import external_benchmark_runner as external
from capability_suite import manifest, report, runner
from standard100.data import canonical_json

IFEVAL_TYPE = "length_constraints:number_words"
MMLU_DISCIPLINE = "psychology"

PILOT_RUN_ID = "pilot-run-0001"
PILOT_MODELS = (
    ("minicpm5-1b", "MiniCPM5-1B-Q4_K_M.gguf"),
    ("nanbeige4-2-3b", "Nanbeige4.2-3B-Q4_K_M.gguf"),
)
ORPHAN_MODEL = ("orphan", "Orphan-Q4_K_M.gguf")


def _sha256(payload) -> str:
    return hashlib.sha256(canonical_json(payload)).hexdigest()


def _item(item_id, suite, stratum, payload) -> dict:
    return {
        "id": item_id,
        "suite": suite,
        "stratum": stratum,
        "source": {"repo": "example/dataset", "revision": "0" * 40, "file": "data.jsonl"},
        "payload_sha256": _sha256(payload),
    }


def _manifest(**overrides) -> dict:
    """Return a small but fully valid manifest; every printed number comes from it or the tasks."""
    items = [
        _item("ifeval-1", "ifeval", IFEVAL_TYPE, {"prompt": "a"}),
        _item("ifeval-2", "ifeval", IFEVAL_TYPE, {"prompt": "b"}),
        _item("ifeval-3", "ifeval", IFEVAL_TYPE, {"prompt": "c"}),
        _item("mmlu_pro-1", "mmlu_pro", MMLU_DISCIPLINE, {"question": "q1"}),
        _item("mmlu_pro-2", "mmlu_pro", MMLU_DISCIPLINE, {"question": "q2"}),
        _item("bfcl-simple-0", "bfcl", "simple", {"question": "call"}),
        _item("bfcl-simple-1", "bfcl", "simple", {"question": "call"}),
        _item("bfcl-simple-2", "bfcl", "simple", {"question": "call"}),
        _item("bfcl-simple-3", "bfcl", "simple", {"question": "call"}),
        _item("bfcl-simple-4", "bfcl", "simple", {"question": "call"}),
        _item("bfcl-simple-5", "bfcl", "simple", {"question": "call"}),
        _item("bfcl-irrelevance-0", "bfcl", "irrelevance", {"question": "none"}),
    ]
    value = {
        "protocol": manifest.PROTOCOL,
        "protocol_version": manifest.PROTOCOL_VERSION,
        "seed": manifest.SEED,
        "manifest_version": 1,
        "models": ["MiniCPM5-1B-Q4_K_M.gguf", "Nanbeige4.2-3B-Q4_K_M.gguf"],
        "suite_counts": {"ifeval": 3, "mmlu_pro": 2, "bfcl": 6, "bfcl_irrelevance": 1},
        "task_counts": {"ifeval": 3, "mmlu_pro": 2, "bfcl": 7},
        "prompt_template_version": {"ifeval": "ifeval-verbatim-v1"},
        "checker_version": "capability-suite-checkers-v0",
        "scorer_version": "capability-suite-unscored-v0",
        "selection": {
            "rule": "ascending sha256(capability-suite|<seed>|<stratum>|<item_id>) within a stratum",
            "allocation": {
                "ifeval": {IFEVAL_TYPE: 3},
                "mmlu_pro": {MMLU_DISCIPLINE: 2},
                "bfcl": {"simple": 6, "irrelevance": 1},
            },
            "exclusions": {},
        },
        "sources": {"ifeval": {"repo": "google/IFEval", "revision": "a" * 40}},
        "items": items,
    }
    value.update(overrides)
    value["manifest_sha256"] = manifest.manifest_digest(value)
    return value


def _tasks(manifest_payload) -> list[dict]:
    """Return the fixture's tasks with the frozen output caps, in manifest order."""
    tasks = []
    for record in manifest_payload["items"]:
        tasks.append({
            "id": record["id"],
            "suite": record["suite"],
            "stratum": record["stratum"],
            "output_token_cap": {"ifeval": 512, "mmlu_pro": 64, "bfcl": 256}[record["suite"]],
        })
    return tasks


def _item_record(suite, *, status="generated", **fields) -> dict:
    record = {
        "task_id": f"{suite}:x",
        "suite": suite,
        "status": status,
        "prompt_tokens": None,
        "completion_tokens": None,
        "elapsed_seconds": None,
        "prompt_tokens_per_second": None,
        "generation_tokens_per_second": None,
    }
    record.update(fields)
    return record


class ResolutionTableTests(unittest.TestCase):
    def test_the_resolution_matches_the_design_table(self):
        table = report.resolution_table({"ifeval": 60, "mmlu_pro": 150, "bfcl": 120,
                                         "bfcl_category": 20})
        # §7's table at two decimals (12.65 / 8.00 / 8.95 / 21.90), reproduced through the
        # frozen ``manifest.resolution_pp``, which rounds to one decimal.
        self.assertAlmostEqual(table["ifeval"], 12.7, places=1)
        self.assertAlmostEqual(table["mmlu_pro"], 8.0, places=1)
        self.assertAlmostEqual(table["bfcl"], 8.9, places=1)
        self.assertAlmostEqual(table["bfcl_category"], 21.9, places=1)

    def test_an_absent_count_is_absent_not_zero(self):
        self.assertIsNone(report.resolution_table({"ifeval": 0})["ifeval"])

    def test_the_resolution_reuses_the_frozen_function(self):
        table = report.resolution_table({"ifeval": 60, "mmlu_pro": 150, "bfcl": 120,
                                         "bfcl_category": 20})
        self.assertEqual(table["ifeval"], manifest.resolution_pp(60))
        self.assertEqual(table["mmlu_pro"], manifest.resolution_pp(150))
        self.assertEqual(table["bfcl"], manifest.resolution_pp(120))
        self.assertEqual(table["bfcl_category"], manifest.resolution_pp(20))


class PlanLineTests(unittest.TestCase):
    def setUp(self):
        self.manifest_payload = _manifest()
        self.tasks = _tasks(self.manifest_payload)
        self.models = (Path("/tmp/hub/models--a--b/snapshots/rev/MiniCPM5-1B-Q4_K_M.gguf"),
                       Path("/tmp/hub/models--c--d/snapshots/rev/Nanbeige4.2-3B-Q4_K_M.gguf"))
        self.settings = {"context": 4096, "threads": 4, "counts": {"ifeval": 3}}

    def _lines(self, **overrides):
        arguments = {
            "manifest_payload": self.manifest_payload,
            "tasks": self.tasks,
            "models": self.models,
            "settings": self.settings,
            "run_id": "abcd1234-ef567890-00",
            "disk_free_bytes": 10 * 1024 ** 3,
            "available_gib": 5.0,
        }
        arguments.update(overrides)
        return report.plan_lines(**arguments)

    def test_the_plan_prints_every_model_every_suite_n_and_every_per_stratum_count(self):
        lines = "\n".join(self._lines())
        for token in ("ifeval", "mmlu_pro", "bfcl", "simple", "irrelevance",
                      "length_constraints:number_words", "psychology"):
            self.assertIn(token, lines)

    def test_the_plan_prints_the_suite_digest_the_run_id_and_the_comparable_group(self):
        lines = "\n".join(self._lines())
        self.assertIn("abcd1234-ef567890-00", lines)
        self.assertIn(manifest.suite_digest(self.manifest_payload), lines)
        self.assertIn(manifest.comparable_group(self.manifest_payload), lines)
        self.assertIn(self.manifest_payload["manifest_sha256"], lines)

    def test_the_plan_prints_the_resolution_for_every_suite(self):
        lines = "\n".join(self._lines())
        for token in ("resolution[ifeval]", "resolution[mmlu_pro]", "resolution[bfcl]"):
            self.assertIn(token, lines)
        self.assertIn(str(report.resolution_table({"ifeval": 3})["ifeval"]), lines)

    def test_the_plan_feeds_the_ast_only_total_to_the_bfcl_resolution(self):
        # §7's pooled-AST n is the six categories, not the AST total plus irrelevance: the plan
        # must print 8.9 for a 120-AST freeze and 21.9 per category at n=20
        tasks = []
        for index in range(120):
            tasks.append({"id": f"bfcl:simple:{index}", "suite": "bfcl", "stratum": "simple",
                          "output_token_cap": 256})
        for index in range(24):
            tasks.append({"id": f"bfcl:irrelevance:{index}", "suite": "bfcl",
                          "stratum": "irrelevance", "output_token_cap": 256})
        lines = "\n".join(self._lines(tasks=tasks))
        self.assertIn("n[bfcl]: 144", lines)
        self.assertIn("resolution[bfcl]: 8.9", lines)
        self.assertIn("resolution[bfcl_category]: 21.9", lines)

    def test_the_plan_prints_the_token_budget_from_the_tasks(self):
        lines = "\n".join(self._lines())
        # the cap comes from each task, never a literal: 3 ifeval * 512, 2 mmlu_pro * 64
        self.assertIn("token budget[ifeval]: 1536", lines)
        self.assertIn("token budget[mmlu_pro]: 128", lines)

    def test_the_plan_prints_an_absent_disk_reading_as_absent_not_zero(self):
        lines = "\n".join(self._lines(disk_free_bytes=None, available_gib=None))
        self.assertNotIn("disk_free_bytes: 0", lines)
        self.assertNotIn("available_gib: 0", lines)
        self.assertIn("absent", lines)

    def test_the_plan_is_deterministic_across_two_calls(self):
        self.assertEqual(self._lines(), self._lines())


class LegacyRateTests(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)
        self.root = Path(self._temp.name)
        self.results = self.root / "results"
        self._write_clean_baseline()
        self._write_standard_100()

    def _write_clean_baseline(self):
        directory = self.results / "clean-baseline-20261015"
        directory.mkdir(parents=True)
        payload = {
            "protocol": "clean-baseline",
            "runs": [
                {"model_file": "MiniCPM5-1B-Q4_K_M.gguf", "threads": 4, "status": "ok",
                 "decode_tokens_per_second": 17.27},
                {"model_file": "MiniCPM5-1B-Q4_K_M.gguf", "threads": 8, "status": "ok",
                 "decode_tokens_per_second": 13.44},
                {"model_file": "K2-Horizon-0.9B-Q4_K_M.gguf", "threads": 4, "status": "ok",
                 "decode_tokens_per_second": 15.97},
                {"model_file": "MiniCPM5-2B-Q4_K_M.gguf", "threads": 4, "status": "error",
                 "decode_tokens_per_second": None},
            ],
        }
        (directory / "measurements.json").write_text(json.dumps(payload), encoding="utf-8")

    def _write_standard_100(self):
        old = self.results / "standard-100-v1" / "fleet-20260901"
        old.mkdir(parents=True)
        (old / "summary.json").write_text(json.dumps({
            "model_summaries": [{"model": "only-standard", "tasks":
                                 [{"generation_tokens_per_second": 99.0}] * 60}],
        }), encoding="utf-8")
        new = self.results / "standard-100-v1" / "fleet-20261001"
        new.mkdir(parents=True)
        summaries = [
            {"model": "minicpm5-1b", "tasks":
             [{"generation_tokens_per_second": 23.0}] * 60},
            {"model": "only-standard", "tasks":
             [{"generation_tokens_per_second": 7.0}] * 60},
            # Both of these carry a model.json and a numeric median, so the only thing that can
            # exclude them is the ≥50-numeric-values floor (they are discriminating fixtures).
            {"model": "thin", "tasks": [{"generation_tokens_per_second": 9.0}] * 10},
            {"model": "minicpm5-2b", "tasks": [{"generation_tokens_per_second": 11.0}] * 10},
        ]
        (new / "summary.json").write_text(json.dumps({"model_summaries": summaries}),
                                          encoding="utf-8")
        for slug, model_file in (("minicpm5-1b", "MiniCPM5-1B-Q4_K_M.gguf"),
                                 ("only-standard", "Only-Standard-100-Q4_K_M.gguf"),
                                 ("thin", "Thin-Q4_K_M.gguf"),
                                 ("minicpm5-2b", "MiniCPM5-2B-Q8_0.gguf")):
            directory = new / slug
            directory.mkdir(parents=True, exist_ok=True)
            (directory / "model.json").write_text(json.dumps({"model_file": model_file}),
                                                  encoding="utf-8")

    def test_the_clean_baseline_rate_is_preferred_over_the_standard_100_rate(self):
        rates = report.legacy_decode_rates(self.results)
        rate, source = rates["MiniCPM5-1B-Q4_K_M.gguf"]
        self.assertAlmostEqual(rate, 17.27, places=2)
        self.assertIn("clean-baseline-20261015", source)

    def test_a_model_with_no_recorded_rate_is_absent_from_the_table(self):
        rates = report.legacy_decode_rates(self.results)
        # the fixture supplies a model.json and ten numeric rates for this name, so only the
        # ≥50-value floor can keep it out: delete the floor and this assertion goes red
        self.assertTrue((self.results / "standard-100-v1" / "fleet-20261001" / "minicpm5-2b"
                         / "model.json").is_file())
        self.assertNotIn("MiniCPM5-2B-Q8_0.gguf", rates)

    def test_a_rate_is_reported_with_its_source_artifact(self):
        rates = report.legacy_decode_rates(self.results)
        rate, source = rates["MiniCPM5-1B-Q4_K_M.gguf"]
        self.assertAlmostEqual(rate, 17.27, places=2)
        self.assertIn("clean-baseline-20261015", source)

    def test_the_standard_100_fallback_supplies_models_with_no_clean_rate(self):
        rates = report.legacy_decode_rates(self.results)
        rate, source = rates["Only-Standard-100-Q4_K_M.gguf"]
        self.assertAlmostEqual(rate, 7.0, places=2)
        self.assertIn("standard-100-v1", source)

    def test_a_run_with_fewer_than_fifty_numeric_rates_is_not_a_source(self):
        rates = report.legacy_decode_rates(self.results)
        self.assertTrue((self.results / "standard-100-v1" / "fleet-20261001" / "thin"
                         / "model.json").is_file())
        self.assertNotIn("Thin-Q4_K_M.gguf", rates)

    def test_the_fifty_rate_floor_is_what_excludes_a_thin_run(self):
        # the discriminating half of the assertion above: lower the floor and the same fixture
        # becomes a source, so removing the rule cannot go unnoticed
        with mock.patch.object(report, "MIN_LEGACY_RATES", 10):
            rates = report.legacy_decode_rates(self.results)
        self.assertIn("Thin-Q4_K_M.gguf", rates)
        self.assertIn("MiniCPM5-2B-Q8_0.gguf", rates)

    def test_the_newest_standard_100_run_wins(self):
        rates = report.legacy_decode_rates(self.root)
        rate, source = rates["Only-Standard-100-Q4_K_M.gguf"]
        self.assertAlmostEqual(rate, 7.0, places=2)
        self.assertIn("fleet-20261001", source)

    def test_an_absent_results_tree_yields_an_empty_table_not_an_error(self):
        self.assertEqual(report.legacy_decode_rates(Path("/nonexistent")), {})


class ItemCostTests(unittest.TestCase):
    def test_the_measured_per_item_costs_are_the_medians_of_the_recorded_items(self):
        records = [
            _item_record("ifeval", prompt_tokens=10, completion_tokens=100,
                         elapsed_seconds=1.0, prompt_tokens_per_second=5.0,
                         generation_tokens_per_second=2.0),
            _item_record("ifeval", prompt_tokens=20, completion_tokens=200,
                         elapsed_seconds=3.0, prompt_tokens_per_second=15.0,
                         generation_tokens_per_second=4.0),
            _item_record("ifeval", prompt_tokens=30, completion_tokens=300,
                         elapsed_seconds=2.0, prompt_tokens_per_second=10.0,
                         generation_tokens_per_second=6.0),
        ]
        costs = report.suite_item_costs(records)
        self.assertEqual(costs["ifeval"]["prompt_tokens"], 20)
        self.assertEqual(costs["ifeval"]["completion_tokens"], 200)
        self.assertEqual(costs["ifeval"]["elapsed_seconds"], 2.0)
        self.assertEqual(costs["ifeval"]["prompt_tokens_per_second"], 10.0)
        self.assertEqual(costs["ifeval"]["generation_tokens_per_second"], 4.0)

    def test_a_suite_with_no_measurement_reports_absent_not_zero(self):
        costs = report.suite_item_costs([_item_record("mmlu_pro")])
        self.assertIsNone(costs["mmlu_pro"]["prompt_tokens"])
        self.assertIsNone(costs["mmlu_pro"]["generation_tokens_per_second"])

    def test_a_failed_item_contributes_no_token_measurement(self):
        records = [
            _item_record("ifeval", status="failed"),
            _item_record("ifeval", prompt_tokens=10, completion_tokens=100,
                         generation_tokens_per_second=5.0),
        ]
        costs = report.suite_item_costs(records)
        # the failed item's ``None`` must not drag the median toward zero
        self.assertEqual(costs["ifeval"]["prompt_tokens"], 10)
        self.assertEqual(costs["ifeval"]["completion_tokens"], 100)
        self.assertEqual(costs["ifeval"]["generation_tokens_per_second"], 5.0)

    def test_the_costs_never_derive_time_from_a_sample_count(self):
        # R71: ``sample_count`` is ticks, not time. A record carrying only a sample count and a
        # telemetry block yields no measurement at all, never a fabricated elapsed second.
        record = _item_record("ifeval")
        record["sample_count"] = 847
        record["telemetry"] = {"available_ram_gib": 4.0}
        costs = report.suite_item_costs([record])
        self.assertIsNone(costs["ifeval"]["elapsed_seconds"])
        self.assertIsNone(costs["ifeval"]["generation_tokens_per_second"])


class ProjectionTests(unittest.TestCase):
    def setUp(self):
        self.items_by_model = {}
        self.models = [f"Model-{index:02d}-Q4_K_M.gguf" for index in range(17)]
        self.models.append("Google_Gemma-3-4B-it-Q4_K_M.gguf")
        for name in self.models:
            self.items_by_model[name] = [
                _item_record("ifeval", prompt_tokens=100, completion_tokens=200,
                             prompt_tokens_per_second=50.0,
                             generation_tokens_per_second=10.0),
                _item_record("mmlu_pro", prompt_tokens=200, completion_tokens=40,
                             prompt_tokens_per_second=50.0,
                             generation_tokens_per_second=10.0),
                _item_record("bfcl", prompt_tokens=150, completion_tokens=60,
                             prompt_tokens_per_second=50.0,
                             generation_tokens_per_second=10.0),
            ]
        self.rates = {
            name: (float(5 + index), "/tmp/rates.json")
            for index, name in enumerate(self.models[:-1])
        }
        self.counts = {"ifeval": 60, "mmlu_pro": 150, "bfcl": 120, "bfcl_irrelevance": 24}

    def test_the_projection_uses_the_measured_tokens_and_the_recorded_rates(self):
        projected = report.project_sweep(self.items_by_model, self.rates, self.counts)
        # the recorded rate decides: rate 5 (Model-00) projects strictly more time than rate 21
        by_name = {entry["model_file"]: entry["seconds"] for entry in projected["models"]}
        self.assertGreater(by_name["Model-00-Q4_K_M.gguf"], by_name["Model-16-Q4_K_M.gguf"])

    def test_the_projection_covers_every_model_and_names_the_ones_it_cannot_estimate(self):
        projected = report.project_sweep(self.items_by_model, self.rates, self.counts)
        self.assertEqual(projected["model_count"], 18)
        self.assertEqual(projected["unestimated"], ["Google_Gemma-3-4B-it-Q4_K_M.gguf"])

    def test_the_projection_states_its_prefill_basis_rather_than_implying_a_measurement(self):
        projected = report.project_sweep(self.items_by_model, self.rates, self.counts)
        self.assertEqual(projected["prefill_basis"],
                         "scaled from the pilot model; not measured for this model")

    def test_the_projection_reports_a_range_not_a_single_number(self):
        projected = report.project_sweep(self.items_by_model, self.rates, self.counts)
        self.assertLess(projected["seconds_min"], projected["seconds_max"])

    def test_an_unestimated_model_contributes_no_range_endpoint(self):
        projected = report.project_sweep(self.items_by_model, self.rates, self.counts)
        estimated = [entry for entry in projected["models"] if entry["estimated"]]
        self.assertEqual(projected["seconds_min"], min(e["seconds"] for e in estimated))
        self.assertEqual(projected["seconds_max"], max(e["seconds"] for e in estimated))

    def test_the_projection_is_deterministic(self):
        first = report.project_sweep(self.items_by_model, self.rates, self.counts)
        second = report.project_sweep(self.items_by_model, self.rates, self.counts)
        self.assertEqual(first, second)

    def test_a_model_with_a_rate_but_no_costable_tokens_is_unestimated_not_zero(self):
        # the pilot never measured ``prompt_tokens_per_second``, so the prefill term cannot be
        # scaled: the model is unestimated, never reported as a measured zero
        items = {"Model-A-Q4_K_M.gguf": [_item_record(
            "ifeval", prompt_tokens=10, completion_tokens=10,
            generation_tokens_per_second=5.0)]}
        projected = report.project_sweep(items, {"Model-A-Q4_K_M.gguf": (5.0, "src")},
                                         {"ifeval": 10})
        self.assertEqual(projected["unestimated"], ["Model-A-Q4_K_M.gguf"])
        self.assertIsNone(projected["seconds_min"])
        self.assertIsNone(projected["seconds_max"])
        self.assertIsNone(projected["total_seconds"])

    def test_the_range_is_absent_when_nothing_could_be_costed(self):
        items = {"Model-A-Q4_K_M.gguf": [_item_record("ifeval")]}
        projected = report.project_sweep(items, {"Model-A-Q4_K_M.gguf": (5.0, "src")},
                                         {"ifeval": 10})
        estimated = [entry for entry in projected["models"] if entry["estimated"]]
        self.assertEqual(estimated, [])
        self.assertIsNone(projected["total_seconds"])

    def test_an_explicit_model_set_names_a_model_with_no_record_and_no_rate(self):
        items = {"Model-A-Q4_K_M.gguf": [_item_record(
            "ifeval", prompt_tokens=100, completion_tokens=200,
            prompt_tokens_per_second=50.0, generation_tokens_per_second=10.0)]}
        projected = report.project_sweep(
            items, {"Model-A-Q4_K_M.gguf": (5.0, "src")}, {"ifeval": 10},
            model_universe=["Model-A-Q4_K_M.gguf", "Qwen3.5-4B-Q4_K_M.gguf"])
        self.assertEqual(projected["unestimated"], ["Qwen3.5-4B-Q4_K_M.gguf"])
        self.assertEqual(len([entry for entry in projected["models"] if entry["estimated"]]), 1)
        self.assertEqual(projected["model_count"], 2)
        entry = [item for item in projected["models"]
                 if item["model_file"] == "Qwen3.5-4B-Q4_K_M.gguf"][0]
        self.assertFalse(entry["estimated"])
        self.assertIsNone(entry["seconds"])
        self.assertIsNone(entry["decode_tokens_per_second"])


def _pilot_record(suite, task_id, **fields) -> dict:
    """Return one engine-shaped item record with every unmeasured field explicitly ``None``."""
    record = {
        "task_id": task_id,
        "suite": suite,
        "status": "generated",
        "correct": None,
        "failure_type": None,
        "prompt_tokens": None,
        "completion_tokens": None,
        "elapsed_seconds": None,
        "prompt_tokens_per_second": None,
        "generation_tokens_per_second": None,
    }
    record.update(fields)
    return record


def _pilot_records(**offsets) -> list[dict]:
    """Return one ifeval, one scored mmlu_pro and one unscored bfcl record."""
    prompt = 100 + offsets.get("prompt", 0)
    return [
        _pilot_record("ifeval", "ifeval-1", prompt_tokens=prompt, completion_tokens=200,
                      elapsed_seconds=2.0, prompt_tokens_per_second=50.0,
                      generation_tokens_per_second=10.0),
        _pilot_record("mmlu_pro", "mmlu_pro-1", correct=True, prompt_tokens=200,
                      completion_tokens=40, elapsed_seconds=1.0,
                      prompt_tokens_per_second=50.0, generation_tokens_per_second=10.0),
        _pilot_record("bfcl", "bfcl-simple-0", failure_type="awaiting_scorer",
                      prompt_tokens=150, completion_tokens=60, elapsed_seconds=1.5,
                      prompt_tokens_per_second=50.0, generation_tokens_per_second=10.0),
    ]


def _write_pilot_run(run_dir: Path, run_id: str, models) -> None:
    """Write a run directory in the shape the runner and engine leave behind."""
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "run.json").write_text(
        json.dumps({"run_id": run_id, "status": "completed"}), encoding="utf-8")
    for model_key, model_file, records in models:
        directory = run_dir / model_key
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "model.json").write_text(json.dumps({"model_file": model_file}),
                                              encoding="utf-8")
        with (directory / "items.jsonl").open("w", encoding="utf-8") as stream:
            for record in records:
                stream.write(json.dumps(record) + "\n")


class PilotReportTests(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)
        self.root = Path(self._temp.name)
        self.results_root = self.root / "results"
        self.run_dir = (self.results_root / manifest.PROTOCOL_VERSION / "runs" / PILOT_RUN_ID)
        measured = []
        for index, (model_key, model_file) in enumerate(PILOT_MODELS):
            records = _pilot_records(prompt=index)
            if index == 0:
                # a second scored item for one model, so its per-model ``n`` (2) differs from the
                # pooled ``n`` (4) and a per-model capability read from the pooled records fails
                records.append(_pilot_record(
                    "mmlu_pro", "mmlu_pro-2", correct=True, prompt_tokens=200,
                    completion_tokens=40, elapsed_seconds=1.0, prompt_tokens_per_second=50.0,
                    generation_tokens_per_second=10.0))
            measured.append((model_key, model_file, records))
        _write_pilot_run(self.run_dir, PILOT_RUN_ID, measured
                         + [(ORPHAN_MODEL[0], ORPHAN_MODEL[1], _pilot_records(prompt=50))])
        self._write_clean_baseline()
        self.manifest_payload = _manifest()
        self.counts = {"ifeval": 1, "mmlu_pro": 1, "bfcl": 6, "bfcl_irrelevance": 1}

    def _write_clean_baseline(self):
        """Record a frozen-profile decode rate for the two models the pilot estimates."""
        directory = self.results_root / "clean-baseline-20261015"
        directory.mkdir(parents=True)
        payload = {"protocol": "clean-baseline", "runs": [
            {"model_file": file, "threads": 4, "status": "ok",
             "decode_tokens_per_second": rate}
            for file, rate in zip((name for _, name in PILOT_MODELS), (17.27, 3.33))
        ]}
        (directory / "measurements.json").write_text(json.dumps(payload), encoding="utf-8")

    def _build(self, run_dir=None):
        return report.build_pilot_report(run_dir or self.run_dir, self.manifest_payload,
                                         self.counts, self.root)

    def test_the_pilot_report_carries_the_measured_costs_for_every_piloted_model(self):
        payload = self._build()
        self.assertGreater(len(payload["models"]), 0)
        for model in payload["models"]:
            self.assertIn("ifeval", model["suite_costs"])
            self.assertIsNotNone(model["suite_costs"]["ifeval"]["prompt_tokens"])

    def test_the_pilot_report_carries_a_real_mmlu_pro_capability_number(self):
        # the revision note's point: the pilot returns a capability number, not only cost
        payload = self._build()
        capability = payload["capability"]["mmlu_pro"]
        # four scored items pooled over the three fixture models; ``n`` is an int, so ``0`` would
        # also satisfy ``is not None`` -- assert the real number and the reliability fields
        self.assertEqual(capability["n"], 4)
        self.assertEqual(capability["correct"], 4)
        self.assertEqual(capability["raw_rate"], 1.0)
        self.assertIsNotNone(capability["chance_corrected"])
        self.assertIn("extraction_failures", capability)
        self.assertIn("unscored", capability)

    def test_the_pilot_answer_records_a_capability_number_per_model_too(self):
        payload = self._build()
        self.assertGreater(len(payload["models"]), 0)
        scored = {model["model_key"]: model["capability"]["n"] for model in payload["models"]}
        # the pooled figure is 4; a per-model figure read from the pooled records would be 4 for
        # every model, so these per-model numbers (2, 1, 1) are the discriminating assertion
        self.assertEqual(scored, {"minicpm5-1b": 2, "nanbeige4-2-3b": 1, "orphan": 1})
        for model in payload["models"]:
            self.assertIn("unscored", model["capability"])

    def test_the_pilot_report_carries_the_projected_sweep_for_the_candidate_counts(self):
        payload = self._build()
        self.assertIn("projected", payload)
        self.assertIn("proposed_counts", payload)
        self.assertIn("resolution", payload)

    def test_the_projection_is_the_proposed_rows_projection_not_the_pilots(self):
        # §9.9: the projection the owner reads is the sweep at the counts about to be frozen,
        # while ``candidate_counts`` records the smaller counts the pilot actually ran
        payload = self._build()
        proposed = self.manifest_payload["suite_counts"]
        self.assertEqual(payload["candidate_counts"], {name: self.counts[name]
                                                       for name in sorted(self.counts)})
        self.assertEqual(payload["proposed_counts"], {name: proposed[name]
                                                      for name in sorted(proposed)})
        self.assertNotEqual(payload["candidate_counts"], payload["proposed_counts"])
        self.assertEqual(payload["projected"]["counts"], payload["proposed_counts"])
        self.assertEqual(payload["resolution"], report.resolution_table(payload["proposed_counts"]))

    def test_the_pilot_report_names_the_models_it_could_not_estimate(self):
        payload = self._build()
        self.assertIn(ORPHAN_MODEL[1], payload["unestimated"])
        self.assertEqual(payload["unestimated"], payload["projected"]["unestimated"])
        for name in (name for _, name in PILOT_MODELS):
            self.assertNotIn(name, payload["unestimated"])

    def test_the_projection_names_every_manifest_model_it_cannot_estimate(self):
        # the manifest's model universe is fed to the projection: a model no pilot run recorded and
        # no legacy table rated is named, never interpolated and never dropped, and the estimated
        # models are counted exactly
        manifest_payload = _manifest(models=[
            "MiniCPM5-1B-Q4_K_M.gguf", "Nanbeige4.2-3B-Q4_K_M.gguf",
            "Qwen3.5-4B-Q4_K_M.gguf",
        ])
        payload = report.build_pilot_report(self.run_dir, manifest_payload, self.counts, self.root)
        self.assertIn("Qwen3.5-4B-Q4_K_M.gguf", payload["unestimated"])
        self.assertEqual(payload["unestimated"], payload["projected"]["unestimated"])
        estimated = [entry for entry in payload["projected"]["models"] if entry["estimated"]]
        self.assertEqual(len(estimated), 2)
        self.assertEqual({entry["model_file"] for entry in estimated},
                         {name for _, name in PILOT_MODELS})

    def test_the_pilot_report_carries_the_run_status(self):
        payload = self._build()
        self.assertEqual(payload["run_status"], "completed")

    def test_a_run_without_run_json_records_an_absent_status_not_completed(self):
        run_dir = self.results_root / manifest.PROTOCOL_VERSION / "runs" / "no-status-run"
        _write_pilot_run(run_dir, "no-status-run",
                         [(ORPHAN_MODEL[0], ORPHAN_MODEL[1], _pilot_records())])
        (run_dir / "run.json").unlink()
        payload = report.build_pilot_report(run_dir, self.manifest_payload, self.counts, self.root)
        self.assertEqual(payload["run_id"], "no-status-run")
        self.assertIsNone(payload["run_status"])
        self.assertIn("run_status", payload)

    def test_a_recorded_model_with_no_items_is_listed_unmeasured_and_in_unestimated(self):
        # R75: a model.json-only directory (an abort before the first item) must not vanish
        unmeasured_dir = self.run_dir / "aborted-model"
        unmeasured_dir.mkdir()
        (unmeasured_dir / "model.json").write_text(
            json.dumps({"model_file": "Aborted-Q4_K_M.gguf"}), encoding="utf-8")
        (unmeasured_dir / "resource.json").write_text(
            json.dumps({"status": "failed", "items_completed": 0}), encoding="utf-8")
        payload = self._build()
        self.assertEqual([entry["model_key"] for entry in payload["unmeasured"]],
                         ["aborted-model"])
        entry = payload["unmeasured"][0]
        self.assertEqual(entry["model_file"], "Aborted-Q4_K_M.gguf")
        self.assertEqual(entry["status"], "failed")
        self.assertIn("Aborted-Q4_K_M.gguf", payload["unestimated"])
        self.assertIn("Aborted-Q4_K_M.gguf",
                      [model["model_file"] for model in payload["projected"]["models"]])
        self.assertNotIn("Aborted-Q4_K_M.gguf",
                         [model["model_file"] for model in payload["models"]])

    def test_a_model_with_no_resource_file_records_an_absent_status_not_a_guess(self):
        unmeasured_dir = self.run_dir / "no-resource-model"
        unmeasured_dir.mkdir()
        (unmeasured_dir / "model.json").write_text(
            json.dumps({"model_file": "NoResource-Q4_K_M.gguf"}), encoding="utf-8")
        payload = self._build()
        entry = [item for item in payload["unmeasured"]
                 if item["model_key"] == "no-resource-model"][0]
        self.assertIsNone(entry["status"])

    def test_the_pilot_report_states_the_basis_of_the_proposed_counts(self):
        # the owner's window is not an input, so the payload must state what the proposal rests on
        payload = self._build()
        self.assertIn("proposed_basis", payload)
        self.assertTrue(payload["proposed_basis"])
        self.assertIn("manifest", payload["proposed_basis"].lower())

    def test_the_pilot_report_cites_the_artifacts_it_read(self):
        payload = self._build()
        by_path = {entry["path"]: entry for entry in payload["source_artifacts"]}
        for model_key, _ in PILOT_MODELS:
            path = str(self.run_dir / model_key / "items.jsonl")
            self.assertIn(path, by_path)
            self.assertIsNotNone(by_path[path]["mtime"])
            self.assertEqual(by_path[path]["sha256"],
                             external.sha256_file(Path(path)))

    def test_the_pilot_report_is_byte_identical_across_two_writes_of_the_same_inputs(self):
        # no wall-clock; the only timestamps are the mtimes of the artifacts it cites
        first = self.root / "first.json"
        second = self.root / "second.json"
        report.write_pilot_report(first, self._build())
        report.write_pilot_report(second, self._build())
        self.assertEqual(first.read_bytes(), second.read_bytes())

    def test_the_pilot_report_lands_beside_the_protocol_manifest(self):
        # results/capability-suite-20261016/pilot.json
        protocol = runner.protocol_dir(self.results_root)
        self.assertEqual(protocol, self.results_root / manifest.PROTOCOL_VERSION)
        report.write_pilot_report(protocol / "pilot.json", self._build())
        pilot = protocol / "pilot.json"
        self.assertTrue(pilot.is_file())
        self.assertEqual(pilot.name, "pilot.json")
        self.assertEqual(pilot.parent, protocol)
        # it must not land at the results root or inside the run directory instead
        self.assertFalse((self.results_root / "pilot.json").exists())
        self.assertFalse((self.run_dir / "pilot.json").exists())
        document = json.loads(pilot.read_text(encoding="utf-8"))
        self.assertEqual([entry["run_id"] for entry in document["runs"]], [PILOT_RUN_ID])

    def test_a_second_pilot_run_merges_by_run_id_rather_than_replacing(self):
        # R50's rule, applied to the pilot report
        runs = self.results_root / manifest.PROTOCOL_VERSION / "runs"
        second_run = runs / "pilot-run-0002"
        _write_pilot_run(second_run, "pilot-run-0002",
                         [(ORPHAN_MODEL[0], ORPHAN_MODEL[1], _pilot_records())])
        path = self.root / "pilot.json"
        report.write_pilot_report(path, self._build())
        report.write_pilot_report(path, self._build(second_run))
        document = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual([entry["run_id"] for entry in document["runs"]],
                         ["pilot-run-0001", "pilot-run-0002"])
        # rewriting the first run replaces its own entry rather than duplicating it
        report.write_pilot_report(path, self._build())
        document = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual([entry["run_id"] for entry in document["runs"]],
                         ["pilot-run-0001", "pilot-run-0002"])


class NotASpecialCaseTests(unittest.TestCase):
    def test_the_pilot_is_the_same_code_path_with_smaller_counts(self):
        import inspect
        self.assertNotIn("pilot", inspect.signature(runner.run_sweep).parameters)

    def test_the_pilot_counts_produce_their_own_suite_digest(self):
        m = _manifest()
        pilot_counts = {"ifeval": 1, "mmlu_pro": 1, "bfcl": 6, "bfcl_irrelevance": 1}
        default_counts = {"ifeval": 3, "mmlu_pro": 2, "bfcl": 6, "bfcl_irrelevance": 1}
        self.assertNotEqual(manifest.suite_digest(manifest.effective_manifest(m, pilot_counts)),
                            manifest.suite_digest(manifest.effective_manifest(m, default_counts)))

    def test_the_pilot_run_writes_a_real_artifact_under_its_own_run_id(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            run_id = "pilot-run-0001"
            run_dir = root / "results" / manifest.PROTOCOL_VERSION / "runs" / run_id
            _write_pilot_run(run_dir, run_id, [
                ("minicpm5-1b", PILOT_MODELS[0][1], _pilot_records())])
            artifact = run_dir / "minicpm5-1b" / "items.jsonl"
            self.assertTrue(artifact.is_file())
            payload = report.build_pilot_report(run_dir, _manifest(),
                                                {"ifeval": 1, "mmlu_pro": 1, "bfcl": 6,
                                                 "bfcl_irrelevance": 1}, root)
            self.assertEqual(payload["run_id"], run_id)
            self.assertEqual(payload["models"][0]["model_key"], "minicpm5-1b")
            self.assertIn(str(artifact),
                          [entry["path"] for entry in payload["source_artifacts"]])


if __name__ == "__main__":
    unittest.main(verbosity=1)
