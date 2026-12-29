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


def tuning_conditions(environment_class="normal-use", browser=True, opencode=True):
    return {
        "environment_class": environment_class,
        "background": {
            "chatgpt_browser_voice": browser, "opencode": opencode,
            "other_running": True, "other_count": 31,
        },
        "available_ram_bytes": 3_000_000_000, "swap_used_bytes": 0,
        "swap_total_bytes": 1_000_000_000, "cpu_load": [0.4, 0.3, 0.2],
        "power_profile": "performance", "idle_temp_c": 62.0,
    }


def tuning_run(identifier="tuning-1", environment_class="normal-use"):
    def trial(threads, decision, reason=None, decode=8.0, temperature=70.0):
        return {
            "phase": "generation", "spec": {"threads": threads, "threads_batch": threads},
            "decision": decision, "reason": reason, "peak_temp_c": temperature,
            "min_available_bytes": 2_000_000_000, "power_profile": "performance",
            "conditions": tuning_conditions(
                environment_class,
                browser=environment_class == "normal-use",
                opencode=environment_class == "normal-use",
            ),
            "metrics": {"primary": {
                "ttft_ms": 120.0, "prefill_tps": 50.0, "decode_tps": decode,
                "sustained_decode_tps": decode, "performance_retention": 0.97,
            }},
        }
    accepted = trial(2, "accepted", decode=8.0, temperature=72.0)
    faster = trial(4, "accepted", decode=10.0, temperature=79.0)
    stopped = trial(8, "stopped", "unsafe temperature", decode=12.0, temperature=95.0)
    return {
        "schema": 1, "run_id": identifier, "kind": "tuning",
        "recorded_at": "2026-12-29T10:00:00Z",
        "model": {"name": "Qwen3.5-2B", "file": "Qwen.gguf", "bytes": 1000,
                  "sha256": "a" * 64, "advertised_context": 262144},
        "runtime": {"name": "llama.cpp", "build": "b13410", "sha256": "b" * 64},
        "device": {"cpu": "Intel i5-8350U", "logical_cpus": 8,
                   "ram_bytes": 7_400_000_000, "graphics": "Intel UHD 620"},
        "settings": {"context": 4096, "batch": 512, "ubatch": 128},
        "environment_class": environment_class,
        "policy": {"thermal_cutoff_c": 85, "sustained_target_c": 80, "cooldown_target_c": 75},
        "trials": [accepted, faster, stopped],
        "recommendations": {
            "fastest_sustainable": {
                "spec": faster["spec"], "phase": "generation", "peak_temp_c": 79.0,
                "metrics": faster["metrics"]["primary"], "basis": "highest sustained decode",
            },
            "balanced_cool": {
                "spec": accepted["spec"], "phase": "generation", "peak_temp_c": 72.0,
                "metrics": accepted["metrics"]["primary"], "basis": "cooler verified trial",
            },
        },
        "outcome": {"status": "stopped", "errors": ["unsafe temperature"]},
    }


