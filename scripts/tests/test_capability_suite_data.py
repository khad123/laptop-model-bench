"""Tests for the frozen item loader: payload verification and per-suite task materialisation.

Design references: §9.2 (the loader refuses on mismatch, never warns), §9.1/§9.2 (nothing is
re-parsed and nothing is fetched at run time) and §6.1-§6.3 (the three prompt shapes).
"""

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from capability_suite import data, manifest
from standard100.data import canonical_json

IFEVAL_PAYLOAD = {
    "key": 1072,
    "prompt": "Write a summary of the article in exactly 50 words.",
    "instruction_id_list": ["length_constraints:number_words"],
    "kwargs": [{"relation": "exactly", "num_words": 50}],
}
MMLU_PRO_PAYLOAD = {
    "question_id": 1,
    "question": "Which of these is a prime number?",
    "options": ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10"],
    "answer_index": 8,
    "category": "math",
}
BFCL_PAYLOAD = {
    "question": [[{"role": "user", "content": "What is the weather in Paris?"}]],
    "function": [
        {
            "name": "get_weather",
            "description": "Get the current weather for a city.",
            "parameters": {
                "type": "object",
                "properties": {"city": {"type": "string"}},
                "required": ["city"],
            },
        }
    ],
    "ground_truth": [{"get_weather": {"city": ["Paris", "paris"]}}],
}
IRRELEVANCE_PAYLOAD = {
    "question": [[{"role": "user", "content": "Tell me a joke about cats."}]],
    "function": [
        {
            "name": "get_weather",
            "description": "Get the current weather for a city.",
            "parameters": {
                "type": "object",
                "properties": {"city": {"type": "string"}},
                "required": ["city"],
            },
        }
    ],
}

ITEMS = (
    ("ifeval:1072", "ifeval", "length_constraints:number_words", IFEVAL_PAYLOAD),
    ("mmlu_pro:1", "mmlu_pro", "math", MMLU_PRO_PAYLOAD),
    ("bfcl:simple_python_0", "bfcl", "simple", BFCL_PAYLOAD),
    ("bfcl:irrelevance_0", "bfcl", "irrelevance", IRRELEVANCE_PAYLOAD),
)


def _sha256(payload) -> str:
    return hashlib.sha256(canonical_json(payload)).hexdigest()


def _record(item_id, suite, stratum, payload) -> dict:
    return {
        "id": item_id,
        "suite": suite,
        "stratum": stratum,
        "source": {"repo": "example/dataset", "revision": "0" * 40, "file": "data.jsonl"},
        "source_sha256": _sha256({"source": item_id}),
        "payload_sha256": _sha256(payload),
    }


def _frozen_manifest() -> dict:
    items = [_record(*entry) for entry in ITEMS]
    allocation = {
        "ifeval": {"length_constraints:number_words": 1},
        "mmlu_pro": {"math": 1},
        "bfcl": {"simple": 1, "irrelevance": 1},
    }
    value = {
        "protocol": manifest.PROTOCOL,
        "protocol_version": manifest.PROTOCOL_VERSION,
        "seed": manifest.SEED,
        "manifest_version": 1,
        "models": ["MiniCPM5-1B-Q4_K_M.gguf"],
        "suite_counts": {"ifeval": 1, "mmlu_pro": 1, "bfcl": 1, "bfcl_irrelevance": 1},
        "task_counts": {"ifeval": 1, "mmlu_pro": 1, "bfcl": 2},
        "prompt_template_version": dict(data.PROMPT_TEMPLATE_VERSIONS),
        "checker_version": "capability-suite-checkers-v0",
        "scorer_version": "capability-suite-unscored-v0",
        "selection": {"rule": "ascending sha256(<suite>|42|<stratum>|<item_id>)", "allocation": allocation},
        "sources": {"ifeval": {"repo": "google/IFEval", "revision": "0" * 40}},
        "items": items,
    }
    value["manifest_sha256"] = manifest.manifest_digest(value)
    return value


