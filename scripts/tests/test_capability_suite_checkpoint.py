"""Tests for the capability runner's per-item checkpoint, resume key and provenance merge.

Design references: §9.4 (a per-item record is appended and ``fsync``ed before the next item
starts; the three-key resume rule refuses rather than mixes; a malformed *final* line is
tolerated and repairable while a corrupt *interior* line fails loudly; provenance is merged,
never truncated) and §4's anti-goal (one implementation of every shared rule -- the
identity assertions below pin the delegations so a second copy cannot drift). The ledger
rulings R49 (no two states share one label) and R50 (a subset re-run must not truncate
another model's provenance) bind the refusal and merge rules.

No test here writes inside the repository tree: every filesystem fixture lives in a
``tempfile.TemporaryDirectory``.
"""

import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parents[1]))
import run_clean_baseline
import standard100.runner as standard100_runner
from capability_suite import checkpoint

KEY = checkpoint.ResumeKey(
    manifest_digest="manifest-digest",
    model_fingerprint="model-fingerprint",
    settings_fingerprint="settings-fingerprint",
)


def _record(task_id, *, manifest_digest=KEY.manifest_digest,
            model_fingerprint=KEY.model_fingerprint,
            settings_fingerprint=KEY.settings_fingerprint, status="generated"):
    return {
        "task_id": task_id,
        "manifest_digest": manifest_digest,
        "model_fingerprint": model_fingerprint,
        "settings_fingerprint": settings_fingerprint,
        "status": status,
    }


class CheckpointTestCase(unittest.TestCase):
    """A test whose every fixture lives in a per-test temporary directory."""

    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)
        self.tmp = Path(self._temp.name)

    def write_jsonl(self, lines):
        path = self.tmp / "items.jsonl"
        path.write_text("".join(line + "\n" for line in lines), encoding="utf-8")
        return path


class DurabilityTests(CheckpointTestCase):
    def test_a_record_is_flushed_and_fsynced_before_the_next_item_starts(self):
        path = self.tmp / "items.jsonl"
        real_fsync = os.fsync
        inodes = []

        def record_descriptor(descriptor):
            inodes.append(os.fstat(descriptor).st_ino)
            real_fsync(descriptor)

        with mock.patch.object(checkpoint.os, "fsync", side_effect=record_descriptor):
            checkpoint.append_record(path, _record("item-1"))
            checkpoint.append_record(path, _record("item-2"))
        self.assertEqual(len(inodes), 2)
        self.assertEqual(set(inodes), {path.stat().st_ino})

    def test_a_record_is_one_compact_json_line(self):
        path = self.tmp / "items.jsonl"
        checkpoint.append_record(path, {"task_id": "item-1", "note": "caf\u00e9"})
        raw = path.read_bytes()
        self.assertEqual(raw, '{"task_id":"item-1","note":"caf\u00e9"}\n'.encode("utf-8"))
        self.assertEqual(len(path.read_text(encoding="utf-8").splitlines()), 1)

    def test_appending_creates_the_parent_directory(self):
        path = self.tmp / "nested" / "run" / "items.jsonl"
        checkpoint.append_record(path, _record("item-1"))
        self.assertTrue(path.is_file())
        self.assertEqual(checkpoint.load_jsonl(path), [_record("item-1")])

    def test_an_enospc_write_leaves_the_previous_artifact_intact(self):
        path = self.tmp / "items.jsonl"
        path.write_bytes(b'{"task_id":"item-1"}\n')
        before = path.read_bytes()
        with mock.patch.object(
            checkpoint.os, "fsync", side_effect=OSError(28, "No space left on device")
        ):
            with self.assertRaises(OSError):
                checkpoint.append_record(path, _record("item-2"))
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(list(self.tmp.glob("*.tmp")), [])