class ReportTests(unittest.TestCase):
    def test_pilot_runs_show_environment_class_and_recorded_conditions(self):
        normal = run("normal")
        normal.update(
            environment_class="normal-use",
            baseline_conditions=tuning_conditions("normal-use", True, True),
            limits={"thermal_cutoff_c": 85, "sustained_target_c": 80,
                    "cooldown_target_c": 75},
        )
        clean = run("clean")
        clean.update(
            environment_class="clean-baseline",
            baseline_conditions=tuning_conditions("clean-baseline", False, False),
            limits={"thermal_cutoff_c": 85, "sustained_target_c": 80,
                    "cooldown_target_c": 75},
        )
        text = report.render([normal, clean], "")
        self.assertIn("Conditions: **Normal use**", text)
        self.assertIn("Conditions: **Clean baseline**", text)
        self.assertIn("ChatGPT/browser/voice: yes", text)
        self.assertIn("OpenCode: no", text)
        self.assertIn("cutoff 85.0 °C", text)

    def power_run(self, identifier, profile, power, idle, outcome="completed",
                  threads=1, load=1.0, ram=4_000_000_000):
        value = run(identifier)
        value.update(
            profile=profile,
            baseline_eligible=False,
            environment_class="normal-use",
            settings={"threads": threads, "threads_batch": threads, "context": 2048,
                      "batch": 128, "ubatch": 64},
            baseline_conditions={
                "environment_class": "normal-use",
                "background": {"chatgpt_browser_voice": False, "opencode": True,
                               "other_running": True, "other_count": 100},
                "available_ram_bytes": ram, "swap_used_bytes": 100_000_000,
                "swap_total_bytes": 7_000_000_000, "cpu_load": [load, load, load],
                "power_profile": {
                    "power-saver": "governor=powersave;epp=power",
                    "balanced": "governor=powersave;epp=balance_performance",
                    "performance": "governor=performance;epp=performance",
                }[power],
                "power_profile_name": power,
                "idle_temp_c": idle,
            },
            outcome={"status": outcome, "errors": [] if outcome == "completed" else ["unsafe temperature"]},
        )
        if outcome != "completed":
            value["samples"] = []
        return value

    def test_power_profile_comparison_requires_matched_start_temperature(self):
        saver = self.power_run("saver", "short-calibration-1t", "power-saver", 45)
        balanced = self.power_run("balanced", "short-calibration-1t", "balanced", 62,
                                  outcome="stopped")
        text = report.render([saver, balanced], "")
        self.assertIn("### Power profile comparison", text)
        self.assertIn("| Power Saver | Balanced | Performance |", text)
        table = [line for line in text.splitlines()
                 if line.startswith("| Short calibration (not baseline)")]
        self.assertEqual(len(table), 2)
        saver_row = next(line for line in table if "completed short calibration" in line)
        balanced_row = next(line for line in table if "unsafe temperature" in line)
        self.assertIn("| — |", saver_row)
        self.assertIn("| — |", balanced_row)

    def test_matched_power_profiles_and_full_baseline_label_are_shown(self):
        saver = self.power_run("saver", "short-calibration-1t", "power-saver", 45)
        balanced = self.power_run("balanced", "short-calibration-1t", "balanced", 47,
                                  outcome="stopped")
        full = self.power_run("full", "full-baseline", "performance", 46, threads=4)
        full["baseline_eligible"] = True
        text = report.render([saver, balanced, full], "")
        table = [line for line in text.splitlines()
                 if line.startswith("| Short calibration (not baseline)")]
        self.assertEqual(len(table), 1)
        self.assertIn("completed short calibration", table[0])
        self.assertIn("stopped: unsafe temperature", table[0])
        self.assertIn("| Full baseline |", text)
        self.assertIn("accepted full baseline", text)

    def test_materially_different_load_or_ram_is_qualified_separate(self):
        saver = self.power_run("saver", "short-calibration-1t", "power-saver", 45, load=1.0)
        performance = self.power_run(
            "performance", "short-calibration-1t", "performance", 45, load=2.0
        )
        text = report.render([saver, performance], "")
        table = [line for line in text.splitlines()
                 if line.startswith("| Short calibration (not baseline)")]
        self.assertEqual(len(table), 2)
        self.assertIn("separate evidence", text)
        self.assertIn("Comparability", text)

    def test_live_telemetry_is_shown_and_missing_values_are_explicit(self):
        value = run()
        value["samples"][0]["cpu_frequency_min_mhz"] = 1200
        value["samples"][0]["cpu_frequency_max_mhz"] = 2400
        value["live_telemetry"] = {
            "monitor_samples": 5,
            "cpu_frequency_mhz": {"observed": True, "min": 1200, "max": 2400, "last": 2000},
            "stream": {"observed": True, "tokens": 3, "live_tps": 4.5, "elapsed_s": 0.7},
        }
        text = report.render([value], "")
        self.assertIn("1200–2400 MHz sampled", text)
        self.assertIn("stream observed 3 tokens", text)
        self.assertIn("1200–2400", text)
        missing = run("missing")
        missing["live_telemetry"] = {
            "monitor_samples": 2,
            "cpu_frequency_mhz": {"observed": False, "min": None, "max": None, "last": None},
            "stream": {"observed": False, "tokens": None, "live_tps": None, "elapsed_s": None},
        }
        text = report.render([missing], "")
        self.assertIn("CPU frequency not observed", text)
        self.assertIn("stream tokens/speed not observed", text)

    def test_tuning_record_shows_verified_trials_and_keeps_failures_separate(self):
        text = report.render([tuning_run()], "")
        self.assertIn("Thread sweep", text)
        self.assertIn("| generation | 2 | 2 | accepted |", text)
        self.assertIn("| generation | 8 | 8 | stopped | unsafe temperature |", text)
        self.assertIn("fastest sustainable", text)
        self.assertIn("balanced / cool", text)
        self.assertIn("never counted as a verified preset", text)

    def test_normal_use_and_clean_baseline_are_visibly_distinct(self):
        normal = tuning_run("normal", "normal-use")
        clean = tuning_run("clean", "clean-baseline")
        text = report.render([normal, clean], "")
        self.assertIn("**Normal use**", text)
        self.assertIn("**Clean baseline**", text)
        self.assertIn("ChatGPT/browser/voice: yes", text)
        self.assertIn("ChatGPT/browser/voice: no", text)
        self.assertIn("OpenCode: yes", text)
        self.assertIn("OpenCode: no", text)
        self.assertIn("available RAM", text)
        self.assertIn("swap", text)
        self.assertIn("CPU load", text)
        self.assertIn("idle 62.0 °C", text)

    def test_tuning_without_verified_trials_makes_no_recommendation(self):
        record = tuning_run()
        record["trials"] = record["trials"][-1:]
        record["recommendations"] = {}
        text = report.render([record], "")
        self.assertIn("No verified recommendation", text)
        self.assertNotIn("Recommended fastest", text)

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
        self.assertIn("2 completed baseline(s)", text)
        self.assertIn("0 completed short calibration(s)", text)
        self.assertIn("0 completed experimental run(s)", text)

    def test_experimental_thermal_policy_is_not_mixed_with_standard_baselines(self):
        experiment = run("experimental")
        experiment.update(
            profile="full-baseline", baseline_eligible=False,
            thermal_policy={
                "name": "experimental-90", "hard_cutoff_c": 90,
                "sustained_target_c": 80, "cooldown_target_c": 75,
                "experimental": True,
            },
            limits={"thermal_cutoff_c": 90, "sustained_target_c": 80,
                    "cooldown_target_c": 75},
        )
        text = report.render([experiment], "")
        self.assertIn("**Experimental experimental-90 — not a standard baseline**", text)
        self.assertIn("0 completed baseline(s)", text)
        self.assertIn("1 completed experimental run(s)", text)
        self.assertIn("cutoff 90.0 °C", text)

    def test_short_calibration_is_not_counted_as_a_baseline(self):
        calibration = run("calibration")
        calibration.update(
            profile="short-calibration", profile_label="Short calibration",
            baseline_eligible=False,
        )
        text = report.render([calibration], "")
        self.assertIn("Short calibration — not a full baseline", text)
        self.assertIn("0 completed baseline(s)", text)
        self.assertIn("1 completed short calibration(s)", text)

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
