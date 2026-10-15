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

    def test_wrong_category_distribution_is_not_scored(self):
        # R46: 100 tasks with the wrong category mix must fail the distribution guard, not
        # only the task-count guard. 100 all-EvalPlus tasks are not a Standard-100 run.
        tasks = [_task("evalplus", True)] * 100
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

    def test_peak_swap_used_gib_is_a_resource_record_read_from_resource_metrics(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _write_summary(tmp, "m.gguf", _complete_tasks(),
                                  resource_metrics={"peak_swap_used_gib": 2.454002})
            records = evidence.load_standard100(path, {})
        swap = next(r for r in records if r.metric == "peak_swap_used_gib")
        self.assertEqual(swap.axis, "resource")
        self.assertEqual(swap.unit, "GiB")
        self.assertEqual(swap.value, 2.454002)

    def test_peak_swap_used_gib_is_absent_when_the_key_is_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _write_summary(tmp, "m.gguf", _complete_tasks(),
                                  resource_metrics={"wall_seconds": 10.0})
            records = evidence.load_standard100(path, {})
        self.assertFalse(any(r.metric == "peak_swap_used_gib" for r in records))
        # key present -> record, key absent -> no record (R10): the fixture measures only
        # elapsed_seconds, so no rss or swap record appears even though resource_metrics exists
        metrics = {r.metric for r in records if r.axis == "resource"}
        self.assertEqual(metrics, {"elapsed_seconds"})

    def test_swap_in_and_available_ram_are_resource_records_when_present(self):
        # R48: the corrected fit criterion reads these two keys when a run provides them
        with tempfile.TemporaryDirectory() as tmp:
            path = _write_summary(tmp, "m.gguf", _complete_tasks(),
                                  swap_in_gib=0.0013, available_ram_gib=3.9)
            records = evidence.load_standard100(path, {})
        swap_in = next(r for r in records if r.metric == "swap_in_gib")
        available = next(r for r in records if r.metric == "available_ram_gib")
        self.assertEqual(swap_in.axis, "resource")
        self.assertEqual(swap_in.value, 0.0013)
        self.assertEqual(available.axis, "resource")
        self.assertEqual(available.value, 3.9)

    def test_new_telemetry_is_absent_when_the_keys_are_missing(self):
        # legacy artifacts lack both keys: no record, so the verdict stays indeterminate
        with tempfile.TemporaryDirectory() as tmp:
            path = _write_summary(tmp, "m.gguf", _complete_tasks(), peak_rss_gib=3.5)
            records = evidence.load_standard100(path, {})
        metrics = {r.metric for r in records if r.axis == "resource"}
        self.assertNotIn("swap_in_gib", metrics)
        self.assertNotIn("available_ram_gib", metrics)

    def test_up_to_five_resource_records_are_never_singular(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _write_summary(tmp, "m.gguf", _complete_tasks(), elapsed_seconds=100.0,
                                  peak_rss_gib=3.5, swap_in_gib=0.0013, available_ram_gib=3.9,
                                  resource_metrics={"peak_swap_used_gib": 1.5})
            records = evidence.load_standard100(path, {})
        metrics = {r.metric for r in records if r.axis == "resource"}
        self.assertEqual(metrics, {"peak_rss_gib", "elapsed_seconds", "peak_swap_used_gib",
                                   "swap_in_gib", "available_ram_gib"})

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


_STANDARD100_DIR = ("results", "standard-100-v1", "all-models-20261005")
_QUICK_SCREEN_DIR = ("results", "external-four-suite", "quick-screen-20261004")
_APP_BATCH_DIR = ("results", "local-app-benchmark-python-batch-20261006T045250")

_APP_LOOP_STOPS = {
    "huggingfacetb_smollm3-3b-iq4_xs": 4,
    "k2-horizon-0.9b-q4_k_m": 4,
    "microsoft_phi-4-mini-instruct-q4_k_m": 2,
    "minicpm5-1b-q4_k_m": 4,
    "minicpm5-2b-q4_k_m": 3,
    "ministral-3-3b-reasoning-2512-q4_k_m": 2,
    "nanbeige4.2-3b-q4_k_m": 0,
    "neohorse-1-4b.q4_k_m": 0,
    "qwen3.8-2b-q4_k_m": 5,
    "qwen_qwen3.5-0.8b-q4_k_m": 3,
    "qwen_qwen3.5-2b-q4_k_m": 1,
    "spark-x2.5-1.7b.gguf-q4_k_m": 5,
    "toolcall-2b-q4_k_m": 5,
}


def _telemetry_tasks(decode, prefill):
    return [dict(item, generation_tokens_per_second=decode, prompt_tokens_per_second=prefill)
            for item in _complete_tasks()]


def _standard100_tasks(parseable):
    """100 canonical tasks; the first `parseable` answer, the rest do not.

    Unparseable tasks are left unscored (``correct=None``), which is exactly what makes the
    scored subset smaller than the task list.
    """
    result = []
    for index, item in enumerate(_complete_tasks()):
        if index < parseable:
            result.append(dict(item, parsed_answer="ok", failure_type=None))
        else:
            result.append(dict(item, correct=None, parsed_answer=None,
                               failure_type="unparseable_answer"))
    return result


def _write_standard100(root, runs):
    directory = Path(root).joinpath(*_STANDARD100_DIR)
    summaries = []
    for alias, model_file, tasks in runs:
        summaries.append(_summary(alias, tasks))
        model_dir = directory / alias
        model_dir.mkdir(parents=True, exist_ok=True)
        (model_dir / "model.json").write_text(json.dumps({"model_file": model_file}))
    (directory / "summary.json").write_text(json.dumps(
        {"benchmark": "standard-100-v1", "manifest_digest": "deadbeefcafe", "smoke": False,
         "model_summaries": summaries}))
    return directory


def _write_llama_bench(root, run_name, model_file, prefill, decode):
    directory = Path(root).joinpath(*_QUICK_SCREEN_DIR) / run_name / "llama-bench"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "llama-bench.csv"
    path.write_text("\n".join([
        f"$ llama-bench -m /cache/{model_file} -r 3 -o csv",
        "build_commit,model_filename,n_prompt,n_gen,avg_ts",
        f"abc123,/cache/{model_file},512,0,{prefill}",
        f"abc123,/cache/{model_file},0,128,{decode}",
    ]) + "\n")
    return path


def _write_batch(root, models, runs):
    directory = Path(root).joinpath(*_APP_BATCH_DIR)
    directory.mkdir(parents=True, exist_ok=True)
    payload = {
        "status": "completed",
        "counts": {"loop-stopped": sum(status == "loop-stopped" for _, status, _ in runs),
                   "completed": sum(status == "completed" for _, status, _ in runs)},
        "models": [{"path": f"/cache/{name}", "label": name} for name in models],
        "runs": [{"model": f"/cache/{name}", "model_id": evidence.model_key_from_file(name),
                  "status": status, "html_status": html} for name, status, html in runs],
    }
    (directory / "batch-summary.json").write_text(json.dumps(payload))
    return directory


def _app_batch_runs(stops, html_status="partial-html-copy"):
    runs = []
    for name in sorted(stops):
        for index in range(5):
            stopped = index < stops[name]
            runs.append((f"{name}.gguf", "loop-stopped" if stopped else "completed",
                         html_status if stopped else "complete-html-copy"))
    return runs


class SpeedLoaderTests(unittest.TestCase):
    def test_llama_bench_takes_precedence_and_is_labelled(self):
        model_file = "K2-Horizon-0.9B-Q4_K_M.gguf"
        with tempfile.TemporaryDirectory() as tmp:
            _write_llama_bench(tmp, "k2-horizon-0.9b-gguf-k2-horizon-0.9b-q4_k_m",
                              model_file, 97.33, 24.38)
            _write_standard100(tmp, [("k2-alias", model_file, _telemetry_tasks(7.0, 28.0))])
            records = evidence.load_speed(tmp, {})
        decode = [r for r in records if r.metric == "decode_tokens_per_second"]
        self.assertEqual(len(decode), 1)
        self.assertEqual(decode[0].model_key, "k2-horizon-0.9b-q4_k_m")
        self.assertEqual(decode[0].value, 24.38)
        self.assertEqual(decode[0].notes, evidence.SPEED_SOURCE_LLAMA_BENCH)
        self.assertEqual(decode[0].comparable_group, "llama-bench-20261004")
        self.assertEqual(next(r for r in records if r.metric == "prefill_tokens_per_second").value,
                         97.33)
        self.assertNotIn(evidence.SPEED_SOURCE_IN_RUN, {r.notes for r in records})

    def test_in_run_rate_used_when_llama_bench_absent_and_labelled(self):
        model_file = "K2-Horizon-0.9B-Q4_K_M.gguf"
        with tempfile.TemporaryDirectory() as tmp:
            _write_standard100(tmp, [("k2-alias", model_file, _telemetry_tasks(7.0, 28.0))])
            records = evidence.load_speed(tmp, {})
        self.assertTrue(records)
        self.assertEqual({r.model_key for r in records}, {"k2-horizon-0.9b-q4_k_m"})
        self.assertEqual({r.metric for r in records},
                         {"decode_tokens_per_second", "prefill_tokens_per_second"})
        for record in records:
            self.assertEqual(record.notes, evidence.SPEED_SOURCE_IN_RUN)
            self.assertEqual(record.unit, "tokens/s")
            self.assertEqual(record.comparable_group, "standard-100-v1")
        self.assertEqual(next(r for r in records
                              if r.metric == "decode_tokens_per_second").value, 7.0)
        self.assertEqual(next(r for r in records
                              if r.metric == "prefill_tokens_per_second").value, 28.0)

    def test_model_missing_from_llama_bench_is_not_dropped(self):
        bench_file = "K2-Horizon-0.9B-Q4_K_M.gguf"
        quiet_file = "Ministral-3-3B-Reasoning-2512-Q4_K_M.gguf"
        with tempfile.TemporaryDirectory() as tmp:
            _write_llama_bench(tmp, "k2-bench", bench_file, 97.0, 24.0)
            _write_standard100(tmp, [("plain", quiet_file, _complete_tasks())])
            speeds = evidence.load_speed(tmp, {})
            store = evidence.build_evidence_store(tmp, {})
        quiet_key = evidence.model_key_from_file(quiet_file)
        self.assertEqual({r.model_key for r in speeds}, {"k2-horizon-0.9b-q4_k_m"})
        self.assertNotIn(quiet_key, {r.model_key for r in speeds})
        self.assertIn(quiet_key, {r.model_key for r in store})
        self.assertTrue(all(r.axis != "speed" for r in store if r.model_key == quiet_key))


class ReliabilityLoaderTests(unittest.TestCase):
    def test_loop_stop_counts_come_from_the_batch_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            models = [f"{name}.gguf" for name in _APP_LOOP_STOPS]
            _write_batch(tmp, models, _app_batch_runs(_APP_LOOP_STOPS))
            records = evidence.load_reliability(tmp, {})
        counts = [r for r in records if r.metric == "loop_stop_counts"]
        self.assertEqual(len(counts), 13)
        self.assertEqual(sum(r.value for r in counts), 38)
        self.assertEqual(sum(r.n for r in counts), 65)
        notes = {r.model_key: r.notes for r in counts}
        self.assertEqual(notes["qwen3.8-2b-q4_k_m"], "5 of 5")
        self.assertEqual(notes["nanbeige4.2-3b-q4_k_m"], "0 of 5")
        self.assertEqual(notes["minicpm5-2b-q4_k_m"], "3 of 5")

    def test_rate_is_reported_as_a_fraction_not_a_percentage(self):
        with tempfile.TemporaryDirectory() as tmp:
            _write_batch(tmp, ["m.gguf"], _app_batch_runs({"m": 2}))
            records = evidence.load_reliability(tmp, {})
        rate = next(r for r in records if r.metric == "loop_stop_rate")
        self.assertEqual(rate.unit, "fraction")
        self.assertEqual(rate.value, 0.4)
        self.assertNotEqual(rate.value, 40.0)
        counts = next(r for r in records if r.metric == "loop_stop_counts")
        self.assertEqual(counts.notes, "2 of 5")
        self.assertIsNone(counts.correct)   # 'correct' is only meaningful on quality axes

    def test_zero_runs_does_not_raise(self):
        with tempfile.TemporaryDirectory() as tmp:
            _write_batch(tmp, ["lonely.gguf"], [])
            records = evidence.load_reliability(tmp, {})
        rate = next(r for r in records if r.metric == "loop_stop_rate")
        self.assertIsNone(rate.value)
        self.assertEqual(rate.n, 0)
        counts = next(r for r in records if r.metric == "loop_stop_counts")
        self.assertIsNone(counts.value)
        self.assertEqual(counts.notes, "0 of 0")

    def test_app_html_complete_rate_is_a_completion_not_a_failure_rate(self):
        with tempfile.TemporaryDirectory() as tmp:
            _write_batch(tmp, ["m.gguf"], [
                ("m.gguf", "completed", "complete-html-copy"),
                ("m.gguf", "completed", "complete-html-copy"),
                ("m.gguf", "loop-stopped", "partial-html-copy"),
                ("m.gguf", "loop-stopped", "partial-html-copy"),
                ("m.gguf", "loop-stopped", "not-html"),
            ])
            records = evidence.load_reliability(tmp, {})
        record = next(r for r in records if r.metric == "app_html_complete_rate")
        self.assertEqual(record.unit, "fraction")
        self.assertEqual(record.value, 0.4)          # 2 complete of 5, not 3 non-compliant
        self.assertNotEqual(record.value, 0.6)
        self.assertEqual(record.protocol, "app-generation")
        self.assertFalse(any(r.metric == "format_noncompliance_rate" for r in records))

    def test_format_compliance_counts_parseable_tasks_over_all_hundred(self):
        model_file = "Jamba-Reasoning-3B-Q4_K_M.gguf"
        with tempfile.TemporaryDirectory() as tmp:
            directory = _write_standard100(tmp, [("jamba", model_file,
                                                  _standard100_tasks(8))])
            records = evidence.load_reliability(tmp, {})
            quality = evidence.load_standard100(directory, {})
        record = next(r for r in records if r.metric == "format_compliance")
        self.assertEqual(record.axis, "reliability")
        self.assertEqual(record.protocol, "standard-100-v1")
        self.assertEqual(record.comparable_group, "standard-100-v1")
        self.assertEqual(record.unit, "fraction")
        self.assertEqual(record.value, 0.08)
        self.assertEqual(record.n, 100)
        self.assertEqual(record.notes, "unparseable_answer=92")
        overall = next(r for r in quality if r.metric == "quality_index_overall")
        self.assertEqual(overall.n, 8)   # the scored subset is 8, NOT the 100-task basis

    def test_failure_type_counts_are_sorted_and_joined(self):
        tasks = _standard100_tasks(8)
        for index in (90, 91, 92, 93):
            tasks[index] = dict(tasks[index], failure_type="generation_error")
        with tempfile.TemporaryDirectory() as tmp:
            _write_standard100(tmp, [("jamba", "Jamba.gguf", tasks)])
            records = evidence.load_reliability(tmp, {})
        record = next(r for r in records if r.metric == "format_compliance")
        self.assertEqual(record.notes, "generation_error=4, unparseable_answer=88")
        self.assertEqual(record.value, 0.08)

    def test_format_compliance_and_app_html_complete_rate_are_distinct(self):
        model_file = "K2-Horizon-0.9B-Q4_K_M.gguf"
        with tempfile.TemporaryDirectory() as tmp:
            _write_standard100(tmp, [("k2", model_file, _standard100_tasks(8))])
            _write_batch(tmp, [model_file], [(model_file, "completed", "complete-html-copy"),
                                             (model_file, "loop-stopped", "not-html")])
            records = evidence.load_reliability(tmp, {})
        by_metric = {r.metric: r for r in records}
        compliance = by_metric["format_compliance"]
        complete = by_metric["app_html_complete_rate"]
        self.assertEqual(compliance.model_key, "k2-horizon-0.9b-q4_k_m")
        self.assertEqual(complete.model_key, "k2-horizon-0.9b-q4_k_m")
        self.assertEqual(compliance.protocol, "standard-100-v1")
        self.assertEqual(complete.protocol, "app-generation")
        self.assertEqual(compliance.value, 0.08)
        self.assertEqual(complete.value, 0.5)
        self.assertNotEqual(compliance.metric, complete.metric)
        self.assertNotEqual(compliance.protocol, complete.protocol)

    def test_app_batch_and_standard100_join_on_model_path_not_id(self):
        alias = "k2-horizon-0.9b-gguf-k2-horizon-0.9b-q4_k_m"
        model_file = "K2-Horizon-0.9B-Q4_K_M.gguf"
        with tempfile.TemporaryDirectory() as tmp:
            directory = _write_standard100(tmp, [(alias, model_file, _complete_tasks())])
            _write_batch(tmp, [model_file], [(model_file, "loop-stopped", "partial-html-copy")])
            quality = evidence.load_standard100(directory, {})
            reliability = evidence.load_reliability(tmp, {})
        standard_key = quality[0].model_key
        batch_key = reliability[0].model_key
        self.assertEqual(standard_key, "k2-horizon-0.9b-q4_k_m")
        self.assertEqual(batch_key, "k2-horizon-0.9b-q4_k_m")
        self.assertEqual(standard_key, batch_key)
        self.assertNotEqual(standard_key, evidence.model_key_from_file(alias))


class EvidenceStoreTests(unittest.TestCase):
    def test_store_is_sorted_by_model_axis_metric_and_deterministic(self):
        with tempfile.TemporaryDirectory() as tmp:
            _write_standard100(tmp, [("k2-alias", "K2-Horizon-0.9B-Q4_K_M.gguf",
                                      _telemetry_tasks(7.0, 28.0))])
            _write_llama_bench(tmp, "k2-bench", "K2-Horizon-0.9B-Q4_K_M.gguf", 97.0, 24.0)
            _write_batch(tmp, ["K2-Horizon-0.9B-Q4_K_M.gguf"],
                         [("K2-Horizon-0.9B-Q4_K_M.gguf", "loop-stopped", "partial-html-copy")])
            first = evidence.build_evidence_store(tmp, {})
            second = evidence.build_evidence_store(tmp, {})
        keys = [(r.model_key, r.axis, r.metric) for r in first]
        self.assertEqual(keys, sorted(keys))
        self.assertEqual(first, second)
        self.assertTrue(any(r.axis == "reliability" for r in first))
        self.assertTrue(any(r.axis == "speed" for r in first))
        self.assertTrue(any(r.axis == "quality" for r in first))
        self.assertTrue(any(r.axis == "resource" for r in first))

    def test_model_absent_from_the_batch_keeps_its_other_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            _write_standard100(tmp, [("jamba", "jamba-reasoning-3b-Q4_K_M.gguf",
                                      _telemetry_tasks(5.0, 20.0))])
            _write_batch(tmp, ["K2-Horizon-0.9B-Q4_K_M.gguf"],
                         [("K2-Horizon-0.9B-Q4_K_M.gguf", "completed", "complete-html-copy")])
            store = evidence.build_evidence_store(tmp, {})
        app_records = {r.model_key for r in store
                       if r.axis == "reliability" and r.protocol == "app-generation"}
        self.assertEqual(app_records, {"k2-horizon-0.9b-q4_k_m"})
        jamba = [r for r in store if r.model_key == "jamba-reasoning-3b-q4_k_m"]
        self.assertTrue(jamba)
        self.assertTrue(all(r.protocol != "app-generation" for r in jamba))
        self.assertEqual({r.metric for r in jamba if r.axis == "reliability"},
                         {"format_compliance"})


class TruncationLoaderTests(unittest.TestCase):
    """R44: the inferred truncation share is derived from the run's own settings."""

    _SETTINGS = {"output_token_caps": {"evalplus": 1200, "gsm8k": 384, "arc_challenge": 384,
                                       "hellaswag": 384, "practical": 384},
                 "task_timeout_seconds": 180}

    def _write_run(self, tmp, tasks):
        directory = Path(tmp).joinpath(*_STANDARD100_DIR)
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "summary.json").write_text(json.dumps({
            "benchmark": "standard-100-v1", "smoke": False, "settings": self._SETTINGS,
            "model_summaries": [_summary("m.gguf", tasks)]}))
        return directory

    def test_truncation_is_inferred_from_the_cap_and_the_timeout(self):
        tasks = _complete_tasks()
        tasks[0] = dict(tasks[0], completion_tokens=384)      # arc_challenge == cap
        tasks[70] = dict(tasks[70], completion_tokens=1200)   # evalplus == cap
        tasks[40] = dict(tasks[40], elapsed_seconds=200.0)    # gsm8k reached the 180s timeout
        tasks[41] = dict(tasks[41], elapsed_seconds=12.0)     # an ordinary task is not counted
        with tempfile.TemporaryDirectory() as tmp:
            self._write_run(tmp, tasks)
            stats = evidence.load_truncation(tmp)
        stat = stats["m"]
        self.assertEqual(stat.rate, 0.03)
        self.assertEqual(stat.n, 100)
        self.assertIn("inferred", stat.notes)
        self.assertIn("180s task timeout", stat.notes)
        self.assertIn("summary.json", stat.notes)

    def test_missing_truncation_artifacts_yield_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(evidence.load_truncation(tmp), {})

    def test_truncation_does_not_enter_the_evidence_store(self):
        # R44/R43: the derived share must not inflate the provenance record count
        tasks = _complete_tasks()
        tasks[0] = dict(tasks[0], completion_tokens=384)
        with tempfile.TemporaryDirectory() as tmp:
            self._write_run(tmp, tasks)
            store = evidence.build_evidence_store(tmp, {})
        self.assertFalse(any(r.metric == "truncation_rate" for r in store))


def _write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload))
    return path


