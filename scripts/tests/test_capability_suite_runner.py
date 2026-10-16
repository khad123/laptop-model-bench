"""Tests for the capability sweep: discovery, contention, split hashing, aborts and identity.

No test here launches a ``llama-server``, downloads anything, opens a socket, or reads this host's
``/proc``: ``/proc/meminfo`` is patched, ``engine.run_one_model`` is a fake, ``time.sleep`` is
patched, and every hub, results tree and manifest is a ``tmp_path`` fixture. Design references:
§9.3 (the fixed sorted order and preflight), §9.5 (contention at preflight and before every
model), §9.6 (the split hash), §9.4 (refuse, never mix), §8.1 (run identity), R50 (merge, never
replace), R68 (the per-model sampling override), R69 (one discovery implementation), R70 (exit
code 1 reads failures, not just status) and R71 (``sample_count`` is ticks, not time).
"""

import contextlib
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parents[1]))

import external_benchmark_runner as external
import run_clean_baseline
from capability_suite import checkpoint, engine, manifest, report, runner, server, telemetry
from dashboard import identity
from standard100.data import canonical_json

IFEVAL_TYPE = "length_constraints:number_words"
MMLU_DISCIPLINE = "biology"
SCRIPTS = Path(__file__).parents[1].resolve()

MMLU_OPTIONS = [f"option {index}" for index in range(10)]


def _sha256(payload) -> str:
    return hashlib.sha256(canonical_json(payload)).hexdigest()


def _payload_for(item_id: str, suite: str) -> dict:
    if suite == "ifeval":
        return {"prompt": f"prompt {item_id}"}
    if suite == "mmlu_pro":
        return {"question": f"question {item_id}", "options": list(MMLU_OPTIONS),
                "answer_index": 0}
    if item_id.endswith("irrelevance-0"):
        return {"question": [[{"role": "user", "content": "just chat"}]],
                "function": [{"name": "f", "parameters": {"type": "object"}}]}
    return {"question": [[{"role": "user", "content": "call f"}]],
            "function": [{"name": "f", "parameters": {"type": "object"}}],
            "ground_truth": [{"f": {}}]}


def _manifest_items():
    records = []
    for item_id, suite, stratum in (
        ("ifeval-1", "ifeval", IFEVAL_TYPE),
        ("ifeval-2", "ifeval", IFEVAL_TYPE),
        ("mmlu_pro-1", "mmlu_pro", MMLU_DISCIPLINE),
        ("bfcl-simple-0", "bfcl", "simple"),
        ("bfcl-irrelevance-0", "bfcl", "irrelevance"),
    ):
        payload = _payload_for(item_id, suite)
        records.append({
            "id": item_id,
            "suite": suite,
            "stratum": stratum,
            "source": {"repo": "example/dataset", "revision": "0" * 40, "file": "data.jsonl"},
            "payload_sha256": _sha256(payload),
        })
    return records


def _fixture_manifest() -> dict:
    value = {
        "protocol": manifest.PROTOCOL,
        "protocol_version": manifest.PROTOCOL_VERSION,
        "seed": manifest.SEED,
        "manifest_version": 1,
        "models": ["Model-A-Q4_K_M.gguf", "Model-B-Q4_K_M.gguf"],
        "suite_counts": {"ifeval": 2, "mmlu_pro": 1, "bfcl": 1, "bfcl_irrelevance": 1},
        "task_counts": {"ifeval": 2, "mmlu_pro": 1, "bfcl": 2},
        "prompt_template_version": {"ifeval": "ifeval-verbatim-v1"},
        "checker_version": "capability-suite-checkers-v0",
        "scorer_version": "capability-suite-unscored-v0",
        "selection": {
            "rule": "ascending sha256(capability-suite|<seed>|<stratum>|<item_id>) within a stratum",
            "allocation": {
                "ifeval": {IFEVAL_TYPE: 2},
                "mmlu_pro": {MMLU_DISCIPLINE: 1},
                "bfcl": {"simple": 1, "irrelevance": 1},
            },
            "exclusions": {},
        },
        "sources": {"ifeval": {"repo": "google/IFEval", "revision": "a" * 40}},
        "items": _manifest_items(),
    }
    value["manifest_sha256"] = manifest.manifest_digest(value)
    return value


def _meminfo(gib: float) -> dict:
    return {"MemAvailable": int(gib * 1024 * 1024)}


def _snapshot(root: Path) -> dict:
    return {
        str(path.relative_to(root)): path.read_bytes()
        for path in Path(root).rglob("*")
        if path.is_file()
    }


class _FakeEngine:
    """A stand-in for ``engine.run_one_model`` that records its arguments."""

    def __init__(self, result=None, by_model=None):
        self.calls = []
        self.result = result
        self.by_model = by_model or {}

    def __call__(self, model, tasks, run_dir, settings, key, run_id, *,
                 consecutive_failure_limit, progress=print, available_ram_pre_gib=None):
        Path(run_dir).mkdir(parents=True, exist_ok=True)
        self.calls.append({
            "model": Path(model), "tasks": tasks, "run_dir": Path(run_dir),
            "settings": settings, "key": key, "run_id": run_id,
            "consecutive_failure_limit": consecutive_failure_limit,
            "available_ram_pre_gib": available_ram_pre_gib,
        })
        outcome = self.by_model.get(Path(model).name, self.result)
        if outcome is None:
            block = {
                "status": "completed",
                "items": [{"task_id": task["id"], "status": "generated"} for task in tasks],
                "items_completed": len(tasks),
                "items_failed": 0,
            }
        elif isinstance(outcome, Exception):
            raise outcome
        else:
            block = dict(outcome)
        block.setdefault("model_file", Path(model).name)
        block.setdefault("items", [])
        block.setdefault("items_completed", len(block["items"]))
        block.setdefault("items_failed",
                         sum(1 for item in block["items"] if item.get("status") == "failed"))
        block.setdefault("cooldown_seconds", settings.get("cooldown_seconds"))
        block.setdefault("wall_seconds", 1.0)
        block.setdefault("available_ram_pre_gib", available_ram_pre_gib)
        return block

    def called_for(self, name):
        return [call for call in self.calls if call["model"].name == name]


class _FakeSession:
    instances = []

    def __init__(self, model, alias, port, context, threads, log_path, **kwargs):
        self.base_url = f"http://127.0.0.1:{port}"
        self.pid = 4242
        _FakeSession.instances.append(self)

    def start(self):
        pass

    def stop(self):
        pass

    def restart(self):
        pass

    def settings(self):
        return {"argv": ["fake"]}


class _FakeSampler:
    def __init__(self, pid, *args, **kwargs):
        pass

    def start(self):
        pass

    def stop(self):
        return telemetry.PidTelemetry(0.5, 0.0, 0.0, 4.0, 2)


