"""Tests for the capability engine: the server session, tool acquisition and the item loop.

No test here launches a real ``llama-server``, downloads anything, or reads this host's sensors.
``subprocess.Popen``/``wait_for_server`` are never exercised (the session is faked), the worker's
HTTP call is patched, and ``cpu_temperature_c`` is patched in every telemetry assertion.

Design references: §9.3 (the frozen profile argv and IFEval -> MMLU-Pro -> BFCL order), §9.4 (the
sixteen-field per-item record, appended and fsynced before anything else), §9.7 (telemetry from the
first item; ``server_settings`` verbatim), §10.6 / resolution 12 (post-hoc loop observation, never
"stopped"), §7 (``cache_n``, caps) and R64 (the per-model sampling override).
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parents[1]))

import external_benchmark_runner as external
from capability_suite import checkpoint, engine, scoring, server, telemetry

MODEL = Path("/tmp/capability-suite-engine-model.gguf")
KEY = checkpoint.ResumeKey(
    manifest_digest="manifest-digest",
    model_fingerprint="model-fingerprint",
    settings_fingerprint="settings-fingerprint",
)
RUN_ID = "run-0001"
OUTPUT_TOKEN_CAPS = {"ifeval": 512, "mmlu_pro": 64, "bfcl": 256}


def _task(suite, index, **overrides):
    task = {
        "id": f"{suite}:{index}",
        "suite": suite,
        "stratum": "stratum",
        "prompt": "prompt",
        "output_token_cap": OUTPUT_TOKEN_CAPS[suite],
    }
    task.update(overrides)
    return task


def _generated(response="ok", **overrides):
    value = {
        "response": response,
        "elapsed_seconds": 1.0,
        "prompt_tokens": 10,
        "completion_tokens": 2,
        "prompt_tokens_per_second": 5.0,
        "generation_tokens_per_second": 3.0,
        "usage": {},
        "timings": {"cache_n": 7},
        "tool_calls": None,
        "finish_reason": "stop",
    }
    value.update(overrides)
    return value


class _Session:
    """A stand-in for ``ServerSession`` that only offers what ``run_one_item`` touches."""

    def __init__(self):
        self.base_url = "http://127.0.0.1:1"
        self.restart = mock.MagicMock()


def _checkpoint_records(path):
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


class EngineTestCase(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)
        self.tmp = Path(self._temp.name)
        self.checkpoint_path = self.tmp / checkpoint.CHECKPOINT_NAME


# --------------------------------------------------------------------------------------
# The command and the recorded settings (§9.3, §9.7, R64)
# --------------------------------------------------------------------------------------


class CommandTests(unittest.TestCase):
    def test_the_command_extends_the_existing_builder(self):
        base = external.llama_server_command(MODEL, "m", 8080, 4096, 4)
        argv = server.llama_server_command(MODEL, "m", 8080, 4096, 4)
        self.assertEqual(argv[: len(base)], base)

    def test_the_recorded_argv_contains_every_frozen_profile_flag(self):
        argv = server.llama_server_command(MODEL, "m", 8080, 4096, 4)
        for flag, value in (("-t", "4"), ("-ngl", "0"), ("-c", "4096"), ("--parallel", "1"),
                            ("--temp", "0"), ("--seed", "42"), ("--reasoning", "off"),
                            ("--jinja", None), ("-lm", "auto")):
            self.assertIn(flag, argv)
            if value is not None:
                self.assertEqual(argv[argv.index(flag) + 1], value)

    def test_cache_prompt_is_on_by_default_and_off_only_on_request(self):
        self.assertNotIn("--no-cache-prompt", server.llama_server_command(MODEL, "m", 1, 4096, 4))
        self.assertIn("--no-cache-prompt",
                      server.llama_server_command(MODEL, "m", 1, 4096, 4, cache_prompt=False))

    def test_the_never_exists_no_mmap_flag_is_not_passed(self):
        # build 11200 rejects --no-mmap (measured); the load mode is -lm
        self.assertNotIn("--no-mmap", server.llama_server_command(MODEL, "m", 1, 4096, 4))

    def test_a_sampling_override_replaces_the_temperature_and_never_duplicates_it(self):
        # R64: a second --temp would make the recorded argv ambiguous
        argv = server.llama_server_command(MODEL, "m", 1, 4096, 4,
                                           sampling={"temperature": 0.1, "top_k": 50,
                                                     "repetition_penalty": 1.05})
        self.assertEqual(argv.count("--temp"), 1)
        self.assertEqual(argv[argv.index("--temp") + 1], "0.1")
        self.assertEqual(argv[argv.index("--top-k") + 1], "50")
        self.assertEqual(argv[argv.index("--repeat-penalty") + 1], "1.05")

    def test_no_sampling_override_leaves_the_frozen_argv_untouched(self):
        # exactly one --temp at the frozen 0, and neither extra flag present
        argv = server.llama_server_command(MODEL, "m", 1, 4096, 4)
        self.assertEqual(argv.count("--temp"), 1)
        self.assertEqual(argv[argv.index("--temp") + 1], "0")
        self.assertNotIn("--top-k", argv)
        self.assertNotIn("--repeat-penalty", argv)

    def test_the_sampling_override_is_recorded_in_the_settings(self):
        # design 9.3 / 9.7: the settings block states what actually ran
        sampling = {"temperature": 0.1, "top_k": 50, "repetition_penalty": 1.05}
        session = server.ServerSession(
            MODEL, "m", 8080, 4096, 4, Path("/tmp/unused-server.log"), sampling=sampling
        )
        self.assertEqual(session.settings()["sampling"], sampling)
        self.assertEqual(session.argv[session.argv.index("--temp") + 1], "0.1")

    def test_an_unknown_sampling_key_is_refused(self):
        with self.assertRaises(ValueError):
            server.llama_server_command(MODEL, "m", 1, 4096, 4, sampling={"min_p": 0.1})

    def test_server_flags_are_appended_after_the_frozen_profile_exactly_once(self):
        base = server.llama_server_command(MODEL, "m", 1, 4096, 4)
        argv = server.llama_server_command(MODEL, "m", 1, 4096, 4,
                                           server_flags=("--reasoning-format", "none"))
        self.assertEqual(argv, base + ["--reasoning-format", "none"])
        self.assertEqual(argv.count("--reasoning-format"), 1)

    def test_no_server_flags_leaves_the_frozen_argv_untouched(self):
        self.assertEqual(server.llama_server_command(MODEL, "m", 1, 4096, 4),
                         server.llama_server_command(MODEL, "m", 1, 4096, 4, server_flags=None))
        self.assertNotIn("--reasoning-format",
                         server.llama_server_command(MODEL, "m", 1, 4096, 4))

    def test_the_server_flags_are_recorded_in_the_settings(self):
        # design 9.3 / 9.7: the settings block states what actually ran, verbatim
        session = server.ServerSession(MODEL, "m", 8080, 4096, 4, Path("/tmp/unused-server.log"),
                                       server_flags=["--reasoning-format", "none"])
        self.assertEqual(session.settings()["server_flags"], ["--reasoning-format", "none"])
        self.assertEqual(session.argv[-2:], ["--reasoning-format", "none"])


class ServerSettingsTests(unittest.TestCase):
    def test_the_recorded_settings_block_is_the_argv_verbatim(self):
        # design 9.7/9.3: "copied verbatim, never paraphrased"
        session = server.ServerSession(MODEL, "m", 8080, 4096, 4, Path("/tmp/unused-server.log"))
        self.assertEqual(session.settings()["argv"], session.argv)
        self.assertEqual(session.argv, server.llama_server_command(MODEL, "m", 8080, 4096, 4))

    def test_the_settings_block_records_the_frozen_profile(self):
        session = server.ServerSession(MODEL, "alias", 8080, 4096, 4, Path("/tmp/unused.log"))
        self.assertEqual(session.settings(), {
            "argv": session.argv,
            "threads": 4,
            "context": 4096,
            "ngl": 0,
            "parallel": 1,
            "temperature": 0,
            "seed": 42,
            "reasoning": "off",
            "jinja": True,
            "cache_prompt": True,
            "load_mode": "auto",
            "host": "127.0.0.1",
            "port": 8080,
            "alias": "alias",
            "sampling": None,
        })

    def test_a_session_without_server_flags_is_byte_identical_to_today(self):
        # a model with no override must produce today's settings exactly: no server_flags key
        session = server.ServerSession(MODEL, "m", 8080, 4096, 4, Path("/tmp/unused.log"))
        self.assertNotIn("server_flags", session.settings())
        self.assertEqual(session.settings()["argv"], session.argv)

    def test_the_base_url_and_the_absent_pid(self):
        session = server.ServerSession(MODEL, "m", 8080, 4096, 4, Path("/tmp/unused.log"))
        self.assertEqual(session.base_url, "http://127.0.0.1:8080")
        with self.assertRaises(RuntimeError):
            session.pid


# --------------------------------------------------------------------------------------
# Tool acquisition (§6.3, resolution 10)
# --------------------------------------------------------------------------------------


class ToolAcquisitionTests(unittest.TestCase):
    def test_a_native_tool_call_is_recorded_as_native(self):
        self.assertEqual(engine.tool_parse_mode([{"id": "x"}], None), "native")

    def test_a_content_embedded_tool_call_is_recorded_as_fallback(self):
        parsed = engine.parse_tool_calls('```json\n{"name": "get_weather", "arguments": {"city": "Paris"}}\n```')
        self.assertEqual(parsed[0]["function"]["name"], "get_weather")
        self.assertEqual(engine.tool_parse_mode(None, parsed), "fallback")

    def test_a_tool_call_tag_is_parsed_as_a_fallback(self):
        parsed = engine.parse_tool_calls(
            '<tool_call>{"name": "get_weather", "arguments": {"city": "Paris"}}</tool_call>'
        )
        self.assertEqual(parsed[0]["function"]["name"], "get_weather")
        self.assertEqual(engine.tool_parse_mode(None, parsed), "fallback")

    def test_ordinary_prose_is_not_guessed_into_a_tool_call(self):
        self.assertIsNone(engine.parse_tool_calls("The answer is 42."))
        self.assertEqual(engine.tool_parse_mode(None, None), "none")

    def test_prose_that_merely_contains_a_json_object_without_a_name_is_none(self):
        self.assertIsNone(engine.parse_tool_calls('{"city": "Paris"}'))

    def test_a_fenced_object_without_a_name_is_none(self):
        self.assertIsNone(engine.parse_tool_calls('```json\n{"city": "Paris"}\n```'))
        self.assertIsNone(engine.parse_tool_calls('<tool_call>{"city": "Paris"}</tool_call>'))

    def test_an_empty_native_list_falls_through_to_the_fallback(self):
        parsed = engine.parse_tool_calls('<tool_call>{"name": "f", "arguments": {}}</tool_call>')
        self.assertEqual(engine.tool_parse_mode([], parsed), "fallback")
        self.assertEqual(engine.tool_parse_mode([], None), "none")

    def test_the_three_modes_are_exactly_the_designs_set(self):
        self.assertEqual(scoring.TOOL_PARSE_MODES, ("native", "fallback", "none"))

    def test_the_fallback_is_versioned(self):
        self.assertEqual(engine.TOOL_FALLBACK_VERSION, "tool-fallback-json-v1")


# --------------------------------------------------------------------------------------
# The item record (§9.4)
# --------------------------------------------------------------------------------------


class ItemRecordTests(EngineTestCase):
    def _run(self, task, generated=None, error=None, session=None):
        session = session or _Session()
        if error is not None:
            side = mock.Mock(side_effect=error)
        else:
            side = mock.Mock(return_value=generated)
        with mock.patch.object(engine.worker, "generate_one", side):
            record = engine.run_one_item(
                session, task, timeout_seconds=180, model_alias="m",
                checkpoint_path=self.checkpoint_path, key=KEY, run_id=RUN_ID,
            )
        return record, session, side

    def test_the_item_record_carries_every_field_the_design_lists(self):
        record, _, _ = self._run(_task("ifeval", 1), _generated())
        for field in (
            "task_id", "suite", "status", "response", "correct", "failure_type",
            "elapsed_seconds", "prompt_tokens", "completion_tokens",
            "prompt_tokens_per_second", "generation_tokens_per_second", "tool_parse_mode",
            "manifest_digest", "model_fingerprint", "settings_fingerprint", "run_id",
            "stratum", "cache_n", "loop_detected", "loop_excerpt", "cap_hit",
            "finish_reason", "output_token_cap",
        ):
            self.assertIn(field, record, field)
        self.assertEqual(record["task_id"], "ifeval:1")
        self.assertEqual(record["suite"], "ifeval")
        self.assertEqual(record["stratum"], "stratum")
        self.assertEqual(record["output_token_cap"], 512)

    def test_a_generated_item_is_unscored_and_a_failed_one_is_wrong(self):
        generated, _, _ = self._run(_task("ifeval", 1), _generated())
        self.assertEqual(generated["status"], "generated")
        self.assertIsNone(generated["correct"])
        self.assertEqual(generated["failure_type"], scoring.UNSCORED_FAILURE_TYPE)

        with mock.patch.object(
            engine.scoring, "score_item",
            side_effect=AssertionError("the scorer must not judge a transport failure"),
        ):
            failed, _, _ = self._run(_task("ifeval", 2), error=RuntimeError("boom"))
        self.assertEqual(failed["status"], "failed")
        self.assertIs(failed["correct"], False)
        self.assertEqual(failed["failure_type"], "generation_error")
        self.assertIn("boom", failed["error"])
        self.assertEqual(failed["response"], "")

    def test_a_cap_hit_is_recorded_and_counted_as_a_failure(self):
        record, _, _ = self._run(
            _task("ifeval", 1), _generated(finish_reason="length", completion_tokens=512)
        )
        self.assertTrue(record["cap_hit"])
        self.assertIs(record["correct"], False)
        self.assertEqual(record["failure_type"], "output_token_cap")

        under, _, _ = self._run(
            _task("ifeval", 2), _generated(finish_reason="length", completion_tokens=511)
        )
        self.assertFalse(under["cap_hit"])

    def test_a_cap_hit_is_never_retried(self):
        record, session, side = self._run(
            _task("ifeval", 1), _generated(finish_reason="length", completion_tokens=512)
        )
        side.assert_called_once()
        session.restart.assert_not_called()
        records = _checkpoint_records(self.checkpoint_path)
        self.assertEqual([row["task_id"] for row in records], ["ifeval:1"])

    def test_the_loop_detector_is_recorded_as_detected_never_as_stopped(self):
        record, _, _ = self._run(_task("ifeval", 1), _generated(response="abcdefghij" * 30))
        self.assertTrue(record["loop_detected"])
        self.assertIsNotNone(record["loop_excerpt"])
        self.assertNotIn("loop_stopped", record)

    def test_a_clean_response_is_not_recorded_as_a_loop(self):
        record, _, _ = self._run(_task("ifeval", 1), _generated(response="A short answer."))
        self.assertFalse(record["loop_detected"])
        self.assertIsNone(record["loop_excerpt"])

    def test_a_hung_request_is_recorded_as_a_failure_and_the_server_is_restarted(self):
        record, session, _ = self._run(_task("ifeval", 1), error=RuntimeError("timed out"))
        session.restart.assert_called_once_with()
        self.assertEqual(record["status"], "failed")

    def test_a_failed_item_is_recorded_before_the_server_restarts(self):
        class Probe:
            base_url = "http://127.0.0.1:1"

            def __init__(self, path):
                self.path = path
                self.seen = None

            def restart(self):
                self.seen = [row.get("task_id") for row in checkpoint.load_jsonl(self.path)]

        probe = Probe(self.checkpoint_path)
        with mock.patch.object(engine.worker, "generate_one",
                               mock.Mock(side_effect=RuntimeError("timed out"))):
            engine.run_one_item(
                probe, _task("ifeval", 1), timeout_seconds=180, model_alias="m",
                checkpoint_path=self.checkpoint_path, key=KEY, run_id=RUN_ID,
            )
        self.assertEqual(probe.seen, ["ifeval:1"])

    def test_the_item_record_carries_the_run_id_and_the_three_fingerprints(self):
        record, _, _ = self._run(_task("mmlu_pro", 1), _generated(response="B"))
        self.assertEqual(record["run_id"], RUN_ID)
        self.assertEqual(record["manifest_digest"], KEY.manifest_digest)
        self.assertEqual(record["model_fingerprint"], KEY.model_fingerprint)
        self.assertEqual(record["settings_fingerprint"], KEY.settings_fingerprint)

    def test_cache_n_is_recorded_from_the_timings_block(self):
        record, _, _ = self._run(_task("ifeval", 1), _generated(timings={"cache_n": 123}))
        self.assertEqual(record["cache_n"], 123)

        missing, _, _ = self._run(_task("ifeval", 2), _generated(timings={}))
        self.assertIsNone(missing["cache_n"])

    def test_a_native_tool_call_is_recorded_as_native(self):
        task = _task("bfcl", 1, tools=[{"type": "function", "function": {"name": "f"}}])
        record, _, _ = self._run(
            task, _generated(tool_calls=[{"id": "1", "function": {"name": "f"}}],
                             finish_reason="tool_calls")
        )
        self.assertEqual(record["tool_parse_mode"], "native")

    def test_a_content_tool_call_is_recorded_as_fallback(self):
        task = _task("bfcl", 1, tools=[{"type": "function", "function": {"name": "f"}}])
        record, _, _ = self._run(
            task, _generated(response='<tool_call>{"name": "f", "arguments": {}}</tool_call>')
        )
        self.assertEqual(record["tool_parse_mode"], "fallback")

    def test_a_task_without_tools_never_parses_a_tool_call_from_prose(self):
        record, _, _ = self._run(
            _task("ifeval", 1),
            _generated(response='<tool_call>{"name": "f", "arguments": {}}</tool_call>'),
        )
        self.assertEqual(record["tool_parse_mode"], "none")

    def test_a_tool_only_response_is_generated_native_and_never_restarts(self):
        # a native tool call carries content ""; it is a generated item, not a transport failure
        task = _task("bfcl", 1, tools=[{"type": "function", "function": {"name": "get_weather"}}])
        tool_calls = [{"id": "x", "type": "function",
                       "function": {"name": "get_weather", "arguments": "{}"}}]
        record, session, side = self._run(
            task, _generated(response="", tool_calls=tool_calls, finish_reason="tool_calls")
        )
        self.assertEqual(record["status"], "generated")
        self.assertEqual(record["tool_parse_mode"], "native")
        self.assertEqual(record["response"], "")
        session.restart.assert_not_called()


# --------------------------------------------------------------------------------------
# The model block and the suite order (§9.3, §9.7)
# --------------------------------------------------------------------------------------


class _FakeSession:
    instances = []

    def __init__(self, model, alias, port, context, threads, log_path, **kwargs):
        self.alias = alias
        self.port = port
        self.kwargs = kwargs
        self.base_url = f"http://127.0.0.1:{port}"
        self.pid = 4242
        self.restarts = 0
        self.stopped = False
        _FakeSession.instances.append(self)

    def start(self):
        pass

    def stop(self):
        self.stopped = True

    def restart(self):
        self.restarts += 1

    def settings(self):
        return {"argv": ["fake"], "alias": self.alias}


class _FakeSampler:
    def __init__(self, pid, *args, **kwargs):
        self.pid = pid

    def start(self):
        pass

    def stop(self):
        return telemetry.PidTelemetry(0.25, 0.0, 0.0, 4.0, 2)


class _AbsentSampler:
    """A sampler whose every measurement is absent: ``None``, never a fabricated zero."""

    def __init__(self, pid, *args, **kwargs):
        self.pid = pid

    def start(self):
        pass

    def stop(self):
        return telemetry.PidTelemetry(None, None, None, None, 0)


class ModelTestCase(EngineTestCase):
    def setUp(self):
        super().setUp()
        _FakeSession.instances = []
        self.run_dir = self.tmp / "model"

    def _run(self, tasks, *, generated=None, side_effect=None, settings=None, limit=5,
             sampler=None, session=None, available_ram_pre_gib=None):
        settings = settings if settings is not None else {
            "context": 4096, "threads": 4, "task_timeout_seconds": 180,
        }
        generator = (mock.Mock(side_effect=side_effect) if side_effect is not None
                     else mock.Mock(return_value=generated or _generated()))
        patches = [
            mock.patch.object(engine, "ServerSession", session or _FakeSession),
            mock.patch.object(engine, "PidSampler", sampler or _FakeSampler),
            mock.patch.object(engine, "cpu_temperature_c", return_value=(45.0, "sensor")),
            mock.patch.object(engine.external, "reserve_port", return_value=12345),
            mock.patch.object(engine.worker, "generate_one", generator),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        block = engine.run_one_model(
            MODEL, tasks, self.run_dir, settings, KEY, RUN_ID,
            consecutive_failure_limit=limit, progress=lambda message: None,
            available_ram_pre_gib=available_ram_pre_gib,
        )
        return block, generator

    def _records(self):
        return _checkpoint_records(self.run_dir / checkpoint.CHECKPOINT_NAME)


class SuiteOrderTests(ModelTestCase):
    def test_the_suites_run_in_the_design_order(self):
        tasks = [
            _task("ifeval", 1), _task("ifeval", 2),
            _task("mmlu_pro", 1),
            _task("bfcl", 1), _task("bfcl", 2),
        ]
        block, _ = self._run(tasks)
        self.assertEqual(
            [row["suite"] for row in self._records()],
            ["ifeval", "ifeval", "mmlu_pro", "bfcl", "bfcl"],
        )
        self.assertEqual(block["status"], "completed")

    def test_a_failure_in_one_suite_does_not_stop_the_next_suite(self):
        tasks = [_task("ifeval", 1), _task("mmlu_pro", 1), _task("bfcl", 1)]
        block, generator = self._run(
            tasks, side_effect=[RuntimeError("timed out"), _generated(), _generated()]
        )
        records = self._records()
        self.assertEqual([row["suite"] for row in records], ["ifeval", "mmlu_pro", "bfcl"])
        self.assertEqual(records[0]["status"], "failed")
        self.assertEqual(records[1]["status"], "generated")
        self.assertEqual(block["status"], "completed")
        self.assertEqual(generator.call_count, 3)


class ModelBlockTests(ModelTestCase):
    def test_the_model_block_records_the_telemetry_from_the_first_item(self):
        events = []

        class Session:
            def __init__(self, *args, **kwargs):
                self.base_url = "http://127.0.0.1:1"
                self.pid = 1

            def start(self):
                events.append("session.start")

            def stop(self):
                events.append("session.stop")

            def restart(self):
                events.append("session.restart")

            def settings(self):
                return {"argv": ["fake"]}

        class Sampler:
            def __init__(self, pid, *args, **kwargs):
                pass

            def start(self):
                events.append("sampler.start")

            def stop(self):
                events.append("sampler.stop")
                return telemetry.PidTelemetry(0.5, 0.1, 0.2, 3.0, 4)

        def read_temperature():
            events.append("temperature")
            return (48.0, "coretemp: Package id 0")

        def generate(*args, **kwargs):
            events.append("generate")
            return _generated()

        with mock.patch.object(engine, "ServerSession", Session), \
             mock.patch.object(engine, "PidSampler", Sampler), \
             mock.patch.object(engine, "cpu_temperature_c", read_temperature), \
             mock.patch.object(engine.external, "reserve_port", return_value=12345), \
             mock.patch.object(engine.worker, "generate_one", generate):
            block = engine.run_one_model(
                MODEL, [_task("ifeval", 1)], self.run_dir, {
                    "context": 4096, "threads": 4, "task_timeout_seconds": 180,
                }, KEY, RUN_ID, consecutive_failure_limit=5, progress=lambda message: None,
            )
        self.assertLess(events.index("temperature"), events.index("session.start"))
        self.assertLess(events.index("session.start"), events.index("sampler.start"))
        self.assertLess(events.index("sampler.start"), events.index("generate"))
        self.assertEqual(block["peak_rss_gib"], 0.5)
        self.assertEqual(block["swap_in_gib"], 0.1)
        self.assertEqual(block["swap_out_gib"], 0.2)
        self.assertEqual(block["available_ram_gib"], 3.0)
        self.assertEqual(block["sample_count"], 4)
        self.assertNotIn("telemetry", block)
        self.assertEqual(block["cpu_temp_start_c"], 48.0)
        self.assertEqual(block["cpu_temp_end_c"], 48.0)

    def test_the_resource_flattens_telemetry_and_records_the_pre_run_reading(self):
        block, _ = self._run([_task("ifeval", 1)], available_ram_pre_gib=2.5)
        for field in ("peak_rss_gib", "swap_in_gib", "swap_out_gib", "available_ram_gib",
                      "available_ram_pre_gib", "sample_count", "wall_seconds",
                      "max_context_used_tokens", "cpu_temp_start_c", "cpu_temp_end_c",
                      "cooldown_seconds", "server_settings", "items_completed", "items_failed"):
            self.assertIn(field, block, field)
        # one spelling per value: the sampler summary is flat, never nested
        self.assertNotIn("telemetry", block)
        self.assertEqual(block["available_ram_pre_gib"], 2.5)
        resource = json.loads((self.run_dir / "resource.json").read_text(encoding="utf-8"))
        self.assertNotIn("telemetry", resource)
        self.assertEqual(resource["available_ram_pre_gib"], 2.5)
        for field in ("peak_rss_gib", "swap_in_gib", "swap_out_gib", "available_ram_gib"):
            self.assertEqual(resource[field], block[field], field)

    def test_an_absent_measurement_is_none_never_a_fabricated_zero(self):
        block, _ = self._run([_task("ifeval", 1)], sampler=_AbsentSampler)
        for field in ("peak_rss_gib", "swap_in_gib", "swap_out_gib", "available_ram_gib"):
            self.assertIsNone(block[field], field)
        self.assertEqual(block["sample_count"], 0)
        resource = json.loads((self.run_dir / "resource.json").read_text(encoding="utf-8"))
        for field in ("peak_rss_gib", "swap_in_gib", "swap_out_gib", "available_ram_gib"):
            self.assertIsNone(resource[field], field)

    def test_a_model_whose_items_are_all_resumed_reports_them_without_measuring(self):
        tasks = [_task("ifeval", 1), _task("mmlu_pro", 1)]
        for task in tasks:
            checkpoint.append_record(
                self.run_dir / checkpoint.CHECKPOINT_NAME,
                {
                    "task_id": task["id"], "suite": task["suite"], "status": "generated",
                    "correct": None, "failure_type": scoring.UNSCORED_FAILURE_TYPE,
                    "manifest_digest": KEY.manifest_digest,
                    "model_fingerprint": KEY.model_fingerprint,
                    "settings_fingerprint": KEY.settings_fingerprint,
                },
            )
        generator = mock.Mock(side_effect=AssertionError("must not generate"))
        with mock.patch.object(engine, "ServerSession",
                               mock.Mock(side_effect=AssertionError("must not load a server"))), \
             mock.patch.object(engine.worker, "generate_one", generator):
            block = engine.run_one_model(
                MODEL, tasks, self.run_dir, {
                    "context": 4096, "threads": 4, "task_timeout_seconds": 180,
                }, KEY, RUN_ID, consecutive_failure_limit=5, progress=lambda message: None,
            )
        generator.assert_not_called()
        self.assertEqual(block["status"], "completed")
        self.assertEqual([row["task_id"] for row in block["items"]], ["ifeval:1", "mmlu_pro:1"])

    def test_consecutive_failures_abort_the_model_and_leave_the_rest_visible(self):
        tasks = [_task("ifeval", index) for index in range(6)]
        block, generator = self._run(
            tasks, side_effect=[RuntimeError("boom")] * 6, limit=3
        )
        self.assertEqual(block["status"], "aborted_after_failures")
        self.assertIn("consecutive", block["error"])
        self.assertEqual(generator.call_count, 3)
        records = self._records()
        self.assertEqual(len(records), 3)
        self.assertTrue(all(row["status"] == "failed" for row in records))

    def test_a_success_resets_the_consecutive_failure_counter(self):
        tasks = [_task("ifeval", index) for index in range(4)]
        block, generator = self._run(
            tasks,
            side_effect=[RuntimeError("boom"), _generated(),
                         RuntimeError("boom"), _generated()],
            limit=2,
        )
        self.assertEqual(block["status"], "completed")
        self.assertEqual(generator.call_count, 4)
        self.assertEqual(sum(row["status"] == "failed" for row in self._records()), 2)

    def test_the_model_block_never_drops_a_failed_item(self):
        tasks = [_task("ifeval", index) for index in range(5)]
        block, _ = self._run(tasks, side_effect=[RuntimeError("boom")] * 5, limit=2)
        self.assertEqual(block["status"], "aborted_after_failures")
        self.assertEqual(len(block["items"]), 2)
        self.assertTrue(all(row["status"] == "failed" for row in block["items"]))

    def test_the_model_block_records_its_run_measurements(self):
        block, _ = self._run([_task("ifeval", 1), _task("ifeval", 2)])
        self.assertEqual(block["items_completed"], 2)
        self.assertEqual(block["items_failed"], 0)
        self.assertEqual(block["max_context_used_tokens"], 12)
        self.assertIsNotNone(block["wall_seconds"])
        self.assertEqual(block["run_id"], RUN_ID)

    def test_the_sampling_override_reaches_the_request(self):
        sampling = {"temperature": 0.1, "top_k": 50, "repetition_penalty": 1.05}
        _, generator = self._run(
            [_task("ifeval", 1)],
            settings={"context": 4096, "threads": 4, "task_timeout_seconds": 180,
                      "sampling": sampling},
        )
        sent = generator.call_args[0][1]
        self.assertEqual(sent["sampling"], sampling)

    def test_a_model_without_an_override_sends_the_task_unchanged(self):
        task = _task("ifeval", 1)
        _, generator = self._run([task])
        sent = generator.call_args[0][1]
        self.assertNotIn("sampling", sent)
        self.assertEqual(sent, task)

    def test_the_server_flags_reach_the_session_the_engine_starts(self):
        flags = ["--reasoning-format", "none"]
        self._run(
            [_task("ifeval", 1)],
            settings={"context": 4096, "threads": 4, "task_timeout_seconds": 180,
                      "server_flags": flags},
        )
        session = _FakeSession.instances[-1]
        self.assertEqual(session.kwargs.get("server_flags"), flags)

    def test_a_model_without_server_flags_starts_the_session_without_them(self):
        self._run([_task("ifeval", 1)])
        session = _FakeSession.instances[-1]
        self.assertIsNone(session.kwargs.get("server_flags"))

    def test_the_timeout_defaults_to_the_plans_600_seconds(self):
        # a slow model needs ~155 s for one capped IFEval item; 180 s would falsely fail it
        _, generator = self._run([_task("ifeval", 1)], settings={"context": 4096, "threads": 4})
        self.assertEqual(generator.call_args[0][2], 600)

    def test_both_artifacts_carry_the_scoring_marker(self):
        block, _ = self._run([_task("ifeval", 1)])
        for name in ("model.json", "resource.json"):
            payload = json.loads((self.run_dir / name).read_text(encoding="utf-8"))
            self.assertEqual(payload["scoring"], scoring.artifact_marker(), name)
        model = json.loads((self.run_dir / "model.json").read_text(encoding="utf-8"))
        for field in ("model_id", "model_file", "model_path", "model_sha256",
                      "manifest_digest", "settings_fingerprint", "run_id",
                      "scorer_version", "checker_version"):
            self.assertIn(field, model, field)
        self.assertEqual(model["run_id"], RUN_ID)


if __name__ == "__main__":
    unittest.main()
