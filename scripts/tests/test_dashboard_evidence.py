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
        quality_metrics = {r.metric for r in records if r.axis == "quality"}
        self.assertEqual(
            quality_metrics,
            {"quality_index_overall", "arc_challenge", "hellaswag", "gsm8k", "practical", "evalplus"},
        )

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