class RunnerTestCase(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)
        self.tmp = Path(self._temp.name)
        self.results_root = self.tmp / "results"
        self.frozen = _fixture_manifest()
        self.tasks_dir = self.tmp / "tasks"
        self.tasks_dir.mkdir(parents=True)
        self.manifest_path = self.tasks_dir / "manifest.json"
        self.items_path = self.tasks_dir / "items.jsonl"
        self.manifest_path.write_text(json.dumps(self.frozen, indent=2), encoding="utf-8")
        with self.items_path.open("w", encoding="utf-8") as stream:
            for record in self.frozen["items"]:
                payload = _payload_for(record["id"], record["suite"])
                stream.write(json.dumps({"id": record["id"], "payload": payload}) + "\n")
        self.cache = self.tmp / "cache"
        self.cache.mkdir()
        self.model_paths = []
        for name in ("Model-A-Q4_K_M.gguf", "Model-B-Q4_K_M.gguf", "Model-C-Q4_K_M.gguf",
                     "Model-D-Q4_K_M.gguf", "Model-E-Q4_K_M.gguf"):
            path = self.cache / name
            path.write_bytes(b"model")
            self.model_paths.append(path)
        self.counts = {"ifeval": 2, "mmlu_pro": 1, "bfcl": 1, "bfcl_irrelevance": 1}
        self.settings = {
            "context": 4096,
            "threads": 4,
            "task_timeout_seconds": 600,
            "cooldown_seconds": 5,
            "consecutive_failures": 5,
            "counts": dict(self.counts),
        }

    def _apply(self, patches):
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def _base_patches(self, engine_fake, meminfo, settings=None):
        return [
            mock.patch.object(runner.engine, "run_one_model", engine_fake),
            mock.patch.object(runner.telemetry, "read_meminfo", side_effect=meminfo),
            mock.patch.object(runner.time, "sleep", mock.Mock()),
            mock.patch.object(runner.manifest, "MANIFEST_PATH", self.manifest_path),
            mock.patch.object(runner.manifest, "ITEMS_PATH", self.items_path),
        ]

    def _sweep(self, models, *, meminfo=None, engine_fake=None, settings=None, counts=None,
               results_root=None, resume=False, patches=()):
        models = list(models)
        settings = settings or self.settings
        counts = counts or self.counts
        meminfo = meminfo if meminfo is not None else [_meminfo(8.0)] * (1 + len(models))
        engine_fake = engine_fake or _FakeEngine()
        self._apply(self._base_patches(engine_fake, meminfo, settings))
        self._apply(list(patches))
        lines = []
        result = runner.run_sweep(
            models, self.frozen, settings, counts, results_root or self.results_root,
            resume=resume, progress=lines.append,
        )
        return result, engine_fake, lines

    def _protocol(self, results_root=None):
        return runner.protocol_dir(results_root or self.results_root)

    def _run_json(self, run_id, results_root=None):
        path = self._protocol(results_root) / identity.RUNS_DIR / run_id / "run.json"
        return json.loads(path.read_text(encoding="utf-8"))

    def _sweep_meminfo(self, preflight: float, per_model):
        return [_meminfo(preflight)] + [_meminfo(value) for value in per_model]


class DiscoveryTests(unittest.TestCase):
    def _hub(self, root):
        live = root / "models--openbmb--MiniCPM5-1B-GGUF" / "snapshots" / "rev1"
        live.mkdir(parents=True)
        (live / "MiniCPM5-1B-Q4_K_M.gguf").write_bytes(b"x")
        (root / "models--openbmb--MiniCPM5-1B-GGUF" / "refs").mkdir()
        (root / "models--openbmb--MiniCPM5-1B-GGUF" / "refs" / "main").write_text("rev1")
        other = root / "models--Qwen--Qwen3.5-4B-GGUF" / "snapshots" / "rev2"
        other.mkdir(parents=True)
        (other / "Qwen_Qwen3.5-4B-Q4_K_M.gguf").write_bytes(b"x")
        (other / "mmproj-Qwen_Qwen3.5-4B-bf16.gguf").write_bytes(b"x")
        (other / "Ministral-3-3B-Reasoning-2512-BF16-mmproj.gguf").write_bytes(b"x")
        (root / "models--Qwen--Qwen3.5-4B-GGUF" / "refs").mkdir()
        (root / "models--Qwen--Qwen3.5-4B-GGUF" / "refs" / "main").write_text("rev2")
        return root

    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)
        self.hub = self._hub(Path(self._temp.name) / "hub")

    def test_discovery_reaches_every_non_mmproj_gguf_and_is_a_superset_of_find_models(self):
        with mock.patch.dict(os.environ, {"HF_HUB_CACHE": str(self.hub)}):
            found = runner.discover_models(self.hub)
            dashboard = external.find_models()
        self.assertGreater(len(found), len(dashboard))
        self.assertTrue(set(dashboard) <= set(found))

    def test_discovery_includes_a_model_the_dashboard_excludes(self):
        with mock.patch.dict(os.environ, {"HF_HUB_CACHE": str(self.hub)}):
            found = runner.discover_models(self.hub)
            dashboard = external.find_models()
        names = {path.name for path in found}
        self.assertIn("Qwen_Qwen3.5-4B-Q4_K_M.gguf", names)
        self.assertNotIn("Qwen_Qwen3.5-4B-Q4_K_M.gguf", {path.name for path in dashboard})

    def test_mmproj_assets_are_never_models(self):
        found = runner.discover_models(self.hub)
        self.assertTrue(found)
        self.assertFalse(any("mmproj" in path.name.lower() for path in found))

    def test_a_trailing_mmproj_asset_is_excluded_not_only_a_prefixed_one(self):
        # the prefix test admitted ``Ministral-...-mmproj.gguf`` and reported 19 names
        found = runner.discover_models(self.hub)
        self.assertNotIn("Ministral-3-3B-Reasoning-2512-BF16-mmproj.gguf",
                         {path.name for path in found})

    def test_the_model_order_is_fixed_and_sorted_by_model_id(self):
        first = runner.discover_models(self.hub)
        second = runner.discover_models(self.hub)
        self.assertEqual(first, second)
        self.assertEqual(list(first), sorted(first, key=lambda p: (external.model_id(p), p.name)))

    def test_a_selector_matching_two_models_is_refused(self):
        a = Path("/tmp/cache/Qwen_Qwen3.5-2B.gguf")
        b = Path("/tmp/cache/Qwen_Qwen3.5-4B.gguf")
        with self.assertRaises(ValueError):
            runner.choose_models(["qwen3.5"], False, (a, b))

    def test_a_single_selector_returns_the_matching_model(self):
        a = Path("/tmp/cache/Qwen_Qwen3.5-2B.gguf")
        b = Path("/tmp/cache/Other.gguf")
        self.assertEqual(runner.choose_models(["qwen"], False, (a, b)), [a])

    def test_all_and_models_together_are_refused(self):
        with self.assertRaises(ValueError):
            runner.choose_models(["x"], True, ())
        with self.assertRaises(ValueError):
            runner.choose_models([], False, ())


class ContentionTestCase(RunnerTestCase):
    def _sweep_meminfo(self, preflight: float, per_model):
        return [_meminfo(preflight)] + [_meminfo(value) for value in per_model]


