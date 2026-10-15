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


def _complete_tasks():
    return ([_task("arc_challenge", True)] * 20 + [_task("hellaswag", True)] * 15
            + [_task("gsm8k", True)] * 25 + [_task("practical", True)] * 10
            + [_task("evalplus", True)] * 30)


def _write_summary(root, model, tasks, model_file=None, **extra):
    path = Path(root) / "summary.json"
    path.write_text(json.dumps(_summary(model, tasks, **extra)))
    if model_file is not None:
        model_dir = Path(root) / model
        model_dir.mkdir(parents=True, exist_ok=True)
        (model_dir / "model.json").write_text(json.dumps({"model_file": model_file}))
    return path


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


class InstalledResolutionTests(unittest.TestCase):
    def test_model_json_model_file_resolves_installed(self):
        # R15: identity comes from the sibling model.json's model_file, keyed as a plain filename
        with tempfile.TemporaryDirectory() as tmp:
            path = _write_summary(tmp, "K2-alias", _complete_tasks(),
                                  model_file="K2-Horizon-0.9B-Q4_K_M.gguf")
            records = evidence.load_standard100(
                path, {"K2-Horizon-0.9B-Q4_K_M.gguf": "/disk/K2-Horizon-0.9B-Q4_K_M.gguf"})
        self.assertTrue(records)
        record = records[0]
        self.assertEqual(record.model_file, "K2-Horizon-0.9B-Q4_K_M.gguf")
        self.assertEqual(record.model_key, "k2-horizon-0.9b-q4_k_m")
        self.assertEqual(record.model_label, "K2-alias")
        self.assertTrue(record.installed)
        self.assertEqual(record.model_path, "/disk/K2-Horizon-0.9B-Q4_K_M.gguf")
        self.assertEqual(record.notes, "")

    def test_per_model_directory_resolves_from_sibling_model_json(self):
        # a per-model directory is also "a directory containing summary.json"
        with tempfile.TemporaryDirectory() as tmp:
            model_dir = Path(tmp) / "K2-alias"
            model_dir.mkdir(parents=True)
            (model_dir / "summary.json").write_text(
                json.dumps(_summary("K2-alias", _complete_tasks())))
            (model_dir / "model.json").write_text(
                json.dumps({"model_file": "K2-Horizon-0.9B-Q4_K_M.gguf"}))
            records = evidence.load_standard100(
                model_dir, {"K2-Horizon-0.9B-Q4_K_M.gguf": "/disk/K2-Horizon-0.9B-Q4_K_M.gguf"})
        self.assertTrue(records)
        self.assertTrue(all(r.installed for r in records))
        self.assertTrue(all(r.model_path == "/disk/K2-Horizon-0.9B-Q4_K_M.gguf" for r in records))

    def test_missing_model_json_is_uninstalled_and_explained(self):
        # R15 fallback: no model.json -> installed False and the reason is in notes
        with tempfile.TemporaryDirectory() as tmp:
            path = _write_summary(tmp, "m.gguf", _complete_tasks())
            records = evidence.load_standard100(path, {"m.gguf": "/disk/m.gguf"})
        self.assertTrue(records)
        self.assertTrue(all(r.installed is False for r in records))
        self.assertTrue(all(r.model_path is None for r in records))
        self.assertTrue(all(r.notes for r in records))

    def test_unreadable_summary_returns_empty_list(self):
        # Review Focus #4: no usable summary must not crash the loader
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(evidence.load_standard100(Path(tmp) / "absent" / "summary.json", {}), [])
            self.assertEqual(evidence.load_standard100(Path(tmp), {}), [])
            bad = Path(tmp) / "summary.json"
            bad.write_text("{ not json")
            self.assertEqual(evidence.load_standard100(bad, {}), [])


class TelemetryRecordTests(unittest.TestCase):
    def test_elapsed_seconds_is_a_resource_record_in_seconds(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _write_summary(tmp, "m.gguf", _complete_tasks(), elapsed_seconds=100.0)
            records = evidence.load_standard100(path, {})
        elapsed = next(r for r in records if r.metric == "elapsed_seconds")
        self.assertEqual(elapsed.axis, "resource")
        self.assertEqual(elapsed.unit, "seconds")
        self.assertEqual(elapsed.value, 100.0)

    def test_no_speed_records_are_emitted(self):
        # R12: Task 3 is the sole owner of speed records
        tasks = [dict(item, generation_tokens_per_second=5.0, prompt_tokens_per_second=20.0)
                 for item in _complete_tasks()]
        with tempfile.TemporaryDirectory() as tmp:
            path = _write_summary(tmp, "m.gguf", tasks,
                                  elapsed_seconds=100.0, peak_rss_gib=3.5)
            records = evidence.load_standard100(path, {})
        self.assertFalse(any(r.axis == "speed" for r in records))

    def test_null_peak_rss_is_none_not_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _write_summary(tmp, "m.gguf", _complete_tasks(), peak_rss_gib=None)
            records = evidence.load_standard100(path, {})
        rss = next(r for r in records if r.metric == "peak_rss_gib")
        self.assertIsNone(rss.value)

    def test_protocol_version_is_first_twelve_of_manifest_digest(self):
        digest = "abcdef0123456789"
        with tempfile.TemporaryDirectory() as tmp:
            path = _write_summary(tmp, "m.gguf", _complete_tasks(), manifest_digest=digest)
            records = evidence.load_standard100(path, {})
        self.assertTrue(records)
        self.assertTrue(all(r.protocol_version == digest[:12] for r in records))

    def test_overall_record_notes_incomplete_coverage(self):
        tasks = ([_task("arc_challenge", True)] * 10 + [_task("arc_challenge", None)] * 10
                 + [_task("hellaswag", True)] * 15 + [_task("gsm8k", True)] * 25
                 + [_task("practical", True)] * 10 + [_task("evalplus", True)] * 30)
        with tempfile.TemporaryDirectory() as tmp:
            path = _write_summary(tmp, "m.gguf", tasks)
            records = evidence.load_standard100(path, {})
        overall = next(r for r in records if r.metric == "quality_index_overall")
        self.assertEqual(overall.n, 90)
        self.assertIn("90 of 100", overall.notes)

    def test_failed_model_emits_no_quality_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _write_summary(tmp, "m.gguf", _complete_tasks(),
                                  status="failed", error="sandbox exploded")
            records = evidence.load_standard100(path, {})
        self.assertFalse(any(r.axis == "quality" for r in records))


if __name__ == "__main__":
    unittest.main()
