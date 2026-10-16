#!/usr/bin/env python3
"""The clean-baseline protocol: runner parsing, the loader, and the side-by-side section.

This is the second measurement protocol. The tests here pin the four properties the
mechanism depends on:

* the artifact's records are emitted **key-present-only** and selected by **metric name** and
  by the artifact's **recorded** thread count, never by row position;
* the two protocols are **never merged** - the clean-baseline records do not move a single
  Standard-100 quality number, and a metric both protocols report is refused rather than
  averaged;
* **swap-in drives the fit verdict** on this real data: MiniCPM5-1B and K2-Horizon fit,
  MiniCPM5-2B does not;
* ``-t 4`` beats ``-t 8`` on every model measured, which is the section's actionable finding.

Run as ``python3 scripts/tests/test_dashboard_clean_baseline.py`` (unittest, stdlib only).
"""

import contextlib
import html
import io
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import run_clean_baseline as runner
from dashboard import audit, evidence, render, score

ARTIFACT = ROOT / "results" / evidence.CLEAN_BASELINE_VERSION
RAW_OUTPUTS = Path("/tmp/opencode/fitcheck")
GROUP = evidence.CLEAN_BASELINE_VERSION
FROZEN = 4
GENERATED_AT = "2026-10-15T09:20:57+00:00"
_CACHE = {path.name: str(path)
          for path in sorted(Path.home().joinpath(".cache/huggingface/hub").rglob("*.gguf"))}
_MIB = 1024.0

_TABLE = """| model                          |       size |     params | backend    | threads |            test |                  t/s |
| ------------------------------ | ---------: | ---------: | ---------- | ------: | --------------: | -------------------: |
| {arch}         | {size} |     1.08 B | CPU        |       4 |           tg128 |         17.27 ± 0.13 |
| {arch}         | {size} |     1.08 B | CPU        |       4 |           pp512 |        144.52 ± 7.98 |

build: 81bc6b83f (11200)
"""


def _store():
    """Return ``(records, scores, groups, findings)`` for the real repository, once."""
    global _STORE
    try:
        return _STORE
    except NameError:
        records = evidence.build_evidence_store(ROOT, _CACHE)
        scores = score.score_models(records)
        _STORE = (records, scores, score.tie_groups(scores),
                  audit.find_audit_findings(records, scores))
        return _STORE


def _write_artifact(root, runs, *, frozen=4, threads=(4, 8)):
    """Write a minimal synthetic clean-baseline artifact under ``root/results``."""
    directory = Path(root) / "results" / evidence.CLEAN_BASELINE_VERSION
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "run.json").write_text(json.dumps({
        "protocol": evidence.CLEAN_BASELINE, "protocol_version": GROUP,
        "comparable_group": GROUP, "measured_at": "2026-01-01T00:00:00+00:00",
        "llama_bench": {"binary": "/bin/llama-bench", "build": "test-build"},
        "settings": {"ngl": 0, "p": 512, "n": 128, "repetitions": 1, "delay": 0,
                     "threads": list(threads), "frozen_threads": frozen},
        "host": {"contention_floor_gib": 3.3, "contended": False},
        "models": [{"model_file": "A-Q4_K_M.gguf", "sha256": "a" * 64, "size_gib": 1.0}]}),
        encoding="utf-8")
    (directory / "measurements.json").write_text(json.dumps({
        "protocol": evidence.CLEAN_BASELINE, "protocol_version": GROUP,
        "comparable_group": GROUP, "runs": runs}), encoding="utf-8")
    return Path(root), directory


def _run_row(model_file="A-Q4_K_M.gguf", threads=4, **overrides):
    row = {"model_file": model_file, "threads": threads, "status": "ok",
           "peak_rss_mib": 1024.0, "swap_out_mib": 0.0, "swap_in_mib": 0.0,
           "available_min_mib": 4096.0, "prefill_tokens_per_second": 100.0,
           "decode_tokens_per_second": 10.0}
    row.update(overrides)
    return row


def _records_for(row):
    with tempfile.TemporaryDirectory() as tmp:
        _write_artifact(tmp, [row])
        return evidence.load_clean_baseline(Path(tmp), {})


def _text(markup):
    """Return the visible text of an HTML fragment, whitespace-collapsed."""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", markup))).strip()


def _by_metric(records):
    return {record.metric: record for record in records}


class RunnerParserTests(unittest.TestCase):
    def test_rates_are_selected_by_test_name_not_row_position(self):
        text = _TABLE.format(arch="llama ?B Q4_K - Medium", size="651.29 MiB")
        parsed = runner.parse_llama_bench(text)
        self.assertEqual(parsed["prefill_tokens_per_second"], 144.52)
        self.assertEqual(parsed["prefill_stddev"], 7.98)
        self.assertEqual(parsed["decode_tokens_per_second"], 17.27)
        self.assertEqual(parsed["build_number"], "81bc6b83f (11200)")

    def test_a_missing_row_is_absent_rather_than_zero(self):
        text = _TABLE.format(arch="llama ?B Q4_K - Medium", size="651.29 MiB")
        text = text.replace("tg128 |         17.27 ± 0.13", "pp256 |         17.27 ± 0.13")
        parsed = runner.parse_llama_bench(text)
        self.assertNotIn("decode_tokens_per_second", parsed)
        self.assertIn("prefill_tokens_per_second", parsed)

    def test_a_run_with_neither_rate_raises_rather_than_recording_nothing(self):
        with self.assertRaises(runner.RunError):
            runner.parse_llama_bench("| x | y |\n\nbuild: abc\n")

    @unittest.skipUnless((RAW_OUTPUTS / "out-minicpm5-1b-t4.txt").is_file(),
                         "preserved raw llama-bench output not present")
    def test_parses_the_preserved_raw_output_to_the_recorded_numbers(self):
        table = {("minicpm5-1b", 4): (144.52, 17.27), ("minicpm5-1b", 8): (116.41, 13.44),
                 ("minicpm5-2b", 4): (36.6, 7.12), ("minicpm5-2b", 8): (35.04, 5.5),
                 ("k2-horizon-0.9b", 4): (78.37, 15.97), ("k2-horizon-0.9b", 8): (75.2, 12.0)}
        for (model, threads), (prefill, decode) in table.items():
            text = (RAW_OUTPUTS / f"out-{model}-t{threads}.txt").read_text(encoding="utf-8")
            parsed = runner.parse_llama_bench(text)
            self.assertEqual(parsed["prefill_tokens_per_second"], prefill)
            self.assertEqual(parsed["decode_tokens_per_second"], decode)

    def test_contention_check_refuses_below_the_floor_and_allows_at_it(self):
        self.assertIsNotNone(runner.check_contention(2.4))
        self.assertIn("browser", runner.check_contention(2.4))
        self.assertIsNone(runner.check_contention(3.3))
        self.assertIsNone(runner.check_contention(4.0))

    def test_contention_check_refuses_when_the_kernel_reports_nothing(self):
        self.assertIsNotNone(runner.check_contention(None))
        self.assertIn("unknown", runner.check_contention(None))

    def test_contention_floor_is_the_measured_clean_value(self):
        self.assertEqual(runner.CONTENTION_MIN_AVAILABLE_GIB, 3.3)

    def test_meminfo_vmstat_and_vmhwm_parse(self):
        meminfo = runner.parse_meminfo("MemTotal:       7735716 kB\nMemAvailable: 4222664 kB\n")
        self.assertAlmostEqual(runner.available_gib(meminfo), 4222664 / (1024 * 1024))
        self.assertEqual(runner.parse_vmstat("pswpin 12\npswpout 34\n"), {"pswpin": 12,
                                                                         "pswpout": 34})
        self.assertEqual(runner.parse_vmhwm("Name:\tx\nVmHWM:\t4096 kB\n"), 4096 * 1024)
        self.assertIsNone(runner.parse_vmhwm("Name:\tx\n"))

    def test_benchmark_command_records_every_setting(self):
        command = runner.benchmark_command("/bin/llama-bench", Path("/m/A.gguf"), 4, ngl=0,
                                           p=512, n=128, repetitions=5, delay=5)
        self.assertEqual(command[-2:], ["-t", "4"])
        for flag in ("-ngl", "-p", "-n", "-r", "--delay"):
            self.assertIn(flag, command)