class ContentionTests(ContentionTestCase):
    def test_preflight_refuses_below_the_contention_floor(self):
        patches = self._base_patches(_FakeEngine(), [_meminfo(2.0)])
        self._apply(patches)
        run_json_path = self.results_root / "capability/runs/x/run.json"
        with self.assertRaises(run_clean_baseline.RunError) as caught:
            runner.preflight(self.model_paths[:1], self.frozen, run_json_path,
                             progress=lambda message: None, settings=self.settings,
                             run_id="x")
        self.assertEqual(str(caught.exception),
                         run_clean_baseline.check_contention(2.0, runner.CONTENTION_MIN_AVAILABLE_GIB))

    def test_the_check_is_the_frozen_function(self):
        self.assertIs(runner.check_contention, run_clean_baseline.check_contention)

    def test_a_model_refused_before_it_starts_is_recorded_refused_contended_with_its_reading(self):
        result, engine_fake, _ = self._sweep(
            self.model_paths[:1], meminfo=self._sweep_meminfo(8.0, [2.0]),
        )
        block = result["models"][0]
        self.assertEqual(block["status"], "refused_contended")
        self.assertAlmostEqual(block["available_ram_pre_gib"], 2.0, places=2)
        self.assertEqual(engine_fake.calls, [])
        self.assertIn("browser", block["error"])

    def test_the_recorded_pre_run_reading_is_the_one_the_check_consumed(self):
        consumed = []
        original = run_clean_baseline.check_contention

        def spy(available, threshold=run_clean_baseline.CONTENTION_MIN_AVAILABLE_GIB):
            consumed.append((available, threshold))
            return original(available, threshold)

        reads = mock.Mock(side_effect=self._sweep_meminfo(8.0, [6.0, 2.5]))
        engine_fake = _FakeEngine()
        with mock.patch.object(runner, "check_contention", spy), \
             mock.patch.object(runner.engine, "run_one_model", engine_fake), \
             mock.patch.object(runner.telemetry, "read_meminfo", reads), \
             mock.patch.object(runner.time, "sleep", mock.Mock()), \
             mock.patch.object(runner.manifest, "MANIFEST_PATH", self.manifest_path), \
             mock.patch.object(runner.manifest, "ITEMS_PATH", self.items_path):
            result = runner.run_sweep(self.model_paths[:2], self.frozen, self.settings, self.counts,
                                      self.results_root, resume=False, progress=lambda m: None)
        self.assertEqual(reads.call_count, 3)  # once at preflight, once per model
        self.assertEqual(len(consumed), 3)
        self.assertAlmostEqual(result["models"][0]["available_ram_pre_gib"], 6.0, places=2)
        self.assertAlmostEqual(result["models"][1]["available_ram_pre_gib"], 2.5, places=2)
        # each recorded reading is the one the check consumed
        self.assertAlmostEqual(consumed[1][0], result["models"][0]["available_ram_pre_gib"], places=2)
        self.assertAlmostEqual(consumed[2][0], result["models"][1]["available_ram_pre_gib"], places=2)
        # and the engine receives that same reading for its resource artifact
        self.assertAlmostEqual(engine_fake.calls[0]["available_ram_pre_gib"], 6.0, places=2)

    def test_a_single_refusal_does_not_abort_the_sweep(self):
        result, engine_fake, _ = self._sweep(
            self.model_paths[:2], meminfo=self._sweep_meminfo(8.0, [2.0, 8.0]),
        )
        self.assertNotEqual(result["status"], "aborted_contended")
        self.assertEqual(result["models"][0]["status"], "refused_contended")
        self.assertEqual(result["models"][1]["status"], "completed")
        self.assertEqual(len(engine_fake.calls), 1)

    def test_three_consecutive_refusals_abort_the_sweep_and_name_the_process_to_close(self):
        result, engine_fake, lines = self._sweep(
            self.model_paths[:4], meminfo=self._sweep_meminfo(8.0, [2.0, 2.0, 2.0, 8.0]),
        )
        self.assertEqual(result["status"], "aborted_contended")
        self.assertEqual(len(result["refusals"]), 3)
        self.assertEqual([entry["available_ram_pre_gib"] for entry in result["refusals"]],
                         [2.0, 2.0, 2.0])
        self.assertEqual(engine_fake.calls, [])
        self.assertTrue(any("browser" in line for line in lines))
        self.assertEqual(self._run_json(result["run_id"])["status"], "aborted_contended")

    def test_a_success_between_two_refusals_resets_the_counter(self):
        result, _, _ = self._sweep(
            self.model_paths[:4], meminfo=self._sweep_meminfo(8.0, [2.0, 8.0, 2.0, 2.0]),
        )
        self.assertNotEqual(result["status"], "aborted_contended")
        self.assertEqual([block["status"] for block in result["models"]],
                         ["refused_contended", "completed", "refused_contended",
                          "refused_contended"])

    def test_a_refused_model_is_retried_on_resume_and_is_not_read_as_done(self):
        first, _, _ = self._sweep(
            self.model_paths[:2], meminfo=self._sweep_meminfo(8.0, [2.0, 2.0]),
        )
        self.assertNotEqual(first["status"], "completed")
        second, engine_fake, _ = self._sweep(
            self.model_paths[:2], meminfo=self._sweep_meminfo(8.0, [8.0, 8.0]),
            resume=True,
        )
        self.assertEqual(second["run_id"], first["run_id"])
        self.assertEqual(len(engine_fake.calls), 2)
        self.assertEqual([block["status"] for block in second["models"]],
                         ["completed", "completed"])


class HashingTests(RunnerTestCase):
    def test_the_full_recorded_set_is_hashed_once_at_preflight(self):
        guard = mock.Mock()
        _, _, _ = self._sweep(
            self.model_paths[:3], patches=[mock.patch.object(runner, "guard_unchanged", guard)],
        )
        guard.assert_called_once()
        entries = guard.call_args[0][1]
        self.assertEqual(len(entries), 3)
        self.assertIs(guard.call_args[0][2], False)

    def test_only_the_models_own_file_is_hashed_per_model(self):
        original = external.sha256_file
        spy = mock.Mock(side_effect=original)
        self._sweep(
            self.model_paths[:3],
            patches=[mock.patch.object(runner.external, "sha256_file", spy)],
        )
        self.assertEqual(spy.call_count, 3)

    def test_a_changed_model_file_aborts_that_model_before_it_is_measured_and_names_both_digests(self):
        run_id = "fixed-run-id"
        model = self.model_paths[0]
        model_dir = self._protocol() / identity.RUNS_DIR / run_id / external.model_id(model)
        model_dir.mkdir(parents=True)
        old = "0" * 64
        (model_dir / checkpoint.MODEL_JSON_NAME).write_text(
            json.dumps({"model_sha256": old}), encoding="utf-8")
        result, engine_fake, _ = self._sweep(
            [model], patches=[mock.patch.object(identity, "mint_run_id",
                                                mock.Mock(return_value=run_id))],
        )
        block = result["models"][0]
        new = external.sha256_file(model)
        self.assertEqual(engine_fake.calls, [])
        self.assertIn(old, block["error"])
        self.assertIn(new, block["error"])
        self.assertNotEqual(block["status"], "completed")

    def test_a_model_whose_file_changed_is_never_silently_measured(self):
        stale = self.model_paths[0]
        run_id = "fixed-run-id"
        model_dir = self._protocol() / identity.RUNS_DIR / run_id / external.model_id(stale)
        model_dir.mkdir(parents=True)
        (model_dir / checkpoint.MODEL_JSON_NAME).write_text(
            json.dumps({"model_sha256": "0" * 64}), encoding="utf-8")
        result, engine_fake, _ = self._sweep(
            self.model_paths[:2],
            patches=[mock.patch.object(identity, "mint_run_id",
                                       mock.Mock(return_value=run_id))],
        )
        self.assertNotEqual(result["models"][0]["status"], "completed")
        self.assertEqual([call["model"].name for call in engine_fake.calls],
                         ["Model-B-Q4_K_M.gguf"])

    def test_force_can_never_bypass_the_guard(self):
        parser = runner.build_parser()
        option_strings = [option for action in parser._actions for option in action.option_strings]
        self.assertNotIn("--force", option_strings)
        guard = mock.Mock()
        self._sweep(self.model_paths[:1],
                    patches=[mock.patch.object(runner, "guard_unchanged", guard)])
        self.assertIs(guard.call_args[0][2], False)