class ResumeKeyTests(CheckpointTestCase):
    def test_the_settings_fingerprint_is_the_canonical_json_sha256(self):
        self.assertEqual(
            checkpoint.settings_fingerprint({"b": 1, "a": 2}),
            hashlib.sha256(b'{"a":2,"b":1}').hexdigest(),
        )

    def test_the_fingerprint_is_independent_of_key_order(self):
        self.assertEqual(
            checkpoint.settings_fingerprint({"a": 1, "b": [2, 3]}),
            checkpoint.settings_fingerprint({"b": [2, 3], "a": 1}),
        )

    def test_a_changed_item_count_changes_the_fingerprint(self):
        pilot = checkpoint.settings_fingerprint({"items": {"ifeval": 10}})
        full = checkpoint.settings_fingerprint({"items": {"ifeval": 60}})
        self.assertNotEqual(pilot, full)
        self.assertEqual(len(full), 64)

    def test_the_resume_key_is_frozen(self):
        import dataclasses

        with self.assertRaises(dataclasses.FrozenInstanceError):
            KEY.manifest_digest = "other"


class CompletedTaskIdsTests(CheckpointTestCase):
    def test_the_rule_is_the_standard_100_function(self):
        self.assertIs(checkpoint._completed, standard100_runner.completed_task_ids)
        self.assertIs(
            checkpoint.repair_truncated_tail, standard100_runner.repair_truncated_tail
        )
        path = self.write_jsonl(
            [json.dumps(_record("item-1")), json.dumps(_record("item-2", status="failed"))]
        )
        self.assertEqual(
            checkpoint.completed_task_ids(path, KEY),
            standard100_runner.completed_task_ids(
                path, KEY.manifest_digest, KEY.model_fingerprint, KEY.settings_fingerprint
            ),
        )
        self.assertEqual(checkpoint.completed_task_ids(path, KEY), {"item-1", "item-2"})

    def test_a_matching_record_is_counted_complete(self):
        path = self.write_jsonl([json.dumps(_record("item-1"))])
        self.assertEqual(checkpoint.completed_task_ids(path, KEY), {"item-1"})
        self.assertTrue(checkpoint.is_completed_record(_record("item-1"), KEY))

    def test_a_record_with_a_different_settings_fingerprint_is_not_counted_complete(self):
        path = self.write_jsonl(
            [json.dumps(_record("item-1", settings_fingerprint="other"))]
        )
        self.assertEqual(checkpoint.completed_task_ids(path, KEY), set())
        self.assertFalse(
            checkpoint.is_completed_record(
                _record("item-1", settings_fingerprint="other"), KEY
            )
        )

    def test_a_record_with_a_different_manifest_digest_is_not_counted_complete(self):
        path = self.write_jsonl(
            [json.dumps(_record("item-1", manifest_digest="other"))]
        )
        self.assertEqual(checkpoint.completed_task_ids(path, KEY), set())

    def test_a_record_with_a_different_model_fingerprint_is_not_counted_complete(self):
        path = self.write_jsonl(
            [json.dumps(_record("item-1", model_fingerprint="other"))]
        )
        self.assertEqual(checkpoint.completed_task_ids(path, KEY), set())

    def test_a_truncated_final_line_is_ignored_and_repairable(self):
        path = self.tmp / "items.jsonl"
        path.write_text(
            json.dumps(_record("item-1")) + "\n" + json.dumps(_record("item-2")) + "\n"
            + '{"task_id": "item-3", "statu',
            encoding="utf-8",
        )
        self.assertEqual(checkpoint.completed_task_ids(path, KEY), {"item-1", "item-2"})
        self.assertIs(checkpoint.repair_truncated_tail(path), True)
        self.assertEqual(
            checkpoint.load_jsonl(path), [_record("item-1"), _record("item-2")]
        )
        checkpoint.append_record(path, _record("item-3"))
        self.assertEqual(
            checkpoint.load_jsonl(path),
            [_record("item-1"), _record("item-2"), _record("item-3")],
        )
        self.assertEqual(
            checkpoint.completed_task_ids(path, KEY), {"item-1", "item-2", "item-3"}
        )

    def test_a_malformed_interior_line_fails_loudly(self):
        path = self.write_jsonl(
            [json.dumps(_record("item-1")), '{"task_id": "item-2"', json.dumps(_record("item-3"))]
        )
        with self.assertRaisesRegex(ValueError, "line 2"):
            checkpoint.completed_task_ids(path, KEY)

    def test_a_duplicate_matching_record_is_rejected(self):
        path = self.write_jsonl(
            [json.dumps(_record("item-1")), json.dumps(_record("item-1"))]
        )
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            checkpoint.completed_task_ids(path, KEY)

    def test_a_failed_record_counts_as_completed_so_it_is_not_retried_forever(self):
        path = self.write_jsonl([json.dumps(_record("item-1", status="failed"))])
        self.assertEqual(checkpoint.completed_task_ids(path, KEY), {"item-1"})
        self.assertTrue(
            checkpoint.is_completed_record(_record("item-1", status="failed"), KEY)
        )

    def test_the_per_record_predicate_matches_the_delegated_rule(self):
        for status in ("generated", "failed", "error", None):
            record = _record("item-1", status=status)
            path = self.write_jsonl([json.dumps(record)])
            self.assertEqual(
                checkpoint.is_completed_record(record, KEY),
                checkpoint.completed_task_ids(path, KEY) == {"item-1"},
                status,
            )
        foreign = _record("item-1", manifest_digest="other")
        path = self.write_jsonl([json.dumps(foreign)])
        self.assertEqual(
            checkpoint.is_completed_record(foreign, KEY),
            checkpoint.completed_task_ids(path, KEY) == {"item-1"},
        )