class RunnerIdempotenceTests(unittest.TestCase):
    def test_a_failed_rerun_never_overwrites_a_recorded_ok_entry(self):
        existing = [_run_row(threads=4)]
        merged = runner.merge_runs(existing, [{"model_file": "A-Q4_K_M.gguf", "threads": 4,
                                               "status": "error", "error": "boom"}], False)
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["status"], "ok")

    def test_only_force_replaces_a_recorded_ok_entry(self):
        existing = [_run_row(threads=4, decode_tokens_per_second=10.0)]
        newer = [_run_row(threads=4, decode_tokens_per_second=20.0)]
        self.assertEqual(runner.merge_runs(existing, newer, False)[0][
            "decode_tokens_per_second"], 10.0)
        self.assertEqual(runner.merge_runs(existing, newer, True)[0][
            "decode_tokens_per_second"], 20.0)

    def test_a_failed_entry_stays_visible_rather_than_being_dropped(self):
        merged = runner.merge_runs([], [{"model_file": "A.gguf", "threads": 4,
                                         "status": "error"}], False)
        self.assertEqual([entry["status"] for entry in merged], ["error"])

    def test_plan_skips_entries_already_recorded_ok(self):
        existing = [_run_row(threads=4), {"model_file": "A-Q4_K_M.gguf", "threads": 8,
                                          "status": "error"}]
        requests = [("A-Q4_K_M.gguf", 4), ("A-Q4_K_M.gguf", 8)]
        self.assertEqual(runner.plan(requests, existing, False), [("A-Q4_K_M.gguf", 8)])
        self.assertEqual(runner.plan(requests, existing, True), requests)

    def test_guard_refuses_a_changed_model_file(self):
        recorded = {"models": [{"model_file": "A.gguf", "sha256": "a" * 64}]}
        with self.assertRaises(runner.RunError):
            runner.guard_unchanged(recorded, [{"model_file": "A.gguf", "sha256": "b" * 64}],
                                   False)
        runner.guard_unchanged(recorded, [{"model_file": "A.gguf", "sha256": "b" * 64}], True)

    def test_atomic_write_leaves_no_temporary_behind(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "run.json"
            runner.atomic_write_json(path, {"a": 1})
            runner.atomic_write_json(path, {"a": 2})
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"a": 2})
            self.assertEqual(list(Path(tmp).glob("*.tmp")), [])

    def test_a_corrupt_artifact_is_read_as_empty_and_left_on_disk(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "measurements.json"
            path.write_text("{not json", encoding="utf-8")
            self.assertEqual(runner.load_existing(path), {})
            self.assertEqual(path.read_text(encoding="utf-8"), "{not json")


class LoaderSelectionTests(unittest.TestCase):
    def test_absent_artifact_yields_no_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(evidence.load_clean_baseline(Path(tmp), {}), [])
            self.assertIsNone(evidence.load_clean_baseline_artifact(Path(tmp)))

    def test_key_present_only_an_absent_key_yields_no_record(self):
        row = _run_row()
        del row["swap_in_mib"]
        records = _by_metric(_records_for(row))
        self.assertNotIn("swap_in_gib", records)
        self.assertIn("swap_out_gib", records)
        self.assertIn("peak_rss_gib", records)
        self.assertIn("available_ram_gib", records)

    def test_a_present_but_null_key_yields_a_record_with_no_value(self):
        records = _by_metric(_records_for(_run_row(available_min_mib=None)))
        self.assertIn("available_ram_gib", records)
        self.assertIsNone(records["available_ram_gib"].value)

    def test_records_are_selected_by_metric_name_never_positionally(self):
        records = _records_for(_run_row(peak_rss_mib=2048.0, swap_out_mib=256.0,
                                        swap_in_mib=64.0, available_min_mib=3072.0,
                                        prefill_tokens_per_second=11.0,
                                        decode_tokens_per_second=22.0))
        values = {record.metric: record.value for record in records}
        self.assertEqual(values["peak_rss_gib"], 2.0)
        self.assertEqual(values["swap_out_gib"], 0.25)
        self.assertEqual(values["swap_in_gib"], 0.0625)
        self.assertEqual(values["available_ram_gib"], 3.0)
        self.assertEqual(values["prefill_tokens_per_second"], 11.0)
        self.assertEqual(values["decode_tokens_per_second"], 22.0)

    def test_the_frozen_profile_is_selected_by_recorded_thread_count_not_position(self):
        rows = [_run_row(threads=4, decode_tokens_per_second=10.0),
                _run_row(threads=8, decode_tokens_per_second=99.0)]
        with tempfile.TemporaryDirectory() as tmp:
            _write_artifact(tmp, rows, frozen=8)
            records = _by_metric(evidence.load_clean_baseline(Path(tmp), {}))
        self.assertEqual(records["decode_tokens_per_second"].value, 99.0)
        self.assertEqual(records["decode_tokens_per_second"].notes,
                         evidence.SPEED_SOURCE_CLEAN_BASELINE)

    def test_only_the_frozen_profile_contributes_records(self):
        rows = [_run_row(threads=4), _run_row(threads=8)]
        with tempfile.TemporaryDirectory() as tmp:
            _write_artifact(tmp, rows)
            records = evidence.load_clean_baseline(Path(tmp), {})
        self.assertEqual(len(records), 6)
        self.assertEqual({record.notes for record in records if record.axis == "resource"},
                         {"threads=4"})

    def test_speed_records_carry_their_source_label(self):
        records = [record for record in _records_for(_run_row()) if record.axis == "speed"]
        self.assertEqual({record.notes for record in records},
                         {evidence.SPEED_SOURCE_CLEAN_BASELINE})
        self.assertEqual({record.axis for record in _records_for(_run_row())},
                         {"resource", "speed"})


@unittest.skipUnless(ARTIFACT.is_dir(), "clean-baseline artifact not present")
class RealArtifactTests(unittest.TestCase):
    MODELS = ("k2-horizon-0.9b-q4_k_m", "minicpm5-1b-q4_k_m", "minicpm5-2b-q4_k_m")

    @classmethod
    def setUpClass(cls):
        cls.clean = evidence.load_clean_baseline_artifact(ROOT)
        cls.records, cls.scores, cls.groups, cls.findings = _store()
        cls.by_key = {item.model_key: item for item in cls.scores}
        cls.clean_records = [record for record in cls.records
                             if record.comparable_group == GROUP]

    def test_the_artifact_records_its_full_provenance(self):
        run = json.loads((ARTIFACT / "run.json").read_text(encoding="utf-8"))
        self.assertEqual(run["protocol"], evidence.CLEAN_BASELINE)
        self.assertEqual(run["comparable_group"], GROUP)
        self.assertTrue(run["measured_at"])
        self.assertEqual(run["llama_bench"]["build"], "81bc6b83f (11200)")
        self.assertEqual(run["settings"]["threads"], [4, 8])
        self.assertEqual(run["settings"]["frozen_threads"], 4)
        self.assertEqual(run["settings"]["repetitions"], 5)
        self.assertEqual(run["settings"]["delay"], 5)
        self.assertEqual(run["host"]["contention_floor_gib"], 3.3)
        self.assertFalse(run["host"]["contended"])
        self.assertEqual({model["model_file"] for model in run["models"]},
                         {"MiniCPM5-1B-Q4_K_M.gguf", "MiniCPM5-2B-Q4_K_M.gguf",
                          "K2-Horizon-0.9B-Q4_K_M.gguf"})
        for model in run["models"]:
            self.assertRegex(model["sha256"], r"^[0-9a-f]{64}$")
            self.assertGreater(model["size_bytes"], 0)

    def test_the_recorded_sha256_matches_the_model_file_on_disk(self):
        run = json.loads((ARTIFACT / "run.json").read_text(encoding="utf-8"))
        checked = 0
        for model in run["models"]:
            path = _CACHE.get(model["model_file"])
            if path is None:
                continue
            if runner.sha256_of(Path(path)) != model["sha256"]:
                self.fail(f"{model['model_file']} no longer matches the recorded digest")
            checked += 1
        self.assertGreater(checked, 0, "no model file was available to check")

    def test_only_three_models_are_measured_and_the_run_is_partial(self):
        self.assertEqual([model.model_key for model in self.clean.models], list(self.MODELS))
        self.assertEqual(self.clean.measurement_count(), 6)
        self.assertEqual(len(self.scores), 18)

    def test_the_loader_matches_the_recorded_measurements(self):
        expected = {"minicpm5-1b-q4_k_m": (1072.0, 0.0, 0.0, 3664.0, 144.52, 17.27),
                    "k2-horizon-0.9b-q4_k_m": (1146.0, 141.0, 0.0, 3712.0, 78.37, 15.97),
                    "minicpm5-2b-q4_k_m": (2517.0, 242.0, 75.0, 3361.0, 36.6, 7.12)}
        for model in self.clean.models:
            run = model.frozen(FROZEN)
            peak, out, swap_in, avail, prefill, decode = expected[model.model_key]
            self.assertEqual(run.peak_rss_gib, round(peak / _MIB, 6))
            self.assertEqual(run.swap_out_gib, round(out / _MIB, 6))
            self.assertEqual(run.swap_in_gib, round(swap_in / _MIB, 6))
            self.assertEqual(run.available_ram_gib, round(avail / _MIB, 6))
            self.assertEqual(run.prefill_tokens_per_second, prefill)
            self.assertEqual(run.decode_tokens_per_second, decode)

    def test_the_store_carries_the_second_protocol_with_its_own_group(self):
        self.assertEqual(len(self.clean_records), 18)
        for record in self.clean_records:
            self.assertEqual(record.protocol, evidence.CLEAN_BASELINE)
            self.assertEqual(record.protocol_version, GROUP)
            self.assertIn(record.axis, {"resource", "speed"})
            self.assertEqual(record.source_path, str(ARTIFACT / "measurements.json"))
        groups = {record.comparable_group for record in self.clean_records}
        self.assertEqual(groups, {GROUP})
        self.assertNotIn(evidence.CLEAN_BASELINE_VERSION, {"standard-100-v1"})


class NeverMergedTests(unittest.TestCase):
    MODELS = RealArtifactTests.MODELS

    @classmethod
    def setUpClass(cls):
        cls.records, cls.scores, _, cls.findings = _store()

    def test_no_quality_record_comes_from_the_clean_baseline(self):
        self.assertEqual([record.metric for record in self.records
                          if record.comparable_group == GROUP and record.axis == "quality"], [])

    def test_the_standard100_index_is_identical_with_and_without_the_clean_baseline(self):
        without = [record for record in self.records if record.comparable_group != GROUP]
        before = {item.model_key: item for item in score.score_models(without)}
        after = {item.model_key: item for item in self.scores}
        self.assertEqual(set(before), set(after))
        for key in sorted(after):
            self.assertEqual(before[key].quality_index, after[key].quality_index, key)
            self.assertEqual(before[key].quality_index_se, after[key].quality_index_se, key)
            self.assertEqual(before[key].fits, after[key].fits, key)
            self.assertEqual(
                {name: category.score for name, category in before[key].categories.items()},
                {name: category.score for name, category in after[key].categories.items()},
                key)
        self.assertEqual(score.competition_rank(list(before.values())),
                         score.competition_rank(self.scores))
        self.assertEqual(score.tie_groups(list(before.values())),
                         score.tie_groups(self.scores))

    def test_cross_protocol_metrics_are_refused_not_averaged(self):
        # spec 6.1's guard fires for exactly the metrics both protocols report, so the
        # Standard-100 value is withheld rather than one protocol silently winning.
        for key in self.MODELS:
            item = {row.model_key: row for row in self.scores}[key]
            self.assertIsNone(item.peak_rss_gib, key)
            self.assertIsNone(item.decode_tokens_per_second, key)
            self.assertEqual(item.fit_verdict, score.FIT_VERDICT_NOT_MEASURED, key)
        conflicting = {finding.model_key for finding in self.findings
                       if finding.kind == audit.COMPARABLE_GROUP_CONFLICT}
        self.assertEqual(conflicting, set(self.MODELS))

    def test_the_guard_still_works_when_only_one_protocol_reports_a_metric(self):
        # a metric only Standard-100 reports is still selected: the guard refuses a conflict,
        # not all data.
        item = {row.model_key: row for row in self.scores}["nanbeige4.2-3b-q4_k_m"]
        self.assertIsNotNone(item.peak_rss_gib)
        self.assertEqual(item.fit_verdict, score.FIT_VERDICT_INDETERMINATE)


@unittest.skipUnless(ARTIFACT.is_dir(), "clean-baseline artifact not present")
class FitVerdictTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.clean = evidence.load_clean_baseline_artifact(ROOT)

    def _verdict(self, key):
        model = next(item for item in self.clean.models if item.model_key == key)
        run = model.frozen(self.clean.frozen_threads)
        return score._fit_verdict(run.peak_rss_gib, run.swap_in_gib, run.available_ram_gib)

    def test_swap_in_drives_the_verdict_on_the_real_data(self):
        fits, verdict, _ = self._verdict("minicpm5-1b-q4_k_m")
        self.assertIs(fits, True)
        self.assertEqual(verdict, score.FIT_VERDICT_FITS)
        fits, verdict, _ = self._verdict("k2-horizon-0.9b-q4_k_m")
        self.assertIs(fits, True)
        self.assertEqual(verdict, score.FIT_VERDICT_FITS)
        fits, verdict, reason = self._verdict("minicpm5-2b-q4_k_m")
        self.assertIs(fits, False)
        self.assertEqual(verdict, score.FIT_VERDICT_DOES_NOT_FIT)
        self.assertIn("swap-in", reason)

    def test_the_marginal_model_is_just_over_the_shares_threshold(self):
        # 75 MiB of swap-in against 2517 MiB of peak RSS is 2.98%, over the 2% limb - the
        # boundary the verdict turns on, asserted arithmetically so it is non-vacuous.
        model = next(item for item in self.clean.models
                     if item.model_key == "minicpm5-2b-q4_k_m")
        run = model.frozen(self.clean.frozen_threads)
        share = run.swap_in_share()
        self.assertIsNotNone(share)
        self.assertGreater(share, score.NEGLIGIBLE_SWAP_IN_FRACTION)
        self.assertLess(share, 0.031)
        self.assertAlmostEqual(share * 100, 2.98, places=2)

    def test_swap_out_alone_cannot_change_the_verdict(self):
        # K2-Horizon pushed 141 MiB out and pulled nothing back: housekeeping, not pressure.
        model = next(item for item in self.clean.models
                     if item.model_key == "k2-horizon-0.9b-q4_k_m")
        run = model.frozen(self.clean.frozen_threads)
        self.assertGreater(run.swap_out_gib, 0)
        self.assertEqual(run.swap_in_gib, 0.0)
        self.assertEqual(self._verdict("k2-horizon-0.9b-q4_k_m")[1],
                         score.FIT_VERDICT_FITS)

    def test_a_run_missing_swap_in_is_indeterminate_not_fitting(self):
        with tempfile.TemporaryDirectory() as tmp:
            row = _run_row()
            del row["swap_in_mib"]
            _write_artifact(tmp, [row])
            records = evidence.load_clean_baseline(Path(tmp), {})
        scores = score.score_models(records)
        self.assertEqual(scores[0].fit_verdict, score.FIT_VERDICT_INDETERMINATE)


@unittest.skipUnless(ARTIFACT.is_dir(), "clean-baseline artifact not present")
class ThreadComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.clean = evidence.load_clean_baseline_artifact(ROOT)
        cls.records, cls.scores, cls.groups, cls.findings = _store()

    def test_t4_beats_t8_on_every_model_measured(self):
        # Decode is the claim the artifact actually supports at every model. Prefill is
        # reported per model but is not asserted as a universal ordering: on this hardware the
        # prefill gap is a few percent on two of the three models, inside run-to-run noise.
        for model in self.clean.models:
            four, eight = model.frozen(4), model.frozen(8)
            self.assertIsNotNone(four, model.model_key)
            self.assertIsNotNone(eight, model.model_key)
            self.assertGreater(four.decode_tokens_per_second, eight.decode_tokens_per_second,
                               model.model_key)
            self.assertIsNotNone(four.prefill_tokens_per_second, model.model_key)
            self.assertIsNotNone(eight.prefill_tokens_per_second, model.model_key)

    def test_the_decode_advantage_is_within_the_measured_band(self):
        advantages = []
        for model in self.clean.models:
            four, eight = model.frozen(4), model.frozen(8)
            advantages.append(100 * (four.decode_tokens_per_second
                                     / eight.decode_tokens_per_second - 1))
        self.assertEqual([round(value) for value in sorted(advantages)], [28, 29, 33])
        self.assertLess(max(advantages), 40)

    def test_the_rendered_table_lists_t4_before_t8_with_a_positive_advantage(self):
        table = render._clean_threads_table(self.clean)
        body = re.search(r"<tbody>(.*?)</tbody>", table, re.S).group(1)
        rows = re.findall(r"<tr[^>]*>(.*?)</tr>", body, re.S)
        self.assertEqual(len(rows), 3)
        for row in rows:
            cells = re.findall(r'<td data-col="([^"]+)"[^>]*>(.*?)</td>', row, re.S)
            values = {name: re.sub(r"<[^>]+>", "", value).strip() for name, value in cells}
            self.assertGreater(float(values["decode4"]), float(values["decode8"]))
            self.assertTrue(values["decode-advantage"].startswith("+"))
            order = [name for name, _ in cells]
            self.assertLess(order.index("decode4"), order.index("decode8"))
            self.assertLess(order.index("prefill4"), order.index("prefill8"))


@unittest.skipUnless(ARTIFACT.is_dir(), "clean-baseline artifact not present")
class SectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.clean = evidence.load_clean_baseline_artifact(ROOT)
        cls.repeats = evidence.load_clean_repeats(ROOT)
        cls.records, cls.scores, cls.groups, cls.findings = _store()
        cls.markup = render.render_html(cls.scores, cls.groups, cls.findings, GENERATED_AT,
                                        cls.records, None, cls.clean)
        cls.section = re.search(r'<section id="clean-baseline">.*?</section>', cls.markup,
                                re.S).group(0)
        cls.with_repeats = render.render_html(cls.scores, cls.groups, cls.findings,
                                              GENERATED_AT, cls.records, None, cls.clean,
                                              cls.repeats)
        cls.repeat_section = re.search(r'<section id="clean-baseline">.*?</section>',
                                       cls.with_repeats, re.S).group(0)

    def test_the_section_carries_its_own_protocol_label(self):
        self.assertIn(GROUP, self.section)
        self.assertIn("Protocol clean-baseline-20261015", self.section)
        self.assertIn("comparable_group", self.section)
        self.assertNotIn("standard-100-v1</code> and <code>protocol</code> <code>standard",
                         self.section)

    def test_the_section_states_it_is_partial(self):
        self.assertIn("partial", self.section)
        self.assertIn("3 of 18", self.section)
        self.assertIn("installed models", self.section)

    def test_the_section_renders_the_three_fit_verdicts(self):
        fits = re.findall(r'data-verdict="fits"', self.section)
        no = re.findall(r'data-verdict="does not fit"', self.section)
        self.assertEqual(len(fits), 2)
        self.assertEqual(len(no), 1)
        self.assertIn("minicpm5-2b-q4_k_m", self.section)
        self.assertIn("swap-in 0.073 GiB exceeds 2% of peak RSS", self.section)

    def test_the_section_explains_why_standard100_cannot_state_a_verdict(self):
        self.assertIn("the Standard-100 artifacts record only peak swap used", self.section)
        self.assertIn("cannot state a verdict", self.section)
        self.assertIn("withheld", self.section)

    def test_the_section_states_the_settings_and_the_contention_caveat(self):
        self.assertIn("-ngl 0 -p 512 -n 128 -r 5 --delay 5", self.section)
        self.assertIn("81bc6b83f (11200)", self.section)
        self.assertIn("refuses to start unless", self.section)
        self.assertIn("3.3 GiB", self.section)
        self.assertIn("Brave held about 5.1 GiB", self.section)
        self.assertIn("2026-10-15T09:20:57+00:00", self.section)

    def test_the_section_states_the_thread_finding_and_the_contradiction(self):
        self.assertIn("-t 4</code> beats <code>-t 8", self.section)
        self.assertIn("contradicts the published figures", self.section)
        self.assertIn("15 W TDP", self.section)

    def test_the_section_names_the_marginal_verdict_and_its_threshold_proximity(self):
        # the one verdict in this artifact that a repeat could plausibly reverse: 2.98% against
        # a 2% limb. Naming it is what keeps the "does not fit" from reading as a stable fact.
        self.assertIn("Marginal", self.section)
        self.assertIn("minicpm5-2b-q4_k_m", self.section)
        self.assertIn("2.98% of peak RSS", self.section)
        self.assertEqual([key for key, _ in render._marginal_rows(self.clean)],
                         ["minicpm5-2b-q4_k_m"])

    def test_the_per_run_column_shows_each_thread_counts_own_verdict(self):
        # The same model gets different verdicts at -t 4 and -t 8, which is only explainable
        # by that row's own swap-in: this pins the coupling between swap-in and the verdict.
        table = render._clean_measurements_table(self.clean)
        body = re.search(r"<tbody>(.*?)</tbody>", table, re.S).group(1)
        rows = {}
        for attributes, row in re.findall(r"<tr([^>]*)>(.*?)</tr>", body, re.S):
            cells = dict(re.findall(r'<td data-col="([^"]+)"[^>]*>(.*?)</td>', row, re.S))
            model = re.search(r'data-model="([^"]+)"', attributes).group(1)
            threads = re.search(r'data-threads="(\d+)"', attributes).group(1)
            rows[(model, threads)] = cells["fits"]
        self.assertIn(render.FITS_YES, rows[("minicpm5-1b-q4_k_m", "4")])
        self.assertIn(render.FITS_YES, rows[("minicpm5-1b-q4_k_m", "8")])
        self.assertIn(render.FITS_YES, rows[("k2-horizon-0.9b-q4_k_m", "4")])
        self.assertIn(render.FITS_NO, rows[("minicpm5-2b-q4_k_m", "4")])
        self.assertIn(render.FITS_YES, rows[("minicpm5-2b-q4_k_m", "8")])

    def test_the_section_never_forms_a_composite_with_standard100(self):
        self.assertIn("never merged", self.section)
        lowered = self.section.lower()
        for phrase in ("combined score", "composite index", "blended index", "overall score"):
            if phrase in lowered:
                self.assertIn("no " + phrase, lowered)
            self.assertNotIn(f"<h3>{phrase}", lowered)

    def test_the_section_is_deterministic(self):
        again = render.render_html(self.scores, self.groups, self.findings, GENERATED_AT,
                                   self.records, None, self.clean)
        self.assertEqual(self.markup, again)

    def test_an_unavailable_artifact_states_not_supplied_rather_than_blank(self):
        markup = render.render_html(self.scores, self.groups, self.findings, GENERATED_AT,
                                    self.records, None, None)
        section = re.search(r'<section id="clean-baseline">.*?</section>', markup, re.S).group(0)
        self.assertIn("not supplied", section)
        self.assertIn("not measured", section)
        self.assertNotIn("clean-baseline-table", section)

    def test_missing_values_render_as_the_em_dash_never_zero(self):
        row = _run_row(available_min_mib=None, swap_out_mib=None)
        with tempfile.TemporaryDirectory() as tmp:
            _write_artifact(tmp, [row])
            clean = evidence.load_clean_baseline_artifact(Path(tmp))
        table = render._clean_measurements_table(clean)
        self.assertIn(render.MISSING, table)
        self.assertNotIn(">0.000<", table.split("Swap-out")[1][:400])


@unittest.skipUnless(ARTIFACT.is_dir(), "clean-baseline artifact not present")
class WithheldReasonTests(unittest.TestCase):
    """R49: "no record at all" and "recorded but withheld" must never share a reason."""

    @classmethod
    def setUpClass(cls):
        cls.records, cls.scores, cls.groups, cls.findings = _store()
        cls.markup = render.render_html(cls.scores, cls.groups, cls.findings, GENERATED_AT,
                                        cls.records)
        cls.table = re.search(r'<table id="resource-table">.*?</table>', cls.markup,
                              re.S).group(0)

    def _row(self, model_key):
        return re.search(r'<tr[^>]*data-model="' + re.escape(model_key) + r'"[^>]*>.*?</tr>',
                         self.table, re.S).group(0)

    def _fits(self, model_key):
        return re.search(r'<td data-col="fits"[^>]*>(.*?)</td>', self._row(model_key),
                         re.S).group(1)

    def _swap(self, model_key):
        return re.search(r'<td data-col="swap"[^>]*>(.*?)</td>', self._row(model_key),
                         re.S).group(1)

    def test_the_withheld_rows_and_the_missing_rows_render_different_reasons(self):
        withheld = self._fits("k2-horizon-0.9b-q4_k_m")
        missing = self._fits("minicpm5-2b-q8_0")
        self.assertNotEqual(_text(withheld), _text(missing))

    def test_the_withheld_reason_does_not_claim_there_is_no_measurement(self):
        # the row's own swap column proves a Standard-100 measurement exists, so a reason
        # saying none was recorded would contradict the same row.
        withheld = self._fits("k2-horizon-0.9b-q4_k_m")
        self.assertIn("comparable_group", withheld)
        self.assertNotIn("no Standard-100 resource measurement recorded", withheld)
        self.assertIn("1.57", self._swap("k2-horizon-0.9b-q4_k_m"))

    def test_the_missing_reason_does_not_borrow_the_conflict_cause(self):
        for model_key in ("minicpm5-2b-q8_0", "qwen_qwen3.5-4b-q4_k_m"):
            missing = self._fits(model_key)
            self.assertIn("no Standard-100 resource measurement recorded", missing)
            self.assertNotIn("comparable_group", missing)
            self.assertEqual(_text(self._swap(model_key)), render.MISSING)

    def test_both_keep_the_same_verdict_word(self):
        for model_key in ("k2-horizon-0.9b-q4_k_m", "minicpm5-2b-q8_0"):
            self.assertIn("not measured", self._fits(model_key))
            self.assertNotIn("indeterminate", self._fits(model_key))
            self.assertNotIn("does not fit", self._fits(model_key))

    def test_the_reason_is_shipped_in_the_csv_not_only_on_the_page(self):
        scores = {row.model_key: row for row in self.scores}
        self.assertIn("comparable_group", scores["k2-horizon-0.9b-q4_k_m"].fit_reason)
        self.assertIn("no Standard-100 resource measurement recorded",
                      scores["minicpm5-2b-q8_0"].fit_reason)

    def test_a_synthetic_conflict_and_a_synthetic_absence_differ(self):
        base = dict(model_label="A.gguf", model_file="A.gguf", model_path=None,
                    correct=None, n=None, num_choices=None, protocol="p",
                    protocol_version="v", source_path="s", source_mtime="t", installed=False)
        only_missing = score.score_models(
            [evidence.EvidenceRecord(model_key="a", axis="resource", metric="elapsed_seconds",
                                     value=1.0, unit="s", comparable_group="g1", **base)])
        both = score.score_models(
            [evidence.EvidenceRecord(model_key="a", axis="resource", metric="peak_rss_gib",
                                     value=1.0, unit="GiB", comparable_group="g1", **base),
             evidence.EvidenceRecord(model_key="a", axis="resource", metric="peak_rss_gib",
                                     value=2.0, unit="GiB", comparable_group="g2", **base)])
        self.assertEqual(only_missing[0].fit_verdict, score.FIT_VERDICT_NOT_MEASURED)
        self.assertEqual(both[0].fit_verdict, score.FIT_VERDICT_NOT_MEASURED)
        self.assertIn("no Standard-100 resource measurement", only_missing[0].fit_reason)
        self.assertIn("comparable_group", both[0].fit_reason)
        self.assertNotEqual(only_missing[0].fit_reason, both[0].fit_reason)


class ProvenanceMergeTests(unittest.TestCase):
    """R50: a subset re-run must not truncate provenance, nor bypass the change guard."""

    def _recorded(self, names):
        return {"models": [{"model_file": name, "model_path": "/tmp/none", "sha256": "a" * 64,
                            "size_bytes": 1, "size_gib": 0.0} for name in names]}

    def test_a_subset_rerun_preserves_the_other_models_provenance(self):
        existing = self._recorded(["A.gguf", "B.gguf", "C.gguf"])
        refreshed = [{"model_file": "B.gguf", "model_path": "/tmp/b", "sha256": "b" * 64,
                      "size_bytes": 2, "size_gib": 0.1}]
        merged = runner.merge_provenance(existing["models"], refreshed)
        self.assertEqual([item["model_file"] for item in merged],
                         ["A.gguf", "B.gguf", "C.gguf"])
        self.assertEqual([item["sha256"] for item in merged],
                         ["a" * 64, "b" * 64, "a" * 64])

    def test_a_changed_model_trips_the_guard_even_when_it_is_not_requested(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = Path(tmp) / "A.gguf"
            second = Path(tmp) / "B.gguf"
            first.write_bytes(b"aaa")
            second.write_bytes(b"bbb")
            recorded = {"models": [{"model_file": "A.gguf", "model_path": str(first),
                                    "sha256": runner.sha256_of(first)},
                                   {"model_file": "B.gguf", "model_path": str(second),
                                    "sha256": runner.sha256_of(second)}]}
            requested = [runner.model_entry(second)]
            runner.guard_unchanged(recorded, requested, False)  # unchanged: passes
            first.write_bytes(b"aaa-changed")
            with self.assertRaises(runner.RunError) as caught:
                runner.guard_unchanged(recorded, requested, False)
            self.assertIn("A.gguf", str(caught.exception))
            self.assertIn("not requested this time", str(caught.exception))
            runner.guard_unchanged(recorded, requested, True)  # --force is the escape hatch

    def test_an_unreadable_recorded_path_is_not_evidence_of_a_change(self):
        recorded = {"models": [{"model_file": "gone.gguf", "model_path": "/nonexistent/x.gguf",
                                "sha256": "a" * 64}]}
        runner.guard_unchanged(recorded, [], False)

    def test_a_subset_rerun_over_a_copy_of_the_real_artifact_keeps_all_three_models(self):
        with tempfile.TemporaryDirectory() as tmp:
            copied = Path(tmp) / "artifact"
            shutil.copytree(ARTIFACT, copied)
            before = json.loads((copied / "run.json").read_text(encoding="utf-8"))["models"]
            self.assertEqual(len(before), 3)
            names = _subset_resume(copied, "MiniCPM5-1B-Q4_K_M.gguf")
            self.assertEqual(names, ["K2-Horizon-0.9B-Q4_K_M.gguf", "MiniCPM5-1B-Q4_K_M.gguf",
                                     "MiniCPM5-2B-Q4_K_M.gguf"])
            runs = json.loads((copied / "measurements.json").read_text(encoding="utf-8"))["runs"]
            self.assertEqual(len(runs), 6)

    def test_a_no_op_resume_does_not_move_the_measured_at(self):
        with tempfile.TemporaryDirectory() as tmp:
            copied = Path(tmp) / "artifact"
            shutil.copytree(ARTIFACT, copied)
            before = json.loads((copied / "run.json").read_text(encoding="utf-8"))
            _subset_resume(copied, "MiniCPM5-1B-Q4_K_M.gguf")
            after = json.loads((copied / "run.json").read_text(encoding="utf-8"))
            self.assertEqual(after["measured_at"], before["measured_at"])


def _subset_resume(directory, model_file):
    """Re-run the committed runner for one model already recorded, against ``directory``."""
    fake = directory / "fake-llama-bench"
    fake.write_text("#!/bin/sh\necho '| llama | 1 GiB | 1 B | CPU | 4 | pp512 | 1.00 ± 0.1 |'\n"
                    "echo '| llama | 1 GiB | 1 B | CPU | 4 | tg128 | 1.00 ± 0.1 |'\n"
                    "echo 'build: fake (1)'\n", encoding="utf-8")
    fake.chmod(0o755)
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        result = runner.main(["--models", model_file, "--threads", "4", "--out", str(directory),
                              "--llama-bench", str(fake), "--available-min-gib", "0.1"])
    assert result == 0, f"runner exited {result}"
    payload = json.loads((directory / "run.json").read_text(encoding="utf-8"))
    return [item["model_file"] for item in payload["models"]]


class ForceAndMessageTests(unittest.TestCase):
    def test_force_never_destroys_a_recorded_measurement(self):
        existing = [_run_row(threads=4, decode_tokens_per_second=10.0)]
        failure = [{"model_file": "A-Q4_K_M.gguf", "threads": 4, "status": "error",
                    "error": "boom"}]
        merged = runner.merge_runs(existing, failure, True)
        self.assertEqual(merged[0]["status"], "ok")
        self.assertEqual(merged[0]["decode_tokens_per_second"], 10.0)

    def test_force_still_replaces_a_recorded_measurement_with_a_new_one(self):
        existing = [_run_row(threads=4, decode_tokens_per_second=10.0)]
        newer = [_run_row(threads=4, decode_tokens_per_second=20.0)]
        self.assertEqual(runner.merge_runs(existing, newer, True)[0][
            "decode_tokens_per_second"], 20.0)
        self.assertEqual(runner.merge_runs(existing, newer, False)[0][
            "decode_tokens_per_second"], 10.0)

    def test_a_failed_run_never_replaces_a_recorded_measurement_without_force(self):
        existing = [_run_row(threads=4, decode_tokens_per_second=10.0)]
        failure = [{"model_file": "A-Q4_K_M.gguf", "threads": 4, "status": "error"}]
        self.assertEqual(runner.merge_runs(existing, failure, False)[0]["status"], "ok")

    def test_the_contention_message_makes_no_claim_about_history(self):
        message = runner.check_contention(1.0, 999.0)
        self.assertIn("999.00 GiB contention floor", message)
        self.assertNotIn("all held", message)
        self.assertNotIn("clean baseline", message)
        self.assertNotIn(">= 999.0 GiB", message)

    def test_the_contention_message_says_the_reading_is_the_start_of_the_run(self):
        self.assertIn("before the run", runner.check_contention(1.0))


@unittest.skipUnless(ARTIFACT.is_dir(), "clean-baseline artifact not present")
class ThreadHeaderTests(unittest.TestCase):
    """R51: a printed number must name the thread count it was actually measured at."""

    def _artifact(self, threads, frozen):
        rows = []
        for value in threads:
            rows.append(_run_row(threads=value, decode_tokens_per_second=float(value),
                                 prefill_tokens_per_second=float(value) + 100))
        with tempfile.TemporaryDirectory() as tmp:
            _write_artifact(tmp, rows, frozen=frozen, threads=threads)
            return evidence.load_clean_baseline_artifact(Path(tmp))

    def test_the_headers_name_the_thread_counts_actually_measured(self):
        clean = self._artifact((2, 4, 8), 4)
        table = render._clean_threads_table(clean)
        headers = re.findall(r'<th scope="col">(.*?)</th>', table, re.S)
        self.assertIn("Decode -t 2 tok/s", headers)
        self.assertIn("Decode -t 4 tok/s", headers)
        self.assertNotIn("Decode -t 8 tok/s", headers)

    def test_the_figure_under_each_header_was_measured_at_that_count(self):
        clean = self._artifact((2, 4, 8), 4)
        table = render._clean_threads_table(clean)
        body = re.search(r"<tbody>(.*?)</tbody>", table, re.S).group(1)
        cells = dict(re.findall(r'<td data-col="([^"]+)"[^>]*>(.*?)</td>', body, re.S))
        self.assertEqual(cells["decode4"].strip(), "2.00")   # -t 2, the first column
        self.assertEqual(cells["decode8"].strip(), "4.00")   # -t 4, header says -t 4
        self.assertEqual(render.comparison_threads(clean), (2, 4))

    def test_the_finding_uses_the_same_thread_counts_as_the_table(self):
        clean = self._artifact((2, 4, 8), 4)
        finding = render._clean_threads_finding(clean)
        self.assertIn("-t 2</code> beats <code>-t 4", finding)
        self.assertNotIn("-t 8", finding)

    def test_a_three_count_artifact_no_longer_mislabels_the_rows(self):
        # the pre-fix behaviour printed the -t 2 rate under a literal "-t 4" header
        clean = self._artifact((2, 4), 4)
        headers = re.findall(r'<th scope="col">(.*?)</th>',
                             render._clean_threads_table(clean), re.S)
        self.assertIn("Decode -t 2 tok/s", headers)


@unittest.skipUnless(ARTIFACT.is_dir(), "clean-baseline artifact not present")
class RepeatRunTests(unittest.TestCase):
    """R52: a quantity two runs disagree about is shown as both runs, not hedged in prose."""

    @classmethod
    def setUpClass(cls):
        cls.clean = evidence.load_clean_baseline_artifact(ROOT)
        cls.repeats = evidence.load_clean_repeats(ROOT)
        cls.records, cls.scores, cls.groups, cls.findings = _store()
        cls.markup = render.render_html(cls.scores, cls.groups, cls.findings, GENERATED_AT,
                                        cls.records, None, cls.clean, cls.repeats)
        cls.section = re.search(r'<section id="clean-baseline">.*?</section>', cls.markup,
                                re.S).group(0)

    def test_the_repeat_artifact_is_discovered_and_labelled(self):
        self.assertEqual([item.label for item in self.repeats], ["repeat-20261016"])
        self.assertEqual(len(self.repeats[0].models), 3)

    def test_the_repeat_is_not_ingested_into_the_evidence_store(self):
        # it is a second run of the same group; ingesting it would leave _sole_record picking
        # positionally, so it is rendered beside the primary record instead.
        self.assertEqual([record.source_path for record in self.records
                          if "repeat-" in record.source_path], [])
        self.assertEqual(len(self.records), 231)

    def test_both_runs_figures_are_rendered_for_the_disagreeing_model(self):
        self.assertIn("Two runs of the same committed runner disagree", self.section)
        self.assertIn("2.98%", self.section)
        self.assertIn("0.16%", self.section)
        self.assertIn("0.073 GiB", self.section)
        self.assertIn("not settled", self.section)
        self.assertIn(render.FITS_NO, self.section)
        self.assertIn(render.FITS_YES, self.section)

    def test_the_repeat_table_shows_every_run_of_the_frozen_profile(self):
        table = re.search(r'<table id="clean-repeat-table">.*?</table>', self.section, re.S)
        self.assertIsNotNone(table)
        body = re.search(r"<tbody>(.*?)</tbody>", table.group(0), re.S).group(1)
        rows = re.findall(r"<tr([^>]*)>", body)
        self.assertEqual(len(rows), 6)
        self.assertIn('data-run="clean-baseline-20261015"', table.group(0))
        self.assertIn('data-run="repeat-20261016"', table.group(0))

    def test_the_fit_table_marks_which_model_the_repeat_disagrees_about(self):
        table = re.search(r'<table id="clean-fit-table">.*?</table>', self.section, re.S).group(0)
        body = re.search(r"<tbody>(.*?)</tbody>", table, re.S).group(1)
        rows = {re.search(r'data-model="([^"]+)"', attrs).group(1):
                re.search(r'data-repeats-agree="([^"]+)"', attrs)
                for attrs in re.findall(r"<tr([^>]*)>", body)}
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows["minicpm5-2b-q4_k_m"].group(1), "no")
        self.assertEqual(rows["minicpm5-1b-q4_k_m"].group(1), "yes")
        self.assertEqual(rows["k2-horizon-0.9b-q4_k_m"].group(1), "yes")

    def test_the_caveat_names_the_observed_repeat_instead_of_speculating(self):
        self.assertNotIn("could plausibly", self.section)
        self.assertIn("repeat-20261016", self.section)

    def test_the_repeat_source_path_is_stated_so_a_reader_can_find_it(self):
        self.assertIn("clean-baseline-20261015/repeat-20261016/measurements.json", self.section)

    def test_the_repeated_page_is_deterministic(self):
        again = render.render_html(self.scores, self.groups, self.findings, GENERATED_AT,
                                   self.records, None, self.clean, self.repeats)
        self.assertEqual(self.markup, again)

    def test_without_repeats_the_section_still_hedges_honestly(self):
        markup = render.render_html(self.scores, self.groups, self.findings, GENERATED_AT,
                                    self.records, None, self.clean, ())
        self.assertIn("has not been repeated", markup)
        self.assertNotIn("Two runs of the same committed runner disagree", markup)


class SpeedSourceShapeTests(unittest.TestCase):
    """R53: a registered source must not be drawn or labelled as "source unknown"."""

    def test_the_second_protocol_has_its_own_shape_and_legend_entry(self):
        shape = render._pareto_shape(evidence.SPEED_SOURCE_CLEAN_BASELINE)
        self.assertNotEqual(shape, "square")
        self.assertEqual(shape, "triangle")
        legend = "".join(render._pareto_legend(66, 26, 800))
        self.assertIn(f"{evidence.SPEED_SOURCE_CLEAN_BASELINE} (triangle)", legend)
        self.assertEqual(legend.count("source unknown"), 1)

    def test_the_registered_sources_are_all_distinct(self):
        shapes = [render._pareto_shape(source) for source in
                  (evidence.SPEED_SOURCE_LLAMA_BENCH, evidence.SPEED_SOURCE_IN_RUN,
                   evidence.SPEED_SOURCE_CLEAN_BASELINE)]
        self.assertEqual(len(set(shapes)), 3)
        self.assertEqual(render._pareto_shape("something else entirely"), "square")

    @unittest.skipUnless(ARTIFACT.is_dir(), "clean-baseline artifact not present")
    def test_a_point_from_the_second_protocol_is_labelled_not_source_unknown(self):
        records, scores, _, _ = _store()
        key = next(item.model_key for item in scores if item.quality_index is not None)
        extra = evidence.EvidenceRecord(
            model_key=key, model_label="A.gguf", model_file="A.gguf", model_path=None,
            axis="speed", metric="decode_tokens_per_second", value=42.0, unit="tokens/s",
            correct=None, n=None, num_choices=None, protocol=evidence.CLEAN_BASELINE,
            protocol_version=GROUP, comparable_group="only-one-group-here",
            source_path="s", source_mtime="t", installed=False,
            notes=evidence.SPEED_SOURCE_CLEAN_BASELINE)
        only = [item for item in records
                if not (item.model_key == key and item.metric == "decode_tokens_per_second")]
        svg = render.pareto_svg(score.score_models(only + [extra]))
        self.assertIn('data-source="llama-bench clean-baseline"', svg)
        self.assertIn('data-shape="triangle"', svg)
        self.assertIn("source llama-bench clean-baseline", svg)
        markers = [line for line in svg.splitlines() if 'data-model="' + key + '"' in line]
        self.assertEqual(len(markers), 1)
        self.assertNotIn("source unknown", markers[0])


@unittest.skipUnless(ARTIFACT.is_dir(), "clean-baseline artifact not present")
class ThreadFindingWordingTests(unittest.TestCase):
    def test_the_finding_falls_back_to_n_of_m_when_one_model_disagrees(self):
        rows = [_run_row(model_file="A.gguf", threads=4, decode_tokens_per_second=10.0),
                _run_row(model_file="A.gguf", threads=8, decode_tokens_per_second=5.0),
                _run_row(model_file="B.gguf", threads=4, decode_tokens_per_second=5.0),
                _run_row(model_file="B.gguf", threads=8, decode_tokens_per_second=10.0)]
        with tempfile.TemporaryDirectory() as tmp:
            _write_artifact(tmp, rows)
            clean = evidence.load_clean_baseline_artifact(Path(tmp))
        finding = render._clean_threads_finding(clean)
        self.assertIn("1 of 2 models", finding)
        self.assertNotIn("on every model", finding)

    def test_the_finding_says_every_model_only_when_every_model_agrees(self):
        rows = [_run_row(model_file="A.gguf", threads=4, decode_tokens_per_second=10.0),
                _run_row(model_file="A.gguf", threads=8, decode_tokens_per_second=5.0)]
        with tempfile.TemporaryDirectory() as tmp:
            _write_artifact(tmp, rows)
            clean = evidence.load_clean_baseline_artifact(Path(tmp))
        self.assertIn("on every model", render._clean_threads_finding(clean))


if __name__ == "__main__":
    unittest.main()