class AbortTests(RunnerTestCase):
    def test_five_consecutive_item_failures_mark_the_model_aborted_after_failures_and_the_sweep_continues(self):
        aborted = {
            "status": "aborted_after_failures",
            "items": [{"task_id": "ifeval-1", "status": "failed"}],
            "items_completed": 1, "items_failed": 1, "error": "aborted after 5 consecutive item failures",
        }
        fake = _FakeEngine(by_model={"Model-B-Q4_K_M.gguf": aborted})
        result, _, _ = self._sweep(self.model_paths[:3], engine_fake=fake)
        self.assertEqual([block["status"] for block in result["models"]],
                         ["completed", "aborted_after_failures", "completed"])
        self.assertEqual(len(fake.calls), 3)

    def test_an_aborted_model_resumes_and_keeps_its_completed_items(self):
        result, _, _ = self._sweep(self.model_paths[:1])
        run_id = result["run_id"]
        model_dir = (self._protocol() / identity.RUNS_DIR / run_id
                     / external.model_id(self.model_paths[0]))
        checkpoint_path = model_dir / checkpoint.CHECKPOINT_NAME
        with checkpoint_path.open("w", encoding="utf-8") as stream:
            stream.write('{"task_id": "ifeval-1", "status": "generated"}\n')
            stream.write('{"task_id": "truncated"\n')
        self._sweep(self.model_paths[:1], resume=True,
                    patches=[mock.patch.object(identity, "mint_run_id",
                                               mock.Mock(return_value=run_id))])
        lines = checkpoint_path.read_text(encoding="utf-8").splitlines()
        self.assertTrue(any("ifeval-1" in line for line in lines))
        self.assertFalse(any("truncated" in line for line in lines))

    def test_one_models_failure_never_stops_the_sweep(self):
        fake = _FakeEngine(by_model={"Model-B-Q4_K_M.gguf": RuntimeError("server died")})
        result, _, _ = self._sweep(self.model_paths[:3], engine_fake=fake)
        self.assertEqual(result["models"][1]["status"], "failed")
        self.assertIn("server died", result["models"][1]["error"])
        self.assertEqual(result["models"][2]["status"], "completed")
        self.assertEqual(len(fake.calls), 3)

    def test_an_engine_value_error_fails_one_model_and_the_next_model_still_runs(self):
        # A corrupt interior checkpoint line makes ``engine.run_one_model`` raise ValueError (its
        # ``completed_task_ids`` call). It fails *that model* loudly and the sweep continues; only a
        # ValueError from the resume path (repair_truncated_tail / resume_or_create) refuses to start.
        fake = _FakeEngine(by_model={"Model-B-Q4_K_M.gguf":
                                     ValueError("Corrupt task checkpoint at line 2")})
        result, _, lines = self._sweep(self.model_paths[:3], engine_fake=fake)
        self.assertEqual(result["models"][1]["status"], "failed")
        self.assertIn("Corrupt task checkpoint at line 2", result["models"][1]["error"])
        self.assertEqual(result["models"][2]["status"], "completed")
        self.assertEqual(len(fake.calls), 3)
        self.assertTrue(any("Corrupt task checkpoint at line 2" in line for line in lines))

    def test_no_model_is_dropped_from_the_artifact_whatever_its_status(self):
        fake = _FakeEngine(by_model={
            "Model-B-Q4_K_M.gguf": {"status": "partial", "items": [{"task_id": "ifeval-1"}],
                                    "items_completed": 1, "items_failed": 0},
            "Model-C-Q4_K_M.gguf": {"status": "failed", "items": [], "items_completed": 0,
                                    "items_failed": 0, "error": "died"},
            "Model-D-Q4_K_M.gguf": {"status": "aborted_after_failures",
                                    "items": [{"task_id": "ifeval-1", "status": "failed"}],
                                    "items_completed": 1, "items_failed": 1},
        })
        result, _, _ = self._sweep(
            self.model_paths[:5],
            engine_fake=fake,
            meminfo=self._sweep_meminfo(8.0, [8.0, 8.0, 8.0, 8.0, 2.0]),
        )
        statuses = {block["model_file"]: block["status"] for block in result["models"]}
        self.assertEqual(statuses, {
            "Model-A-Q4_K_M.gguf": "completed",
            "Model-B-Q4_K_M.gguf": "partial",
            "Model-C-Q4_K_M.gguf": "failed",
            "Model-D-Q4_K_M.gguf": "aborted_after_failures",
            "Model-E-Q4_K_M.gguf": "refused_contended",
        })
        recorded = {entry["model_file"] for entry in self._run_json(result["run_id"])["models"]}
        self.assertEqual(recorded, set(statuses))

    def test_the_cooldown_is_recorded_and_does_not_run_after_the_last_model(self):
        sleep = mock.Mock()
        result, _, _ = self._sweep(
            self.model_paths[:2], patches=[mock.patch.object(runner.time, "sleep", sleep)],
        )
        self.assertEqual(sleep.call_count, 1)
        for block in result["models"]:
            self.assertEqual(block["cooldown_seconds"], 5)


class IdentityTests(RunnerTestCase):
    def test_the_run_id_is_minted_through_the_identity_module(self):
        mint = mock.Mock(return_value="minted-run")
        self._sweep(self.model_paths[:1],
                    patches=[mock.patch.object(identity, "mint_run_id", mint)])
        mint.assert_called_once()
        suite_digest, settings_fp, recorded = mint.call_args[0]
        self.assertEqual(
            suite_digest,
            manifest.suite_digest(manifest.subsample_manifest(self.frozen, self.counts)),
        )
        self.assertEqual(settings_fp, checkpoint.settings_fingerprint(self.settings))
        self.assertEqual(recorded, [])

    def test_the_run_id_is_reused_on_resume_and_not_minted_again(self):
        fake = _FakeEngine(result={"status": "failed", "items": [], "items_completed": 0,
                                   "items_failed": 0, "error": "died"})
        mint = mock.Mock(wraps=identity.mint_run_id)
        first, _, _ = self._sweep(self.model_paths[:1], engine_fake=fake,
                                  patches=[mock.patch.object(identity, "mint_run_id", mint)])
        second, _, _ = self._sweep(self.model_paths[:1], resume=True,
                                   patches=[mock.patch.object(identity, "mint_run_id", mint)])
        self.assertEqual(first["run_id"], second["run_id"])
        self.assertEqual(mint.call_count, 1)

    def test_the_run_id_changes_when_the_item_counts_change(self):
        # a count that actually shrinks a suite's draw, so the two runs measure different item sets
        small = {"ifeval": 1, "mmlu_pro": 1, "bfcl": 1, "bfcl_irrelevance": 1}
        large = dict(self.counts)
        first, _, _ = self._sweep(
            self.model_paths[:1], results_root=self.tmp / "r1",
            settings={**self.settings, "counts": small}, counts=small)
        second, _, _ = self._sweep(
            self.model_paths[:1], results_root=self.tmp / "r2",
            settings={**self.settings, "counts": large}, counts=large)
        self.assertNotEqual(first["run_id"], second["run_id"])
        self.assertNotEqual(first["suite_digest"], second["suite_digest"])

    def test_a_settings_change_mints_a_new_run(self):
        first, _, _ = self._sweep(self.model_paths[:1])
        changed = {**self.settings, "threads": 8}
        second, _, _ = self._sweep(self.model_paths[:1], settings=changed)
        self.assertNotEqual(first["run_id"], second["run_id"])

    def test_the_artifact_lands_under_runs_with_the_run_id_recorded_inside_the_manifest(self):
        result, _, _ = self._sweep(self.model_paths[:1])
        run_id = result["run_id"]
        path = self._protocol() / identity.RUNS_DIR / run_id / "manifest.json"
        self.assertTrue(path.is_file())
        payload = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(payload["run_id"], run_id)
        self.assertEqual(path.parent.name, payload["run_id"])

    def test_the_primary_run_id_is_recorded_once_and_never_rewritten(self):
        first, _, _ = self._sweep(self.model_paths[:1], results_root=self.tmp / "r1")
        second, _, _ = self._sweep(
            self.model_paths[:1], results_root=self.tmp / "r1",
            counts={"ifeval": 3, "mmlu_pro": 1, "bfcl": 1, "bfcl_irrelevance": 1},
            settings={**self.settings, "counts": {"ifeval": 3, "mmlu_pro": 1, "bfcl": 1,
                                                  "bfcl_irrelevance": 1}})
        self.assertNotEqual(first["run_id"], second["run_id"])
        recorded = identity.read_protocol_manifest(self._protocol(self.tmp / "r1"))
        self.assertEqual(recorded.primary_run_id, first["run_id"])

    def test_the_recorded_protocol_version_equals_the_directory_name(self):
        self._sweep(self.model_paths[:1])
        recorded = identity.read_protocol_manifest(self._protocol())
        self.assertEqual(recorded.recorded_protocol_version, manifest.PROTOCOL_VERSION)
        self.assertFalse(recorded.version_disagrees)
        self.assertEqual(recorded.error, "")

    def test_metric_tolerances_are_recorded_as_an_empty_object_with_a_reason(self):
        self._sweep(self.model_paths[:1])
        protocol_manifest = self._protocol() / identity.PROTOCOL_MANIFEST
        payload = json.loads(protocol_manifest.read_text(encoding="utf-8"))
        self.assertEqual(payload["metric_tolerances"], {})
        self.assertTrue(payload.get("metric_tolerances_note"))
        recorded = identity.read_protocol_manifest(self._protocol())
        self.assertEqual(recorded.metric_tolerances, ())
        self.assertEqual(recorded.error, "")

    def test_the_run_manifest_carries_the_suite_digest_and_the_comparable_group(self):
        result, _, _ = self._sweep(self.model_paths[:1])
        payload = json.loads(
            (self._protocol() / identity.RUNS_DIR / result["run_id"] / "manifest.json")
            .read_text(encoding="utf-8"))
        self.assertEqual(payload["suite_digest"], result["suite_digest"])
        self.assertEqual(payload["comparable_group"], result["comparable_group"])
        self.assertEqual(payload["settings_fingerprint"], result["settings_fingerprint"])
        for field in ("run_id", "manifest_digest", "settings", "models", "counts", "started_at"):
            self.assertIn(field, payload)

    def test_a_resumed_run_keeps_its_recorded_run_id(self):
        fake = _FakeEngine(result={"status": "failed", "items": [], "items_completed": 0,
                                   "items_failed": 0, "error": "died"})
        first, _, _ = self._sweep(self.model_paths[:1], engine_fake=fake)
        second, _, _ = self._sweep(self.model_paths[:1], resume=True)
        self.assertEqual(first["run_id"], second["run_id"])