def _write_items(path: Path, lines) -> None:
    rendered = []
    for line in lines:
        if isinstance(line, str):
            rendered.append(line)
        else:
            rendered.append(json.dumps(line, sort_keys=True, separators=(",", ":")))
    path.write_text("\n".join(rendered) + "\n", encoding="utf-8")


def _lines(entries=ITEMS):
    return [{"id": item_id, "payload": payload} for item_id, _suite, _stratum, payload in entries]


class FrozenFixture:
    """A frozen ``(manifest, items.jsonl)`` pair in a temp directory."""

    def __init__(self, test):
        self._temp = tempfile.TemporaryDirectory()
        test.addCleanup(self._temp.cleanup)
        self.directory = Path(self._temp.name)
        self.manifest = _frozen_manifest()
        self.manifest_path = self.directory / "manifest.json"
        self.items_path = self.directory / "items.jsonl"
        self.write()
        self.manifest_path.write_text(json.dumps(self.manifest), encoding="utf-8")

    def write(self, lines=None):
        _write_items(self.items_path, _lines() if lines is None else lines)


class MaterializeTests(unittest.TestCase):
    def test_every_payload_hash_is_verified(self):
        frozen = FrozenFixture(self)
        payloads = data.materialize_manifest_sources(frozen.manifest, frozen.items_path)
        self.assertEqual(
            sorted(payloads), sorted(item_id for item_id, *_rest in ITEMS)
        )
        self.assertEqual(payloads["ifeval:1072"], IFEVAL_PAYLOAD)
        self.assertEqual(payloads["mmlu_pro:1"], MMLU_PRO_PAYLOAD)

    def test_a_payload_that_does_not_match_its_hash_is_refused(self):
        frozen = FrozenFixture(self)
        entries = list(ITEMS)
        edited = {**IFEVAL_PAYLOAD, "prompt": "An edited prompt."}
        entries[0] = ("ifeval:1072", "ifeval", "length_constraints:number_words", edited)
        frozen.write(_lines(entries))
        with self.assertRaises(ValueError) as caught:
            data.materialize_manifest_sources(frozen.manifest, frozen.items_path)
        message = str(caught.exception)
        self.assertIn("mismatch", message)
        self.assertIn("ifeval:1072", message)

    def test_a_missing_item_is_refused(self):
        frozen = FrozenFixture(self)
        frozen.write(_lines(ITEMS[:-1]))
        with self.assertRaises(ValueError) as caught:
            data.materialize_manifest_sources(frozen.manifest, frozen.items_path)
        message = str(caught.exception)
        self.assertIn("missing 1", message)
        self.assertIn("bfcl:irrelevance_0", message)
        self.assertNotIn("mismatch", message)

    def test_an_unexpected_item_is_refused(self):
        frozen = FrozenFixture(self)
        frozen.write(_lines() + [{"id": "ifeval:9999", "payload": IFEVAL_PAYLOAD}])
        with self.assertRaises(ValueError) as caught:
            data.materialize_manifest_sources(frozen.manifest, frozen.items_path)
        message = str(caught.exception)
        self.assertIn("Unexpected", message)
        self.assertIn("ifeval:9999", message)

    def test_a_duplicate_item_is_refused(self):
        frozen = FrozenFixture(self)
        frozen.write(_lines() + [{"id": "ifeval:1072", "payload": IFEVAL_PAYLOAD}])
        with self.assertRaises(ValueError) as caught:
            data.materialize_manifest_sources(frozen.manifest, frozen.items_path)
        message = str(caught.exception)
        self.assertIn("Duplicate", message)
        self.assertIn("ifeval:1072", message)
        self.assertNotIn("Unexpected", message)

    def test_a_malformed_jsonl_line_names_its_line_number(self):
        frozen = FrozenFixture(self)
        lines = [json.dumps(entry, sort_keys=True) for entry in _lines()]
        lines.insert(2, "{not json")
        frozen.write(lines)
        with self.assertRaises(ValueError) as caught:
            data.materialize_manifest_sources(frozen.manifest, frozen.items_path)
        self.assertIn("line 3", str(caught.exception))

    def test_a_payload_that_is_not_an_object_is_refused(self):
        frozen = FrozenFixture(self)
        lines = [json.dumps(entry, sort_keys=True) for entry in _lines()]
        lines[0] = json.dumps({"id": "ifeval:1072", "payload": "a string"})
        frozen.write(lines)
        with self.assertRaises(ValueError) as caught:
            data.materialize_manifest_sources(frozen.manifest, frozen.items_path)
        self.assertIn("ifeval:1072", str(caught.exception))