class RefusalTests(CheckpointTestCase):
    def test_a_differing_settings_fingerprint_is_refused_not_ignored(self):
        with self.assertRaisesRegex(ValueError, "settings_fingerprint"):
            checkpoint.require_resumable(
                {"settings_fingerprint": "old"}, {"settings_fingerprint": "new"}, what="run"
            )

    def test_a_differing_manifest_digest_is_refused(self):
        with self.assertRaisesRegex(ValueError, "manifest_digest"):
            checkpoint.require_resumable(
                {"manifest_digest": "old"}, {"manifest_digest": "new"}, what="run"
            )

    def test_a_differing_model_fingerprint_is_refused(self):
        with self.assertRaisesRegex(ValueError, "model_fingerprint"):
            checkpoint.require_resumable(
                {"model_fingerprint": "old"}, {"model_fingerprint": "new"}, what="model"
            )

    def test_a_differing_settings_block_is_refused(self):
        with self.assertRaisesRegex(ValueError, "settings"):
            checkpoint.require_resumable(
                {"settings": {"items": {"ifeval": 10}}},
                {"settings": {"items": {"ifeval": 60}}},
                what="run",
            )

    def test_the_refusal_names_the_first_differing_key(self):
        recorded = {
            "manifest_digest": "old",
            "model_fingerprint": "old",
            "settings_fingerprint": "old",
        }
        expected = {
            "manifest_digest": "new",
            "model_fingerprint": "new",
            "settings_fingerprint": "new",
        }
        with self.assertRaisesRegex(ValueError, "manifest_digest"):
            checkpoint.require_resumable(recorded, expected, what="run")
        with self.assertRaisesRegex(ValueError, "model_fingerprint"):
            checkpoint.require_resumable(
                {"manifest_digest": "new", "model_fingerprint": "old",
                 "settings_fingerprint": "old"},
                expected,
                what="run",
            )
        with self.assertRaisesRegex(ValueError, "settings_fingerprint"):
            checkpoint.require_resumable(
                {"manifest_digest": "new", "model_fingerprint": "new",
                 "settings_fingerprint": "old"},
                expected,
                what="run",
            )

    def test_the_refusal_message_is_the_briefs_sentence(self):
        with self.assertRaisesRegex(
            ValueError, r"^Cannot resume run: manifest_digest differs from the saved run$"
        ):
            checkpoint.require_resumable(
                {"manifest_digest": "old"}, {"manifest_digest": "new"}, what="run"
            )

    def test_a_matching_record_resumes_rather_than_raising(self):
        path = self.tmp / "model.json"
        expected = {
            "manifest_digest": KEY.manifest_digest,
            "model_fingerprint": KEY.model_fingerprint,
            "settings_fingerprint": KEY.settings_fingerprint,
        }
        checkpoint.write_json(path, expected)
        before = path.read_bytes()
        self.assertEqual(
            checkpoint.resume_or_create(path, expected, what="model"), expected
        )
        self.assertEqual(path.read_bytes(), before)

    def test_an_absent_file_is_created_and_returned(self):
        path = self.tmp / "nested" / "model.json"
        expected = {"manifest_digest": KEY.manifest_digest}
        self.assertEqual(
            checkpoint.resume_or_create(path, expected, what="model"), expected
        )
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), expected)

    def test_an_existing_file_that_does_not_match_is_never_overwritten(self):
        path = self.tmp / "model.json"
        recorded = {
            "manifest_digest": "old",
            "model_fingerprint": "old",
            "settings_fingerprint": "old",
        }
        checkpoint.write_json(path, recorded)
        before = path.read_bytes()
        with self.assertRaisesRegex(ValueError, "manifest_digest"):
            checkpoint.resume_or_create(
                path,
                {
                    "manifest_digest": "new",
                    "model_fingerprint": "new",
                    "settings_fingerprint": "new",
                },
                what="model",
            )
        self.assertEqual(path.read_bytes(), before)

    def test_unparseable_json_is_not_treated_as_absent(self):
        path = self.tmp / "model.json"
        path.write_text("{not json", encoding="utf-8")
        before = path.read_bytes()
        with self.assertRaises(ValueError):
            checkpoint.resume_or_create(path, {"manifest_digest": "new"}, what="model")
        self.assertEqual(path.read_bytes(), before)

    def test_a_non_object_record_is_its_own_refusal(self):
        path = self.tmp / "model.json"
        path.write_text('["not", "an", "object"]', encoding="utf-8")
        before = path.read_bytes()
        with self.assertRaisesRegex(ValueError, "not a JSON object"):
            checkpoint.resume_or_create(path, {"manifest_digest": "new"}, what="model")
        with self.assertRaisesRegex(ValueError, "not a JSON object"):
            checkpoint.require_resumable(["not", "an", "object"], {"manifest_digest": "new"},
                                         what="model")
        self.assertEqual(path.read_bytes(), before)