class PreflightTests(RunnerTestCase):
    def test_preflight_refuses_when_the_frozen_items_are_absent_and_names_the_fetch_command(self):
        absent = self.tmp / "absent" / "items.jsonl"
        patches = self._base_patches(_FakeEngine(), [_meminfo(8.0)])
        patches.append(mock.patch.object(runner.manifest, "ITEMS_PATH", absent))
        self._apply(patches)
        run_json_path = self.results_root / "capability/runs/x/run.json"
        with self.assertRaises(run_clean_baseline.RunError) as caught:
            runner.preflight(self.model_paths[:1], self.frozen, run_json_path,
                             progress=lambda message: None, settings=self.settings, run_id="x")
        self.assertIn("fetch_capability_suite_data.py --download", str(caught.exception))

    def test_preflight_refuses_below_the_free_disk_floor(self):
        patches = self._base_patches(_FakeEngine(), [_meminfo(8.0)])
        usage = mock.Mock(return_value=type("Usage", (), {"free": 1024 ** 3})())
        patches.append(mock.patch.object(runner.shutil, "disk_usage", usage))
        self._apply(patches)
        run_json_path = self.results_root / "capability/runs/x/run.json"
        with self.assertRaises(run_clean_baseline.RunError):
            runner.preflight(self.model_paths[:1], self.frozen, run_json_path,
                             progress=lambda message: None, settings=self.settings, run_id="x")

    def test_preflight_prints_the_sample_sizes_the_suite_digest_and_the_token_budget(self):
        patches = self._base_patches(_FakeEngine(), [_meminfo(8.0)])
        self._apply(patches)
        run_json_path = self.results_root / "capability/runs/x/run.json"
        lines = []
        readings = runner.preflight(self.model_paths[:1], self.frozen, run_json_path,
                                    progress=lines.append, settings=self.settings, run_id="x")
        text = "\n".join(lines)
        self.assertIn("ifeval", text)
        self.assertIn(manifest.suite_digest(self.frozen), text)
        self.assertIn("token budget[ifeval]: 1024", text)
        self.assertEqual(readings["available_gib"], 8.0)
        self.assertIsNotNone(readings["disk_free_bytes"])

    def test_a_dry_run_writes_nothing(self):
        patches = self._base_patches(_FakeEngine(), [_meminfo(8.0)])
        patches.append(mock.patch.object(runner, "discover_models",
                                         mock.Mock(return_value=tuple(self.model_paths[:1]))))
        self._apply(patches)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = runner.main(["--dry-run", "--models", self.model_paths[0].name,
                                "--results-root", str(self.results_root)])
        self.assertEqual(code, 0, err.getvalue())
        self.assertFalse(self.results_root.exists())

    def test_the_runner_is_invocable_as_a_script(self):
        # Task 8's documented command is ``python3 scripts/capability_suite/runner.py``: the
        # module must bootstrap its own package path. ``--help`` is deterministic and does not
        # depend on whether the frozen tree exists yet.
        script = SCRIPTS / "capability_suite" / "runner.py"
        completed = subprocess.run([sys.executable, str(script), "--help"],
                                   capture_output=True, text=True, cwd=str(self.tmp))
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn("usage", completed.stdout.lower())

    def test_the_absent_frozen_items_refusal_names_the_fetch_command(self):
        # driven by an explicitly absent path, so it is deterministic once the real tree exists
        absent = self.tmp / "absent"
        patches = self._base_patches(_FakeEngine(), [_meminfo(8.0)])
        patches.append(mock.patch.object(runner.manifest, "MANIFEST_PATH",
                                         absent / "manifest.json"))
        patches.append(mock.patch.object(runner.manifest, "ITEMS_PATH", absent / "items.jsonl"))
        patches.append(mock.patch.object(runner, "discover_models",
                                         mock.Mock(return_value=tuple(self.model_paths[:1]))))
        self._apply(patches)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = runner.main(["--dry-run", "--all", "--results-root", str(self.results_root)])
        self.assertEqual(code, 2)
        self.assertIn("fetch_capability_suite_data.py --download", err.getvalue())