class MaterializeTasksTests(unittest.TestCase):
    def _tasks(self, frozen=None):
        frozen = frozen or FrozenFixture(self)
        manifest.validate_manifest(frozen.manifest)
        return data.materialize_tasks(frozen.manifest, frozen.items_path), frozen

    def test_the_prompt_template_versions_and_caps_are_the_frozen_constants(self):
        self.assertEqual(
            data.PROMPT_TEMPLATE_VERSIONS,
            {
                "ifeval": "ifeval-verbatim-v1",
                "mmlu_pro": "mmlu-pro-zero-shot-letter-v1",
                "bfcl": "bfcl-tools-json-schema-v1",
            },
        )
        self.assertEqual(data.OUTPUT_TOKEN_CAPS, {"ifeval": 512, "mmlu_pro": 64, "bfcl": 256})

    def test_every_task_carries_its_output_token_cap(self):
        tasks, _frozen = self._tasks()
        self.assertEqual(len(tasks), 4)
        self.assertEqual(
            {task["suite"]: task["output_token_cap"] for task in tasks},
            {"ifeval": 512, "mmlu_pro": 64, "bfcl": 256},
        )
        self.assertEqual(data.output_token_cap("ifeval"), 512)
        self.assertEqual(data.output_token_cap("mmlu_pro"), 64)
        self.assertEqual(data.output_token_cap("bfcl"), 256)

    def test_an_ifeval_task_prompt_is_the_source_prompt_verbatim(self):
        tasks, _frozen = self._tasks()
        task = next(task for task in tasks if task["id"] == "ifeval:1072")
        self.assertEqual(task["prompt"], IFEVAL_PAYLOAD["prompt"])
        self.assertEqual(task["payload"], IFEVAL_PAYLOAD)
        self.assertEqual(task["suite"], "ifeval")
        self.assertEqual(task["stratum"], "length_constraints:number_words")

    def test_an_mmlu_pro_task_prompt_carries_the_versioned_zero_shot_template(self):
        tasks, _frozen = self._tasks()
        task = next(task for task in tasks if task["suite"] == "mmlu_pro")
        self.assertIn(MMLU_PRO_PAYLOAD["question"], task["prompt"])
        for letter, option in zip("ABCDEFGHIJ", MMLU_PRO_PAYLOAD["options"]):
            self.assertIn(f"{letter}. {option}", task["prompt"])
        self.assertIn("Final answer: ", task["prompt"])
        self.assertNotIn("Example", task["prompt"])
        self.assertNotIn("Question:", task["prompt"])

    def test_an_mmlu_pro_task_exposes_the_answer_index_as_a_letter(self):
        tasks, _frozen = self._tasks()
        task = next(task for task in tasks if task["suite"] == "mmlu_pro")
        self.assertEqual(task["gold"], "I")
        self.assertEqual(task["payload"]["answer_index"], 8)
        self.assertNotEqual(task["gold"], 8)

    def test_an_mmlu_pro_item_without_ten_options_is_refused(self):
        frozen = FrozenFixture(self)
        short = {**MMLU_PRO_PAYLOAD, "options": MMLU_PRO_PAYLOAD["options"][:4]}
        manifest_value = {**frozen.manifest, "items": [
            {**record, "payload_sha256": _sha256(short)} if record["id"] == "mmlu_pro:1" else record
            for record in frozen.manifest["items"]
        ]}
        frozen.write([
            {"id": "mmlu_pro:1", "payload": short} if item_id == "mmlu_pro:1" else {"id": item_id, "payload": payload}
            for item_id, _suite, _stratum, payload in ITEMS
        ])
        with self.assertRaises(ValueError) as caught:
            data.materialize_tasks(manifest_value, frozen.items_path)
        self.assertIn("mmlu_pro:1", str(caught.exception))

    def test_an_mmlu_pro_answer_index_outside_the_option_range_is_refused(self):
        frozen = FrozenFixture(self)
        payload = {**MMLU_PRO_PAYLOAD, "answer_index": 10}
        manifest_value = {**frozen.manifest, "items": [
            {**record, "payload_sha256": _sha256(payload)} if record["id"] == "mmlu_pro:1" else record
            for record in frozen.manifest["items"]
        ]}
        frozen.write([
            {"id": item_id, "payload": payload if item_id == "mmlu_pro:1" else item_payload}
            for item_id, _suite, _stratum, item_payload in ITEMS
        ])
        with self.assertRaises(ValueError) as caught:
            data.materialize_tasks(manifest_value, frozen.items_path)
        self.assertIn("mmlu_pro:1", str(caught.exception))

    def test_a_bfcl_task_carries_the_function_list_as_openai_tools(self):
        tasks, _frozen = self._tasks()
        task = next(task for task in tasks if task["id"] == "bfcl:simple_python_0")
        self.assertEqual(
            task["tools"],
            [{"type": "function", "function": BFCL_PAYLOAD["function"][0]}],
        )
        self.assertEqual(task["tools"][0]["function"]["parameters"], BFCL_PAYLOAD["function"][0]["parameters"])
        self.assertEqual(task["prompt"], "What is the weather in Paris?")

    def test_an_irrelevance_task_still_carries_the_function_list(self):
        tasks, _frozen = self._tasks()
        task = next(task for task in tasks if task["id"] == "bfcl:irrelevance_0")
        self.assertEqual(task["stratum"], manifest.BFCL_IRRELEVANCE)
        self.assertEqual(task["tools"], [{"type": "function", "function": IRRELEVANCE_PAYLOAD["function"][0]}])

    def test_a_bfcl_task_carries_its_ground_truth_from_the_possible_answer_file(self):
        tasks, _frozen = self._tasks()
        task = next(task for task in tasks if task["id"] == "bfcl:simple_python_0")
        self.assertEqual(task["gold"], BFCL_PAYLOAD["ground_truth"])

    def test_a_bfcl_ast_item_without_ground_truth_is_refused(self):
        frozen = FrozenFixture(self)
        payload = {key: value for key, value in BFCL_PAYLOAD.items() if key != "ground_truth"}
        manifest_value = {**frozen.manifest, "items": [
            {**record, "payload_sha256": _sha256(payload)} if record["id"] == "bfcl:simple_python_0" else record
            for record in frozen.manifest["items"]
        ]}
        frozen.write([
            {"id": item_id, "payload": payload if item_id == "bfcl:simple_python_0" else item_payload}
            for item_id, _suite, _stratum, item_payload in ITEMS
        ])
        with self.assertRaises(ValueError) as caught:
            data.materialize_tasks(manifest_value, frozen.items_path)
        self.assertIn("bfcl:simple_python_0", str(caught.exception))

    def test_an_irrelevance_task_carries_no_ground_truth(self):
        tasks, _frozen = self._tasks()
        task = next(task for task in tasks if task["id"] == "bfcl:irrelevance_0")
        self.assertIsNone(task["gold"])
        self.assertNotIn("ground_truth", task["payload"])

    def test_suite_tasks_returns_only_one_suites_tasks_in_manifest_order(self):
        tasks, _frozen = self._tasks()
        bfcl = data.suite_tasks(tasks, "bfcl")
        self.assertEqual([task["id"] for task in bfcl], ["bfcl:simple_python_0", "bfcl:irrelevance_0"])
        self.assertEqual([task["id"] for task in data.suite_tasks(tasks, "ifeval")], ["ifeval:1072"])
        self.assertEqual(data.suite_tasks(list(reversed(tasks)), "bfcl"), list(reversed(bfcl)))

    def test_an_unknown_suite_has_no_cap_and_raises(self):
        tasks, _frozen = self._tasks()
        with self.assertRaises(ValueError):
            data.output_token_cap("standard100")
        with self.assertRaises(ValueError):
            data.suite_tasks(tasks, "standard100")


if __name__ == "__main__":
    unittest.main()