class HistoricalGroupTests(unittest.TestCase):
    """R45: spec 13's label-only systems and spec 12.3's separate coding protocol."""

    def _fixture(self, tmp):
        results = Path(tmp) / "results"
        _write_json(results / "v11" / "leaderboard.json", {
            "leaderboard": [{"model": "Qwen3.5-2B", "quant": "Q4_K_M",
                             "overall_laptop_score": 78.59}]})
        _write_json(results / "phase9-consolidated.json", {
            "models": [{"model": "K2-Horizon-0.9B", "quant": "Q4_K_M",
                        "overall_laptop_score": 57.05}]})
        model_dir = (results / "external-four-suite" / "evalplus-164-all-models"
                     / "some-model-gguf-some-model-q4_k_m")
        _write_json(model_dir / "model.json", {"model_file": "Some-Model-Q4_K_M.gguf"})
        _write_json(model_dir / "evalplus" / "generated" / "humaneval"
                    / "some-model_openai_temp_0.0.subset_eval_results.json",
                    {"task_count": 164, "base_passed": 70, "plus_passed": 63})
        return results

    def test_all_three_label_only_groups_are_loaded(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._fixture(tmp)
            groups = evidence.load_historical(tmp)
        labels = [group.label for group in groups]
        self.assertEqual(len(groups), 3)
        self.assertTrue(any("v1.1" in label for label in labels))
        self.assertTrue(any("Phase 9" in label for label in labels))
        self.assertTrue(any("EvalPlus-164" in label for label in labels))

    def test_each_group_keeps_its_own_protocol_and_disagreement(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._fixture(tmp)
            groups = {group.label: group for group in evidence.load_historical(tmp)}
        for group in groups.values():
            self.assertTrue(group.protocol)
            self.assertIn("Standard-100", group.disagreement)
        v11 = next(group for group in groups.values() if "v1.1" in group.label)
        self.assertEqual(v11.entries, (("Qwen3.5-2B (Q4_K_M)", 78.59),))
        coding = next(group for group in groups.values() if "EvalPlus-164" in group.label)
        self.assertEqual(coding.entries, (("Some-Model-Q4_K_M.gguf", 38.41),))

    def test_absent_artifacts_yield_no_groups(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(evidence.load_historical(tmp), [])


if __name__ == "__main__":
    unittest.main()