class ProvenanceTests(RunnerTestCase):
    def test_a_subset_sweep_records_the_other_models_provenance_unchanged(self):
        failed = _FakeEngine(result={"status": "failed", "items": [], "items_completed": 0,
                                     "items_failed": 0, "error": "died"})
        first, _, _ = self._sweep(self.model_paths[:3], engine_fake=failed)
        recorded = {entry["model_file"] for entry in self._run_json(first["run_id"])["models"]}
        self.assertEqual(recorded, {path.name for path in self.model_paths[:3]})
        self._sweep(self.model_paths[:1], resume=True)
        recorded = {entry["model_file"] for entry in self._run_json(first["run_id"])["models"]}
        self.assertEqual(recorded, {path.name for path in self.model_paths[:3]})

    def test_a_run_never_rewrites_an_artifact_outside_its_own_run_directory(self):
        other_run = self._protocol() / identity.RUNS_DIR / "other-run"
        other_run.mkdir(parents=True)
        (other_run / "manifest.json").write_text('{"run_id": "other-run"}', encoding="utf-8")
        before_tasks = _snapshot(self.tasks_dir)
        before_other = _snapshot(other_run)
        result, _, _ = self._sweep(self.model_paths[:1])
        self.assertEqual(_snapshot(self.tasks_dir), before_tasks)
        self.assertEqual(_snapshot(other_run), before_other)
        run_dir = self._protocol() / identity.RUNS_DIR / result["run_id"]
        self.assertTrue(run_dir.is_dir())
        self.assertTrue((self._protocol() / identity.PROTOCOL_MANIFEST).is_file())

    def test_every_request_the_runner_makes_goes_to_the_loopback_server(self):
        urls = []

        def record(request, *arguments, **keywords):
            urls.append(getattr(request, "full_url", str(request)))
            raise RuntimeError("no real server in this test")

        engine_fake = _FakeEngine()
        patches = [
            mock.patch.object(runner.engine, "run_one_model", engine.run_one_model),
            mock.patch.object(runner.telemetry, "read_meminfo", mock.Mock(return_value=_meminfo(8.0))),
            mock.patch.object(runner.time, "sleep", mock.Mock()),
            mock.patch.object(runner.manifest, "MANIFEST_PATH", self.manifest_path),
            mock.patch.object(runner.manifest, "ITEMS_PATH", self.items_path),
            mock.patch.object(engine, "ServerSession", _FakeSession),
            mock.patch.object(engine, "PidSampler", _FakeSampler),
            mock.patch.object(engine, "cpu_temperature_c", mock.Mock(return_value=(40.0, "sensor"))),
            mock.patch.object(engine.external, "reserve_port", mock.Mock(return_value=12345)),
            mock.patch.object(engine.worker, "urlopen", record),
        ]
        self._apply(patches)
        runner.run_sweep(self.model_paths[:1], self.frozen, self.settings, self.counts,
                         self.results_root, resume=False, progress=lambda message: None)
        self.assertTrue(urls)
        self.assertTrue(all(url.startswith("http://127.0.0.1:") for url in urls), urls)

    def test_the_capability_suite_module_graph_loads_only_standard_library_modules(self):
        import capability_suite.runner  # noqa: F401  (the graph is what is under test)
        offenders = []
        for name, module in list(sys.modules.items()):
            if name.split(".")[0] in sys.stdlib_module_names:
                continue
            origin = getattr(module, "__file__", None)
            if not origin:
                continue
            path = Path(origin).resolve()
            if SCRIPTS not in path.parents:
                offenders.append(f"{name} -> {path}")
        self.assertEqual(offenders, [])

    def test_importing_the_runner_opens_no_socket(self):
        code = (
            "import socket\n"
            "def _refuse(*a, **k):\n"
            "    raise AssertionError('a socket was opened')\n"
            "socket.socket.connect = _refuse\n"
            "socket.create_connection = _refuse\n"
            "import capability_suite.runner\n"
            "capability_suite.runner.build_parser()\n"
            "print('ok')\n"
        )
        environment = {**os.environ, "PYTHONPATH": str(SCRIPTS)}
        completed = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                                   env=environment)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn("ok", completed.stdout)


class SamplingOverrideTests(RunnerTestCase):
    def test_the_per_model_table_names_exactly_the_two_models(self):
        self.assertEqual(
            set(runner.PER_MODEL_SAMPLING),
            {"jamba-reasoning-3b-Q4_K_M.gguf", "LFM2.5-1.2B-Thinking-Q4_K_M.gguf"},
        )
        for sampling in runner.PER_MODEL_SAMPLING.values():
            self.assertEqual(sampling, {"temperature": 0.1, "top_k": 50,
                                        "repetition_penalty": 1.05})

    def test_a_named_model_gets_the_override_and_an_unnamed_model_gets_no_key(self):
        settings = {"context": 4096, "threads": 4}
        named = runner.effective_settings("LFM2.5-1.2B-Thinking-Q4_K_M.gguf", settings)
        self.assertEqual(named["sampling"],
                         {"temperature": 0.1, "top_k": 50, "repetition_penalty": 1.05})
        unnamed = runner.effective_settings("Some-Other-Model.gguf", settings)
        self.assertNotIn("sampling", unnamed)

    def test_the_base_settings_never_carry_sampling(self):
        args = runner.build_parser().parse_args(["--all"])
        self.assertNotIn("sampling", runner.build_settings(args, self.counts))

    def test_an_unnamed_model_fingerprints_identically_to_before_the_ruling(self):
        settings = {"context": 4096, "threads": 4, "counts": dict(self.counts)}
        effective = runner.effective_settings("Some-Other-Model.gguf", settings)
        self.assertEqual(checkpoint.settings_fingerprint(effective),
                         checkpoint.settings_fingerprint(settings))

    def test_the_same_effective_settings_drive_the_argv_the_record_and_the_resume_key(self):
        model = self.cache / "jamba-reasoning-3b-Q4_K_M.gguf"
        model.write_bytes(b"model")
        result, engine_fake, _ = self._sweep([model])
        call = engine_fake.calls[0]
        sampling = call["settings"]["sampling"]
        self.assertEqual(sampling, {"temperature": 0.1, "top_k": 50,
                                    "repetition_penalty": 1.05})
        # the recorded item fingerprint is the ResumeKey's, and the ResumeKey's is the settings'
        self.assertEqual(call["key"].settings_fingerprint,
                         checkpoint.settings_fingerprint(call["settings"]))
        argv = server.llama_server_command(model, "alias", 8080, 4096, 4, sampling=sampling)
        self.assertEqual(argv[argv.index("--temp") + 1], "0.1")
        self.assertEqual(argv.count("--temp"), 1)

    def test_a_named_model_never_resumes_across_two_sampling_configurations(self):
        model = self.cache / "jamba-reasoning-3b-Q4_K_M.gguf"
        model.write_bytes(b"model")
        run_id = "fixed-run-id"
        with mock.patch.object(identity, "mint_run_id", mock.Mock(return_value=run_id)):
            self._sweep([model])
            # the first run recorded the override fingerprint in model.json
            model_json = (self._protocol() / identity.RUNS_DIR / run_id
                          / external.model_id(model) / checkpoint.MODEL_JSON_NAME)
            recorded = json.loads(model_json.read_text(encoding="utf-8"))
            self.assertEqual(
                recorded["settings_fingerprint"],
                checkpoint.settings_fingerprint(runner.effective_settings(model, self.settings)),
            )
            # resume without the override: the recorded fingerprint no longer matches, so it
            # is refused rather than blended
            with self.assertRaises(ValueError):
                self._sweep(
                    [model], resume=True,
                    patches=[mock.patch.object(runner, "effective_settings",
                                               lambda path, base: dict(base))],
                )


