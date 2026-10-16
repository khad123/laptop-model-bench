import contextlib
import io
import json
import os
import tempfile
import threading
import sys
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parents[1]))
import external_benchmark_runner as external
from model_exclusions import excluded_model_reason
from scripts.standard100 import data, manifest, scoring, report, runner, worker
from scripts.standard100.evalplus_sandbox import _candidate_source


class ManifestTests(unittest.TestCase):
    def test_manifest_has_fixed_distribution_unique_ids_and_digest(self):
        value = json.loads((Path(__file__).parents[2] / "tasks/standard-100-v1/manifest.json").read_text())
        manifest.validate_manifest(value)
        self.assertEqual(value["task_counts"], {"evalplus": 30, "gsm8k": 25, "arc_challenge": 20, "hellaswag": 15, "practical": 10})
        self.assertEqual(len({task["id"] for task in value["tasks"]}), 100)
        self.assertEqual(value["manifest_sha256"], manifest.manifest_digest(value))

    def test_stable_hash_selection_is_order_independent(self):
        ids = ["x", "y", "z", "a"]
        self.assertEqual(manifest.select_stable_ids(ids, 2, 42, "standard-100-v1"), manifest.select_stable_ids(list(reversed(ids)), 2, 42, "standard-100-v1"))

    def test_frozen_payloads_match_the_manifest_and_make_prompts(self):
        root = Path(__file__).parents[2] / "tasks/standard-100-v1"
        value = manifest.load_manifest(root / "manifest.json")
        tasks = data.materialize_tasks(value, root / "items.jsonl")
        self.assertEqual(len(tasks), 100)
        self.assertTrue(all(task.get("prompt") for task in tasks))
        gsm = next(task for task in tasks if task["category"] == "gsm8k")
        self.assertIn("#### 42", gsm["prompt"])
        coding = next(task for task in tasks if task["category"] == "evalplus")
        self.assertIn("Return only Python code", coding["prompt"])

    def test_cache_discovery_filters_excluded_models_and_projectors(self):
        eligible = [
            "HuggingFaceTB_SmolLM3-3B-IQ4_XS.gguf", "K2-Horizon-0.9B-Q4_K_M.gguf",
            "microsoft_Phi-4-mini-instruct-Q4_K_M.gguf",
            "MiniCPM5-1B-Q4_K_M.gguf", "MiniCPM5-2B-Q4_K_M.gguf", "Qwen3.8-2B-Q4_K_M.gguf",
            "Qwen_Qwen3.5-0.8B-Q4_K_M.gguf", "Qwen_Qwen3.5-2B-Q4_K_M.gguf",
            "Spark-X2.5-1.7B.gguf-Q4_K_M.gguf", "toolcall-2b-Q4_K_M.gguf",
            "Ministral-3-3B-Reasoning-2512-Q4_K_M.gguf",
            "Nanbeige4.2-3B-Q4_K_M.gguf", "NeoHorse-1-4B.Q4_K_M.gguf",
        ]
        with tempfile.TemporaryDirectory() as temp:
            hub = Path(temp)
            files = eligible + ["MiniCPM5-2B-Q8_0.gguf", "google_gemma-3-4b-it-Q4_K_M.gguf",
                                "Qwen_Qwen3.5-4B-Q4_K_M.gguf", "jamba-reasoning-3b-Q4_K_M.gguf",
                                "LFM2.5-1.2B-Thinking-Q4_K_M.gguf", "mmproj-vision.gguf", "Ministral-mmproj.gguf"]
            for index, name in enumerate(files):
                snapshot = hub / f"models--owner--repo{index}" / "snapshots" / "abc"
                snapshot.mkdir(parents=True)
                (snapshot / name).touch()
            with mock.patch.dict(os.environ, {"HF_HUB_CACHE": temp}):
                discovered = external.find_models()
        self.assertEqual({path.name for path in discovered}, set(eligible))
        self.assertIsNotNone(excluded_model_reason(Path("Ministral-mmproj.gguf")))
        self.assertIsNotNone(excluded_model_reason(Path("MiniCPM5-2B-Q8_0.gguf")))
        self.assertIsNotNone(excluded_model_reason(Path("jamba-reasoning-3b-Q4_K_M.gguf")))
        self.assertIsNotNone(excluded_model_reason(Path("Jamba-Reasoning-3B.Q5_K_M.gguf")))
        self.assertIsNotNone(excluded_model_reason(Path("LFM2.5-1.2B-Thinking-Q4_K_M.gguf")))
        self.assertIsNone(excluded_model_reason(Path("MiniCPM5-2B-Q4_K_M.gguf")))