class ProvenanceTests(CheckpointTestCase):
    def test_a_subset_write_does_not_truncate_another_models_provenance(self):
        existing = [
            {"model_file": "a.gguf", "sha256": "aaa"},
            {"model_file": "b.gguf", "sha256": "bbb"},
            {"model_file": "c.gguf", "sha256": "ccc"},
        ]
        merged = checkpoint.merge_model_provenance(
            existing, [{"model_file": "b.gguf", "sha256": "b2"}]
        )
        self.assertEqual([entry["model_file"] for entry in merged],
                         ["a.gguf", "b.gguf", "c.gguf"])
        self.assertEqual(merged[1]["sha256"], "b2")
        self.assertEqual(merged[0]["sha256"], "aaa")
        self.assertEqual(merged[2]["sha256"], "ccc")

    def test_the_merge_rule_is_the_clean_baseline_function(self):
        self.assertIs(checkpoint.merge_model_provenance, run_clean_baseline.merge_provenance)
        self.assertIs(checkpoint.write_json, run_clean_baseline.atomic_write_json)

    def test_provenance_is_ordered_by_model_file(self):
        merged = checkpoint.merge_model_provenance(
            [{"model_file": "z.gguf"}, {"model_file": "a.gguf"}], [{"model_file": "m.gguf"}]
        )
        self.assertEqual(
            [entry["model_file"] for entry in merged],
            ["a.gguf", "m.gguf", "z.gguf"],
        )

    def test_a_write_is_atomic_and_leaves_no_temporary_behind(self):
        path = self.tmp / "run.json"
        checkpoint.write_json(path, {"models": [{"model_file": "a.gguf"}]})
        self.assertEqual(
            json.loads(path.read_text(encoding="utf-8")),
            {"models": [{"model_file": "a.gguf"}]},
        )
        before = path.read_bytes()
        with self.assertRaises(TypeError):
            checkpoint.write_json(path, {"models": [object()]})
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(list(self.tmp.glob("*.tmp")), [])


class JsonlTests(CheckpointTestCase):
    def test_an_absent_file_is_an_empty_list_not_an_error(self):
        self.assertEqual(checkpoint.load_jsonl(self.tmp / "absent.jsonl"), [])

    def test_a_malformed_line_is_skipped_by_load_jsonl_but_never_by_completed_task_ids(self):
        path = self.write_jsonl(
            [json.dumps(_record("item-1")), "{oops", json.dumps(_record("item-3"))]
        )
        self.assertEqual(
            checkpoint.load_jsonl(path), [_record("item-1"), _record("item-3")]
        )
        with self.assertRaisesRegex(ValueError, "line 2"):
            checkpoint.completed_task_ids(path, KEY)


if __name__ == "__main__":
    unittest.main()