class ServerFlagsOverrideTests(RunnerTestCase):
    """R64 generalised: the per-model server-flags seam, keyed by model file name."""

    def test_the_per_model_table_names_exactly_the_two_models(self):
        self.assertEqual(
            set(runner.PER_MODEL_SERVER_FLAGS),
            {"jamba-reasoning-3b-Q4_K_M.gguf", "Ministral-3-3B-Reasoning-2512-Q4_K_M.gguf"},
        )
        for flags in runner.PER_MODEL_SERVER_FLAGS.values():
            self.assertEqual(tuple(flags), ("--reasoning-format", "none"))

    def test_a_named_model_gets_the_flags_and_an_unnamed_model_gets_no_key(self):
        settings = {"context": 4096, "threads": 4}
        named = runner.effective_settings("Ministral-3-3B-Reasoning-2512-Q4_K_M.gguf", settings)
        self.assertEqual(list(named["server_flags"]), ["--reasoning-format", "none"])
        unnamed = runner.effective_settings("Some-Other-Model.gguf", settings)
        self.assertNotIn("server_flags", unnamed)

    def test_the_base_settings_never_carry_server_flags(self):
        args = runner.build_parser().parse_args(["--all"])
        self.assertNotIn("server_flags", runner.build_settings(args, self.counts))

    def test_an_unnamed_model_fingerprints_identically_to_before_the_ruling(self):
        settings = {"context": 4096, "threads": 4, "counts": dict(self.counts)}
        effective = runner.effective_settings("Some-Other-Model.gguf", settings)
        self.assertEqual(checkpoint.settings_fingerprint(effective),
                         checkpoint.settings_fingerprint(settings))

    def test_the_two_named_models_fingerprint_differently_from_their_pre_fix_value(self):
        base = {"context": 4096, "threads": 4, "counts": dict(self.counts)}
        jamba_pre = {**base, "sampling": {"temperature": 0.1, "top_k": 50,
                                          "repetition_penalty": 1.05}}
        for name, pre in (
            ("jamba-reasoning-3b-Q4_K_M.gguf", jamba_pre),
            ("Ministral-3-3B-Reasoning-2512-Q4_K_M.gguf", dict(base)),
        ):
            effective = runner.effective_settings(name, base)
            self.assertNotEqual(checkpoint.settings_fingerprint(effective),
                                checkpoint.settings_fingerprint(pre), name)

    def test_the_same_effective_settings_drive_the_argv_and_the_resume_key(self):
        model = self.cache / "Ministral-3-3B-Reasoning-2512-Q4_K_M.gguf"
        model.write_bytes(b"model")
        _, engine_fake, _ = self._sweep([model])
        call = engine_fake.calls[0]
        flags = call["settings"]["server_flags"]
        self.assertEqual(list(flags), ["--reasoning-format", "none"])
        self.assertEqual(call["key"].settings_fingerprint,
                         checkpoint.settings_fingerprint(call["settings"]))
        argv = server.llama_server_command(model, "alias", 8080, 4096, 4, server_flags=flags)
        self.assertEqual(argv[-2:], ["--reasoning-format", "none"])
        self.assertEqual(argv.count("--reasoning-format"), 1)

    def test_a_named_model_never_resumes_across_two_server_flag_configurations(self):
        model = self.cache / "Ministral-3-3B-Reasoning-2512-Q4_K_M.gguf"
        model.write_bytes(b"model")
        run_id = "fixed-run-id"
        with mock.patch.object(identity, "mint_run_id", mock.Mock(return_value=run_id)):
            self._sweep([model])
            model_json = (self._protocol() / identity.RUNS_DIR / run_id
                          / external.model_id(model) / checkpoint.MODEL_JSON_NAME)
            recorded = json.loads(model_json.read_text(encoding="utf-8"))
            self.assertEqual(
                recorded["settings_fingerprint"],
                checkpoint.settings_fingerprint(runner.effective_settings(model, self.settings)),
            )
            with self.assertRaises(ValueError):
                self._sweep(
                    [model], resume=True,
                    patches=[mock.patch.object(runner, "effective_settings",
                                               lambda path, base: dict(base))],
                )


class SubsampleIntegrationTests(RunnerTestCase):
    """R72: a shrunk count runs only the drawn tasks, and the plan prints the drawn counts."""

    def _small(self):
        counts = {"ifeval": 1, "mmlu_pro": 5, "bfcl": 1, "bfcl_irrelevance": 1}
        return counts, {**self.settings, "counts": counts}

    def test_a_shrunk_count_run_builds_only_the_drawn_tasks(self):
        counts, settings = self._small()
        result, engine_fake, lines = self._sweep(
            self.model_paths[:1], counts=counts, settings=settings)
        tasks = engine_fake.calls[0]["tasks"]
        # ifeval draws 1 of its frozen 2; mmlu_pro's count exceeds its single frozen item
        self.assertEqual(len(tasks), 4)
        self.assertEqual(sorted(task["suite"] for task in tasks),
                         ["bfcl", "bfcl", "ifeval", "mmlu_pro"])
        self.assertIn("n[ifeval]: 1", "\n".join(lines))

    def test_the_run_manifest_records_the_drawn_counts_not_the_requested_ones(self):
        counts, settings = self._small()
        result, _, _ = self._sweep(self.model_paths[:1], counts=counts, settings=settings)
        payload = json.loads(
            (self._protocol() / identity.RUNS_DIR / result["run_id"] / "manifest.json")
            .read_text(encoding="utf-8"))
        self.assertEqual(payload["counts"],
                         {"ifeval": 1, "mmlu_pro": 1, "bfcl": 1, "bfcl_irrelevance": 1})
        self.assertEqual(payload["settings"]["counts"], counts)

    def test_the_digest_is_computed_from_the_same_item_set_the_tasks_came_from(self):
        counts, settings = self._small()
        result, engine_fake, _ = self._sweep(
            self.model_paths[:1], counts=counts, settings=settings)
        subsampled = manifest.subsample_manifest(self.frozen, counts)
        self.assertEqual(result["suite_digest"], manifest.suite_digest(subsampled))
        drawn = {item["id"] for item in subsampled["items"]}
        self.assertEqual({task["id"] for task in engine_fake.calls[0]["tasks"]}, drawn)


class EmptyModelSetTests(RunnerTestCase):
    def test_an_empty_sweep_is_a_refusal_that_writes_nothing(self):
        self._apply(self._base_patches(_FakeEngine(), [_meminfo(8.0)]))
        with self.assertRaises(run_clean_baseline.RunError):
            runner.run_sweep([], self.frozen, self.settings, self.counts, self.results_root,
                             resume=False, progress=lambda message: None)
        self.assertFalse(self.results_root.exists())

    def test_main_over_zero_models_exits_two_and_writes_no_primary_run_id(self):
        patches = self._base_patches(_FakeEngine(), [_meminfo(8.0)])
        patches.append(mock.patch.object(runner, "discover_models", mock.Mock(return_value=())))
        self._apply(patches)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = runner.main(["--all", "--results-root", str(self.results_root)])
        self.assertEqual(code, 2, err.getvalue())
        self.assertFalse(self.results_root.exists())
        self.assertFalse((self._protocol() / identity.PROTOCOL_MANIFEST).exists())


class PerModelFilesystemTests(RunnerTestCase):
    def test_a_missing_model_file_is_recorded_and_the_sweep_continues(self):
        original = external.sha256_file

        def fake(path):
            if Path(path).name == "Model-A-Q4_K_M.gguf":
                raise FileNotFoundError(str(path))
            return original(path)

        result, engine_fake, _ = self._sweep(
            self.model_paths[:2],
            patches=[mock.patch.object(runner.external, "sha256_file", side_effect=fake)])
        self.assertEqual(result["models"][0]["status"], "failed")
        self.assertIn("Model-A-Q4_K_M.gguf", result["models"][0]["error"])
        self.assertEqual(result["models"][0]["available_ram_pre_gib"], 8.0)
        self.assertEqual([call["model"].name for call in engine_fake.calls],
                         ["Model-B-Q4_K_M.gguf"])

    def test_an_unwritable_model_directory_is_recorded_and_the_sweep_continues(self):
        real = checkpoint.resume_or_create

        def fake(path, expected, *, what):
            if what == external.model_id(self.model_paths[0]):
                raise PermissionError("read-only file system")
            return real(path, expected, what=what)

        result, engine_fake, _ = self._sweep(
            self.model_paths[:2],
            patches=[mock.patch.object(runner.checkpoint, "resume_or_create",
                                       side_effect=fake)])
        self.assertEqual(result["models"][0]["status"], "failed")
        self.assertIn("read-only file system", result["models"][0]["error"])
        self.assertEqual([call["model"].name for call in engine_fake.calls],
                         ["Model-B-Q4_K_M.gguf"])

    def test_a_mismatched_resume_stays_a_refusal_to_start(self):
        with mock.patch.object(runner.checkpoint, "resume_or_create",
                               mock.Mock(side_effect=ValueError(
                                   "Cannot resume m: manifest_digest differs from the saved run"))):
            with self.assertRaises(ValueError):
                self._sweep(self.model_paths[:1])