class ScoringTests(unittest.TestCase):
    def test_gsm8k_normalizes_commas_signs_and_trailing_prose(self):
        self.assertEqual(scoring.parse_gsm8k_answer("Answer: #### -1,205.50 dollars"), "-1205.5")

    def test_gsm8k_rejects_absent_or_ambiguous_final_answer(self):
        self.assertIsNone(scoring.parse_gsm8k_answer("I cannot solve this."))
        self.assertIsNone(scoring.parse_gsm8k_answer("#### 2 then #### 3"))

    def test_choice_parser_requires_single_unambiguous_final_choice(self):
        self.assertEqual(scoring.parse_choice("The answer is C.", ("A", "B", "C", "D")), "C")
        self.assertIsNone(scoring.parse_choice("A or B", ("A", "B", "C", "D")))

    def test_practical_exact_value_and_json_rules(self):
        task = {"category": "practical", "expected": "3.5"}
        self.assertTrue(scoring.score_task(task, "3.5")["correct"])
        task["expected"] = {"ok": True, "count": 2}
        self.assertTrue(scoring.score_task(task, '{"count":2,"ok":true}') ["correct"])
        self.assertFalse(scoring.score_task(task, '{"count":2,"ok":false}') ["correct"])


class WorkerAndResumeTests(unittest.TestCase):
    def test_model_version_ignores_volatile_llama_log_timestamp(self):
        result = mock.Mock(
            stdout="",
            stderr=(
                "0.00.000.388 I srv  llama_server: initializing ...\n"
                "version: 0.5.0-dev (build 11200, commit 81bc6b83f)\n"
                "built with GNU 16.2.1 for Linux x86_64\n"
            ),
        )
        with mock.patch.object(runner.subprocess, "run", return_value=result):
            self.assertEqual(
                runner._model_version(),
                "version: 0.5.0-dev (build 11200, commit 81bc6b83f)\n"
                "built with GNU 16.2.1 for Linux x86_64",
            )
        self.assertTrue(runner._model_versions_match(
            "0.00.000.388 I srv  llama_server: initializing ...\n"
            "version: 0.5.0-dev (build 11200, commit 81bc6b83f)\n"
            "built with GNU 16.2.1 for Linux x86_64",
            "version: 0.5.0-dev (build 11200, commit 81bc6b83f)\n"
            "built with GNU 16.2.1 for Linux x86_64",
        ))

    def test_evalplus_continuation_preserves_nested_indentation(self):
        payload = {
            "prompt": "def f(x):\n    \"\"\"doc\"\"\"\n",
            "entry_point": "f",
            "test": "def check(candidate):\n    assert candidate(1) == 1",
        }
        response = "for item in x:\n    if item:\n        return item\nreturn 0"
        compile(_candidate_source(payload, response), "task", "exec")

    def test_request_defaults_and_response_metrics_from_fake_llama_server(self):
        class Handler(BaseHTTPRequestHandler):
            posted = None

            def do_POST(self):
                Handler.posted = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                body = json.dumps({
                    "choices": [{"message": {"content": "READY"}}],
                    "usage": {"prompt_tokens": 11, "completion_tokens": 1},
                    "timings": {"prompt_per_second": 55.5, "predicted_per_second": 12.25},
                }).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            result = worker.generate_one(f"http://127.0.0.1:{server.server_port}",
                                         {"category": "practical", "prompt": "Return READY"}, 5, "unit")
        finally:
            server.shutdown()
            thread.join(timeout=2)
            server.server_close()
        self.assertEqual(result["response"], "READY")
        self.assertEqual(result["prompt_tokens"], 11)
        self.assertEqual(result["generation_tokens_per_second"], 12.25)
        self.assertEqual(Handler.posted["model"], "unit")
        self.assertEqual(Handler.posted["temperature"], 0)
        self.assertEqual(Handler.posted["seed"], 42)
        self.assertEqual(Handler.posted["max_tokens"], 384)

    def test_completed_task_ids_accept_matching_records_and_ignore_truncated_tail(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "tasks.jsonl"
            path.write_text(json.dumps({"task_id": "a", "status": "generated", "manifest_digest": "m",
                                        "model_fingerprint": "f", "settings_fingerprint": "s"})
                            + '\n{"task_id":"broken",\n')
            self.assertEqual(runner.completed_task_ids(path, "m", "f", "s"), {"a"})

    def test_completed_task_ids_reject_corrupt_interior_record(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "tasks.jsonl"
            path.write_text("{bad\n{}\n")
            with self.assertRaisesRegex(ValueError, "line 1"):
                runner.completed_task_ids(path, "m", "f", "s")

    def test_resume_repairs_a_truncated_final_line_before_future_appends(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "tasks.jsonl"
            first = {"task_id": "a", "status": "generated", "manifest_digest": "m",
                     "model_fingerprint": "f", "settings_fingerprint": "s"}
            second = {**first, "task_id": "b"}
            path.write_text(json.dumps(first) + '\n{"task_id":"torn",\n')
            self.assertTrue(runner.repair_truncated_tail(path))
            with path.open("a") as stream:
                stream.write(json.dumps(second) + "\n")
            self.assertEqual(runner.completed_task_ids(path, "m", "f", "s"), {"a", "b"})

    def test_duplicate_matching_checkpoint_records_are_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "tasks.jsonl"
            row = {"task_id": "a", "status": "generated", "manifest_digest": "m",
                   "model_fingerprint": "f", "settings_fingerprint": "s"}
            path.write_text(json.dumps(row) + "\n" + json.dumps(row) + "\n")
            with self.assertRaisesRegex(ValueError, "Duplicate checkpoint"):
                runner.completed_task_ids(path, "m", "f", "s")

    def test_timed_out_task_restarts_server_and_records_failure_then_continues(self):
        class FakeServer:
            restarts = 0
            base_url = "http://127.0.0.1:12345"

            def restart(self):
                self.restarts += 1

        class FakeSampler:
            def __init__(self, *args, **kwargs):
                pass

            def start(self):
                pass

            def stop(self):
                return {"wall_seconds": 1.0, "peak_process_rss_gib": 0.1}

        tasks = [
            {"id": "practical:test-a", "category": "practical", "prompt": "Return RETRY", "payload": {"expected": "RETRY"}},
            {"id": "practical:test-b", "category": "practical", "prompt": "Return RETRY", "payload": {"expected": "RETRY"}},
        ]
        settings = {"threads": 4, "context": 4096, "gpu_layers": 0, "temperature": 0, "seed": 42,
                    "reasoning": "off", "task_timeout_seconds": 180, "smoke": True}
        with tempfile.TemporaryDirectory() as temp:
            model = Path(temp) / "tiny.gguf"
            model.write_bytes(b"model fixture")
            server = FakeServer()
            generated = {"response": "RETRY", "elapsed_seconds": 1.0, "prompt_tokens": 3,
                         "completion_tokens": 1, "prompt_tokens_per_second": 10.0,
                         "generation_tokens_per_second": 1.0, "usage": {}, "timings": {}}
            with mock.patch.object(runner, "ResourceSampler", FakeSampler), \
                 mock.patch.object(runner, "_model_version", return_value="llama.cpp test"), \
                 mock.patch.object(external, "run_server", return_value=contextlib.nullcontext(server)), \
                 mock.patch.object(runner.worker, "generate_one", side_effect=[RuntimeError("request timed out"), generated]):
                summary = runner._run_one_model(
                    model, tasks, {}, Path(temp) / "run", settings, "digest", "settings-digest",
                    "unused-image", False,
                )
            self.assertEqual(server.restarts, 1, summary)
            self.assertEqual(summary["status"], "completed")
            self.assertEqual(summary["tasks"][0]["failure_type"], "generation_error")
            self.assertFalse(summary["tasks"][0]["correct"])
            self.assertTrue(summary["tasks"][1]["correct"])
            with mock.patch.object(runner, "ResourceSampler", FakeSampler), \
                 mock.patch.object(runner, "_model_version", return_value="llama.cpp test"), \
                 mock.patch.object(external, "run_server", side_effect=AssertionError("should not reload model")), \
                 mock.patch.object(runner.worker, "generate_one", side_effect=AssertionError("should not infer")):
                resumed = runner._run_one_model(
                    model, tasks, {}, Path(temp) / "run", settings, "digest", "settings-digest",
                    "unused-image", True,
                )
            self.assertEqual(resumed["status"], "completed")
            self.assertEqual(resumed["elapsed_seconds"], 2.0)

    def test_dry_run_shows_frozen_plan_without_creating_output(self):
        output = Path(tempfile.gettempdir()) / "standard100-dry-run-must-not-exist"
        if output.exists():
            self.fail(f"unexpected pre-existing output fixture: {output}")
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = runner.main(["--model", "K2-Horizon-0.9B-Q4_K_M.gguf", "--dry-run", "--output", str(output)])
        self.assertEqual(code, 0)
        self.assertIn("total=100", stdout.getvalue())
        self.assertIn("Tasks:", stdout.getvalue())
        self.assertFalse(output.exists())


class ReportTests(unittest.TestCase):
    def test_aggregate_keeps_missing_metrics_unknown_and_excludes_smoke(self):
        tasks = []
        for category, count in (("evalplus", 30), ("gsm8k", 25), ("arc_challenge", 20), ("hellaswag", 15), ("practical", 10)):
            tasks.extend({"category": category, "correct": True, "elapsed_seconds": 4,
                          "generation_tokens_per_second": 10} for _ in range(count))
        aggregate = report.aggregate_runs([
            {"benchmark": "standard-100-v1", "smoke": False, "model": "A", "tasks": tasks},
            {"benchmark": "standard-100-v1", "smoke": True, "model": "B", "tasks": tasks},
        ])
        self.assertEqual([row["model"] for row in aggregate["models"]], ["A"])
        self.assertIsNone(aggregate["models"][0]["peak_rss_gib"])
        self.assertEqual(aggregate["models"][0]["overall_percent"], 100.0)

    def test_aggregate_rejects_incomplete_full_run(self):
        aggregate = report.aggregate_runs([{"benchmark": "standard-100-v1", "smoke": False,
                                            "model": "partial", "tasks": [{"category": "gsm8k", "correct": True}]}])
        self.assertEqual(aggregate["models"], [])

    def test_report_writer_emits_standalone_sortable_html_csv_and_json(self):
        with tempfile.TemporaryDirectory() as temp:
            html_path, csv_path, json_path = report.write_leaderboard(
                {"benchmark": "standard-100-v1", "models": []}, Path(temp)
            )
            self.assertTrue(html_path.is_file() and csv_path.is_file() and json_path.is_file())
            self.assertIn("Click to sort", html_path.read_text())
            self.assertEqual(json.loads(json_path.read_text())["models"], [])


class CapabilityAdditionsTests(unittest.TestCase):
    """The four additive keys the capability runner needs, and only those (R64).

    Additions only: Task 1-5's frozen Standard-100 path is pinned byte-for-byte below, so an
    accidental change to the shared body fails here rather than in a capability run.
    """

    #: The exact body the pre-capability builder produced, key order and all.
    FROZEN_BODY = (
        '{"model": "unit", "messages": [{"role": "user", "content": "Return READY"}], '
        '"temperature": 0, "seed": 42, "top_p": 1, "max_tokens": 384, "stream": false, '
        '"timings_per_token": true}'
    )

    def test_a_task_without_tools_and_without_a_cap_produces_the_standard_100_body(self):
        task = {"category": "practical", "prompt": "Return READY"}
        body = worker.build_chat_request(task, "unit")
        self.assertEqual(body, {
            "model": "unit",
            "messages": [{"role": "user", "content": "Return READY"}],
            "temperature": 0,
            "seed": 42,
            "top_p": 1,
            "max_tokens": 384,
            "stream": False,
            "timings_per_token": True,
        })
        self.assertEqual(json.dumps(body), self.FROZEN_BODY)

    def test_generate_one_still_returns_the_standard_100_keys(self):
        payload = {
            "choices": [{"message": {"content": "READY"}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 11, "completion_tokens": 1},
            "timings": {"prompt_per_second": 55.5, "predicted_per_second": 12.25},
        }

        class FakeResponse:
            def read(self):
                return json.dumps(payload).encode()

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        with mock.patch.object(worker, "urlopen", return_value=FakeResponse()):
            result = worker.generate_one(
                "http://127.0.0.1:1", {"category": "practical", "prompt": "Return READY"}, 5, "unit"
            )
        self.assertEqual(result["response"], "READY")
        self.assertEqual(result["prompt_tokens"], 11)
        self.assertEqual(result["generation_tokens_per_second"], 12.25)
        self.assertIsNone(result["tool_calls"])
        self.assertEqual(result["finish_reason"], "stop")

    def test_a_task_with_a_sampling_override_rewrites_only_the_frozen_sampling_keys(self):
        plain = {"category": "practical", "prompt": "Return READY"}
        frozen = worker.build_chat_request(plain, "unit")
        overridden = worker.build_chat_request(
            {**plain, "sampling": {"temperature": 0.1, "top_p": 0.95}}, "unit"
        )
        self.assertEqual(sorted(overridden), sorted(frozen))
        self.assertEqual(overridden["temperature"], 0.1)
        self.assertEqual(overridden["top_p"], 0.95)
        self.assertEqual(overridden["seed"], 42)
        for key, value in frozen.items():
            if key not in ("temperature", "top_p"):
                self.assertEqual(overridden[key], value, key)
        # a task without sampling is byte-identical to the frozen body (R64)
        self.assertEqual(json.dumps(worker.build_chat_request(plain, "unit")), self.FROZEN_BODY)

    def test_a_task_with_tools_puts_the_tool_list_and_auto_choice_in_the_body(self):
        tools = [{"type": "function",
                  "function": {"name": "get_weather", "parameters": {"type": "object"}}}]
        body = worker.build_chat_request(
            {"category": "practical", "prompt": "P", "tools": tools}, "unit"
        )
        self.assertEqual(body["tools"], tools)
        self.assertEqual(body["tool_choice"], "auto")

    def test_an_item_output_token_cap_overrides_the_category_default(self):
        plain = worker.build_chat_request({"category": "practical", "prompt": "P"}, "unit")
        self.assertEqual(plain["max_tokens"], 384)
        capped = worker.build_chat_request(
            {"category": "practical", "prompt": "P", "output_token_cap": 64}, "unit"
        )
        self.assertEqual(capped["max_tokens"], 64)

    def test_a_tool_only_response_is_returned_not_raised(self):
        # design 6.3's native path: llama.cpp may strip the parsed call out of the text, so the
        # OpenAI shape is content "" with finish_reason "tool_calls" and a populated tool_calls list.
        tool_calls = [{"id": "x", "type": "function",
                       "function": {"name": "get_weather", "arguments": "{}"}}]
        payload = {
            "choices": [{"message": {"role": "assistant", "content": "", "tool_calls": tool_calls},
                         "finish_reason": "tool_calls"}],
            "usage": {"prompt_tokens": 5, "completion_tokens": 1},
            "timings": {"predicted_per_second": 1.0},
        }

        class FakeResponse:
            def read(self):
                return json.dumps(payload).encode()

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        with mock.patch.object(worker, "urlopen", return_value=FakeResponse()):
            result = worker.generate_one(
                "http://127.0.0.1:1", {"category": "practical", "prompt": "P"}, 5, "unit"
            )
        self.assertEqual(result["response"], "")
        self.assertEqual(result["tool_calls"], tool_calls)
        self.assertEqual(result["finish_reason"], "tool_calls")


if __name__ == "__main__":
    unittest.main()
