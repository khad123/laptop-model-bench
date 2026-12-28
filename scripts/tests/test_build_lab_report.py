"""The lab report is additive and keeps settings, samples, and device identity."""

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "build_lab_report.py"
SPEC = importlib.util.spec_from_file_location("build_lab_report", SCRIPT)
report = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(report)


def sample(index, workload, ttft=100.0, prompt=80.0, decode=10.0):
    return {
        "workload": workload, "repeat": index, "phase": "measured",
        "ttft_ms": ttft + index, "prefill_tps": prompt, "decode_tps": decode,
        "prompt_n": workload, "predicted_n": 128, "total_s": 13.0,
        "mem_available_min_bytes": 2_000_000_000, "process_rss_peak_bytes": 1_300_000_000,
        "temp_max_c": 67.0,
    }


def run(identifier="pilot-1", model="Qwen3.5-2B", threads=4):
    return {
        "schema": 1, "run_id": identifier, "kind": "pilot",
        "recorded_at": "2026-12-29T10:00:00Z",
        "model": {"name": model, "file": model + ".gguf", "bytes": 1000,
                  "sha256": "a" * 64, "advertised_context": 262144},
        "runtime": {"name": "llama.cpp", "build": "b13410", "commit": "afaa31378",
                    "sha256": "b" * 64},
        "device": {"cpu": "Intel i5-8350U", "logical_cpus": 8,
                   "ram_bytes": 7_400_000_000, "graphics": "Intel UHD 620"},
        "settings": {"threads": threads, "context": 4096, "batch": 512, "ubatch": 128},
        "protocol": {"repeats": 3, "output_tokens": 128},
        "outcome": {"status": "completed"},
        "samples": [sample(i, w) for w in (512, 2048) for i in (1, 2, 3)],
    }


class ReportTests(unittest.TestCase):
    def test_report_shows_exact_setup_and_individual_samples(self):
        text = report.render([run()], report.chart_svg([run()]))
        self.assertIn("2026-12-29", text)
        self.assertIn("Qwen3.5-2B", text)
        self.assertIn("Intel i5-8350U", text)
        self.assertIn("Intel UHD 620", text)
        self.assertIn("| 4 | 4096 | 512 | 128 |", text)
        self.assertIn("| 512 | 1 |", text)
        self.assertIn("| 2048 | 3 |", text)
        self.assertIn("advertised 262144", text)

    def test_multiple_runs_are_all_kept_in_order(self):
        text = report.render([run("b", "Second"), run("a", "First")], "")
        self.assertLess(text.index("First"), text.index("Second"))
        self.assertIn("2 completed run(s)", text)

    def test_report_does_not_claim_a_tested_full_context(self):
        text = report.render([run()], "")
        self.assertIn("Configured context is 4096", text)
        self.assertIn("not a practical-context claim", text)

    def test_svg_escapes_labels_and_plots_all_workloads(self):
        svg = report.chart_svg([run("one", "A & B")])
        self.assertIn("A &amp; B", svg)
        self.assertIn("512", svg)
        self.assertIn("2048", svg)

    def test_stopped_run_shows_reason_and_does_not_invent_samples(self):
        stopped = run()
        stopped["outcome"] = {"status": "stopped", "errors": ["temperature limit"]}
        stopped["samples"] = []
        text = report.render([stopped], "")
        self.assertIn("**stopped**", text)
        self.assertIn("temperature limit", text)
        self.assertIn("No measured samples", text)

    def test_stopped_partial_samples_are_not_presented_as_a_baseline(self):
        stopped = run()
        stopped["outcome"] = {"status": "stopped", "errors": ["temperature limit"]}
        text = report.render([stopped], "")
        self.assertNotIn("| 512 | 1 |", text)
        self.assertIn("6 partial sample(s)", text)

    def test_svg_without_measurements_is_explicit(self):
        svg = report.chart_svg([run() | {"samples": []}])
        self.assertIn("No measured samples", svg)

    def test_empty_input_is_explicit(self):
        self.assertIn("No lab runs", report.render([], ""))

    def test_load_jsonl_rejects_non_records(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "runs.jsonl"
            path.write_text(json.dumps(run()) + "\n\n")
            self.assertEqual(len(report.load_jsonl(path)), 1)
            path.write_text("{}\n")
            with self.assertRaises(ValueError):
                report.load_jsonl(path)


if __name__ == "__main__":
    unittest.main()