class ExitCodeTests(RunnerTestCase):
    def _main(self, engine_fake, meminfo, argv_extra=()):
        patches = self._base_patches(engine_fake, meminfo)
        patches.append(mock.patch.object(runner, "discover_models",
                                         mock.Mock(return_value=tuple(self.model_paths[:2]))))
        self._apply(patches)
        arguments = ["--models", self.model_paths[0].name, "--models", self.model_paths[1].name,
                     "--results-root", str(self.results_root), *argv_extra]
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            return runner.main(arguments), err.getvalue()

    def test_a_fully_clean_sweep_exits_zero(self):
        code, _ = self._main(_FakeEngine(), [_meminfo(8.0)] * 3)
        self.assertEqual(code, 0)

    def test_a_model_with_non_consecutive_item_failures_exits_one(self):
        # R70: status is "completed" but two items failed, so the exit code must be 1
        block = {"status": "completed", "items_completed": 3, "items_failed": 2,
                 "items": [{"task_id": "a"}, {"task_id": "b", "status": "failed"},
                           {"task_id": "c", "status": "failed"}]}
        code, _ = self._main(_FakeEngine(result=block), [_meminfo(8.0)] * 3)
        self.assertEqual(code, 1)

    def test_a_refused_model_exits_one(self):
        code, _ = self._main(_FakeEngine(), [_meminfo(8.0), _meminfo(2.0), _meminfo(8.0)])
        self.assertEqual(code, 1)

    def test_an_aborted_model_exits_one(self):
        aborted = {"status": "aborted_after_failures", "items": [], "items_completed": 0,
                   "items_failed": 0}
        code, _ = self._main(_FakeEngine(result=aborted), [_meminfo(8.0)] * 3)
        self.assertEqual(code, 1)

    def test_an_engine_value_error_exits_one_not_two(self):
        # a corrupt checkpoint is a *failed model*, so the sweep exits 1 and keeps going; only a
        # resume-path ValueError is a refusal to start (exit 2)
        fake = _FakeEngine(by_model={"Model-A-Q4_K_M.gguf":
                                     ValueError("Corrupt task checkpoint at line 2")})
        code, _ = self._main(fake, [_meminfo(8.0)] * 3)
        self.assertEqual(code, 1)


class DryRunIdentityTests(RunnerTestCase):
    """The dry run must describe the run it would actually start."""

    def _small_counts(self):
        return {"ifeval": 1, "mmlu_pro": 1, "bfcl": 1, "bfcl_irrelevance": 1}

    def _dry_run(self, *extra):
        patches = self._base_patches(_FakeEngine(), [_meminfo(8.0)])
        patches.append(mock.patch.object(
            runner, "discover_models", mock.Mock(return_value=tuple(self.model_paths[:1]))))
        self._apply(patches)
        argv = ["--dry-run", "--models", self.model_paths[0].name,
                "--results-root", str(self.results_root), "--cooldown", "5",
                "--ifeval-items", "1", "--mmlu-pro-items", "1", "--bfcl-items", "1",
                "--bfcl-irrelevance-items", "1", *extra]
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = runner.main(argv)
        return code, out.getvalue()

    def test_the_dry_run_names_the_run_the_real_sweep_would_start(self):
        code, text = self._dry_run()
        self.assertEqual(code, 0, text)
        printed = [line for line in text.splitlines()
                   if line.startswith("run_id: ")][0].split(": ", 1)[1]
        self.assertFalse(self.results_root.exists())
        counts = self._small_counts()
        result, _, _ = self._sweep(self.model_paths[:1], counts=counts,
                                   settings={**self.settings, "counts": counts})
        self.assertEqual(result["run_id"], printed)
        self.assertIn(f"suite_digest: {result['suite_digest']}", text)

    def test_a_resumed_dry_run_names_the_run_it_would_resume(self):
        counts = self._small_counts()
        failed = _FakeEngine(result={"status": "failed", "items": [], "items_completed": 0,
                                     "items_failed": 0, "error": "died"})
        first, _, _ = self._sweep(self.model_paths[:1], counts=counts,
                                  settings={**self.settings, "counts": counts},
                                  engine_fake=failed)
        self.assertNotEqual(first["status"], "completed")
        code, text = self._dry_run("--resume")
        self.assertEqual(code, 0, text)
        self.assertIn(f"run_id: {first['run_id']}", text)


class _ArtifactWritingEngine(_FakeEngine):
    """A fake engine that leaves the artifacts the pilot report reads behind."""

    def __call__(self, model, tasks, run_dir, settings, key, run_id, *,
                 consecutive_failure_limit, progress=print, available_ram_pre_gib=None):
        block = super().__call__(model, tasks, run_dir, settings, key, run_id,
                                 consecutive_failure_limit=consecutive_failure_limit,
                                 progress=progress,
                                 available_ram_pre_gib=available_ram_pre_gib)
        directory = Path(run_dir)
        (directory / "model.json").write_text(
            json.dumps({"model_file": Path(model).name}), encoding="utf-8")
        with (directory / "items.jsonl").open("w", encoding="utf-8") as stream:
            for task in tasks:
                stream.write(json.dumps({
                    "task_id": task["id"], "suite": task["suite"], "status": "generated",
                    "prompt_tokens": 100, "completion_tokens": 200,
                    "prompt_tokens_per_second": 50.0,
                    "generation_tokens_per_second": 10.0,
                    "correct": True if task["suite"] == "mmlu_pro" else None,
                    "failure_type": None if task["suite"] == "mmlu_pro" else "awaiting_scorer",
                }) + "\n")
        return block


class PilotReportWiringTests(RunnerTestCase):
    """The ``--pilot-report`` flag writes the report beside the protocol manifest (Task 8)."""

    def _pilot_main(self, engine_fake=None):
        counts = {"ifeval": 2, "mmlu_pro": 1, "bfcl": 1, "bfcl_irrelevance": 1}
        patches = self._base_patches(engine_fake or _ArtifactWritingEngine(),
                                     [_meminfo(8.0)] * 2)
        patches.append(mock.patch.object(
            runner, "discover_models", mock.Mock(return_value=tuple(self.model_paths[:1]))))
        self._apply(patches)
        arguments = ["--models", self.model_paths[0].name,
                     "--results-root", str(self.results_root),
                     "--ifeval-items", "2", "--mmlu-pro-items", "1", "--bfcl-items", "1",
                     "--bfcl-irrelevance-items", "1", "--pilot-report"]
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = runner.main(arguments)
        return code, out.getvalue(), counts

    def test_the_pilot_report_is_written_beside_the_protocol_manifest(self):
        code, text, _ = self._pilot_main()
        self.assertEqual(code, 0, text)
        protocol = self._protocol()
        pilot_path = protocol / "pilot.json"
        self.assertTrue(pilot_path.is_file())
        document = json.loads(pilot_path.read_text(encoding="utf-8"))
        run_id = document["runs"][0]["run_id"]
        artifact = (protocol / identity.RUNS_DIR / run_id
                    / external.model_id(self.model_paths[0]) / "items.jsonl")
        self.assertTrue(artifact.is_file())
        self.assertEqual(document["runs"][0]["models"][0]["model_file"],
                         self.model_paths[0].name)

    def test_without_the_flag_no_pilot_report_is_written(self):
        counts = {"ifeval": 2, "mmlu_pro": 1, "bfcl": 1, "bfcl_irrelevance": 1}
        patches = self._base_patches(_ArtifactWritingEngine(), [_meminfo(8.0)] * 2)
        patches.append(mock.patch.object(
            runner, "discover_models", mock.Mock(return_value=tuple(self.model_paths[:1]))))
        self._apply(patches)
        with contextlib.redirect_stdout(io.StringIO()):
            code = runner.main(["--models", self.model_paths[0].name,
                                "--results-root", str(self.results_root),
                                "--ifeval-items", "2", "--mmlu-pro-items", "1",
                                "--bfcl-items", "1", "--bfcl-irrelevance-items", "1"])
        self.assertEqual(code, 0)
        self.assertFalse((self._protocol() / "pilot.json").exists())


if __name__ == "__main__":
    unittest.main(verbosity=1)
