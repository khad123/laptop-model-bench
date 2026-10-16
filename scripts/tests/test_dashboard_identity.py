import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from dashboard import identity


_PROTOCOL = "capability-suite-20261016"
_MTIME_STAMP = "2026-10-15T00:00:00+00:00"


def _reason(error):
    """Return an error's reason, without the path it names.

    Two manifests never share a path, so comparing whole messages would report "different
    causes" for the same cause in two directories. The reason is everything before the
    first ``": "``.
    """
    return error.split(": ", 1)[0]


class DerivedRunIdTests(unittest.TestCase):
    def test_derived_run_id_is_the_documented_formula(self):
        expected = "legacy:standard-100-v1:" + hashlib.sha256(
            b"results/summary.json2026-10-15T00:00:00+00:00").hexdigest()[:8]
        self.assertEqual(identity.derived_run_id(
            "standard-100-v1", "results/summary.json", "2026-10-15T00:00:00+00:00"), expected)

    def test_derived_run_id_is_deterministic(self):
        first = identity.derived_run_id("standard-100-v1", "results/summary.json", _MTIME_STAMP)
        second = identity.derived_run_id("standard-100-v1", "results/summary.json", _MTIME_STAMP)
        self.assertEqual(first, second)
        self.assertTrue(first.startswith("legacy:standard-100-v1:"))

    def test_two_artifacts_of_one_protocol_get_different_ids(self):
        first = identity.derived_run_id("standard-100-v1", "results/one/summary.json", _MTIME_STAMP)
        second = identity.derived_run_id("standard-100-v1", "results/two/summary.json",
                                         _MTIME_STAMP)
        self.assertNotEqual(first, second)

    def test_a_changed_mtime_changes_the_id(self):
        before = identity.derived_run_id("standard-100-v1", "results/summary.json",
                                        "2026-10-15T00:00:00+00:00")
        after = identity.derived_run_id("standard-100-v1", "results/summary.json",
                                       "2026-10-16T00:00:00+00:00")
        self.assertNotEqual(before, after)

    def test_the_protocol_version_is_part_of_the_id(self):
        first = identity.derived_run_id("standard-100-v1", "results/summary.json", _MTIME_STAMP)
        second = identity.derived_run_id("clean-baseline-20261015", "results/summary.json",
                                         _MTIME_STAMP)
        self.assertNotEqual(first, second)
        self.assertIn("legacy:clean-baseline-20261015:", second)


class MintedRunIdTests(unittest.TestCase):
    def test_first_run_mints_sequence_zero(self):
        self.assertEqual(identity.mint_run_id("a" * 64, "b" * 64, []), "aaaaaaaaaaaa-bbbbbbbb-00")

    def test_an_existing_run_forces_the_next_sequence(self):
        self.assertEqual(
            identity.mint_run_id("a" * 64, "b" * 64, iter(["aaaaaaaaaaaa-bbbbbbbb-00"])),
            "aaaaaaaaaaaa-bbbbbbbb-01")

    def test_the_sequence_is_the_lowest_unused_not_the_highest_plus_one(self):
        recorded = ["aaaaaaaaaaaa-bbbbbbbb-03", "aaaaaaaaaaaa-bbbbbbbb-01",
                    "aaaaaaaaaaaa-bbbbbbbb-00"]
        self.assertEqual(identity.mint_run_id("a" * 64, "b" * 64, recorded),
                         "aaaaaaaaaaaa-bbbbbbbb-02")

    def test_minting_is_independent_of_the_recorded_order(self):
        recorded = ["aaaaaaaaaaaa-bbbbbbbb-01", "aaaaaaaaaaaa-bbbbbbbb-00"]
        self.assertEqual(identity.mint_run_id("a" * 64, "b" * 64, recorded),
                         identity.mint_run_id("a" * 64, "b" * 64, list(reversed(recorded))))

    def test_a_different_settings_digest_mints_its_own_sequence(self):
        self.assertEqual(
            identity.mint_run_id("a" * 64, "c" * 64, ["aaaaaaaaaaaa-bbbbbbbb-00"]),
            "aaaaaaaaaaaa-cccccccc-00")

    def test_a_different_suite_digest_is_a_different_protocol(self):
        self.assertEqual(
            identity.mint_run_id("d" * 64, "b" * 64, ["aaaaaaaaaaaa-bbbbbbbb-00"]),
            "dddddddddddd-bbbbbbbb-00")


class ProtocolManifestTests(unittest.TestCase):
    def _protocol_dir(self, root, payload, directory=_PROTOCOL):
        protocol_dir = Path(root) / directory
        protocol_dir.mkdir(parents=True)
        (protocol_dir / identity.PROTOCOL_MANIFEST).write_text(json.dumps(payload),
                                                               encoding="utf-8")
        return protocol_dir

    def test_reads_the_primary_and_the_per_metric_tolerances(self):
        with tempfile.TemporaryDirectory() as tmp:
            protocol_dir = self._protocol_dir(tmp, {
                "protocol_version": "capability-suite-20261016",
                "primary_run_id": "aaaaaaaaaaaa-bbbbbbbb-01",
                "metric_tolerances": {"gsm8k": 1.5}}, directory="the-protocol-directory")
            manifest = identity.read_protocol_manifest(protocol_dir)
        self.assertEqual(manifest.primary_run_id, "aaaaaaaaaaaa-bbbbbbbb-01")
        self.assertEqual(manifest.metric_tolerances, (("gsm8k", 1.5),))
        self.assertEqual(manifest.error, "")
        self.assertEqual(manifest.path, str(protocol_dir / identity.PROTOCOL_MANIFEST))
        # the join key is the directory, the claim is what the manifest says about itself,
        # and on a tree where they differ both stay readable and stay distinguishable (R55)
        self.assertEqual(manifest.protocol_dir, "the-protocol-directory")
        self.assertEqual(manifest.recorded_protocol_version, "capability-suite-20261016")
        self.assertNotEqual(manifest.protocol_dir, manifest.recorded_protocol_version)
        self.assertTrue(manifest.version_disagrees)

    def test_tolerances_are_ordered_by_metric_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            protocol_dir = self._protocol_dir(tmp, {"metric_tolerances": {
                "b": 1, "a": 2, "text": "1.5", "flag": True, "nothing": None}})
            manifest = identity.read_protocol_manifest(protocol_dir)
        self.assertEqual(manifest.metric_tolerances, (("a", 2.0), ("b", 1.0)))
        self.assertEqual(manifest.error, "")

    def test_an_absent_protocol_manifest_yields_no_primary_and_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = identity.read_protocol_manifest(Path(tmp) / _PROTOCOL)
        self.assertNotEqual(manifest.error, "")
        self.assertIn("not found", manifest.error)
        self.assertIsNone(manifest.primary_run_id)
        self.assertEqual(manifest.metric_tolerances, ())
        self.assertEqual(manifest.protocol_dir, _PROTOCOL)
        self.assertEqual(manifest.recorded_protocol_version, "")
        self.assertFalse(manifest.version_disagrees)

    def test_an_unreadable_protocol_manifest_yields_no_primary_and_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "directory-in-its-place" / identity.PROTOCOL_MANIFEST).mkdir(parents=True)
            (root / "invalid-json").mkdir()
            (root / "invalid-json" / identity.PROTOCOL_MANIFEST).write_text("{not json",
                                                                           encoding="utf-8")
            (root / "not-utf8").mkdir()
            (root / "not-utf8" / identity.PROTOCOL_MANIFEST).write_bytes(b"\xff\xfe\x00\x00")
            (root / "not-an-object").mkdir()
            (root / "not-an-object" / identity.PROTOCOL_MANIFEST).write_text(
                json.dumps(["a", "b"]), encoding="utf-8")
            manifests = [identity.read_protocol_manifest(root / name) for name in
                         ("directory-in-its-place", "invalid-json", "not-utf8", "not-an-object")]
        for manifest in manifests:
            self.assertNotEqual(manifest.error, "")
            self.assertIsNone(manifest.primary_run_id)
            self.assertEqual(manifest.metric_tolerances, ())
        self.assertEqual([_reason(manifest.error) for manifest in manifests],
                         ["protocol manifest unreadable",
                          "protocol manifest is not valid JSON",
                          "protocol manifest is not UTF-8 text",
                          "protocol manifest is not a JSON object"])

    def test_a_protocol_manifest_without_a_primary_reports_no_primary(self):
        with tempfile.TemporaryDirectory() as tmp:
            protocol_dir = self._protocol_dir(tmp, {})
            manifest = identity.read_protocol_manifest(protocol_dir)
        self.assertIsNone(manifest.primary_run_id)
        self.assertEqual(manifest.metric_tolerances, ())
        self.assertEqual(manifest.error, "")
        self.assertEqual(manifest.protocol_dir, _PROTOCOL)
        self.assertEqual(manifest.recorded_protocol_version, "")
        self.assertFalse(manifest.version_disagrees)


class RunIdentityTests(unittest.TestCase):
    def _write_run(self, protocol_dir, directory, run_id, has_run_id=True):
        run_dir = protocol_dir / identity.RUNS_DIR / directory
        run_dir.mkdir(parents=True, exist_ok=True)
        path = run_dir / identity.PROTOCOL_MANIFEST
        path.write_text(json.dumps({"run_id": run_id} if has_run_id else {}), encoding="utf-8")
        return path

    def _tree(self, root, protocol=_PROTOCOL,
              runs=(("aaa-bbb-00", "aaa-bbb-00"), ("aaa-bbb-01", "aaa-bbb-01"))):
        protocol_dir = Path(root) / "results" / protocol
        for directory, run_id in runs:
            self._write_run(protocol_dir, directory, run_id)
        return protocol_dir

    def test_runs_are_found_by_globbing_and_read_from_inside_the_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            protocol_dir = self._tree(tmp, runs=(("not-an-id", "aaa-bbb-00"),))
            identities = identity.read_run_identities(protocol_dir)
        self.assertEqual(len(identities), 1)
        self.assertEqual(identities[0].run_id, "aaa-bbb-00")
        self.assertEqual(identities[0].directory, "not-an-id")
        self.assertEqual(identities[0].protocol_dir, _PROTOCOL)
        self.assertEqual(identities[0].run_id_source, identity.RUN_ID_RECORDED)
        self.assertEqual(identities[0].path,
                         str(protocol_dir / identity.RUNS_DIR / "not-an-id"
                             / identity.PROTOCOL_MANIFEST))
        self.assertEqual(identities[0].error, "")

    def test_a_directory_name_disagreeing_with_the_inner_run_id_is_marked_renamed(self):
        with tempfile.TemporaryDirectory() as tmp:
            protocol_dir = self._tree(tmp, runs=(("renamed-later", "aaa-bbb-00"),))
            identities = identity.read_run_identities(protocol_dir)
        self.assertTrue(identities[0].renamed)
        self.assertEqual(identities[0].run_id, "aaa-bbb-00")
        self.assertEqual(identities[0].error, "")

    def test_a_matching_directory_is_not_marked_renamed(self):
        with tempfile.TemporaryDirectory() as tmp:
            protocol_dir = self._tree(tmp)
            identities = identity.read_run_identities(protocol_dir)
        self.assertEqual([item.directory for item in identities], ["aaa-bbb-00", "aaa-bbb-01"])
        self.assertEqual([item.renamed for item in identities], [False, False])

    def test_a_renamed_run_is_still_identified_by_its_recorded_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            protocol_dir = self._tree(tmp, runs=(("renamed-later", "aaa-bbb-00"),))
            identities = identity.read_run_identities(protocol_dir)
        self.assertEqual(identities[0].run_id, "aaa-bbb-00")
        self.assertEqual(identities[0].directory, "renamed-later")
        self.assertNotEqual(identities[0].run_id, identities[0].directory)

    def test_an_unreadable_run_manifest_is_recorded_with_an_error_not_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            protocol_dir = self._tree(tmp, runs=(("aaa-bbb-00", "aaa-bbb-00"),))
            self._write_run(protocol_dir, "absent-key", None, has_run_id=False)
            self._write_run(protocol_dir, "empty-id", "")
            self._write_run(protocol_dir, "wrong-type", 7)
            (protocol_dir / identity.RUNS_DIR / "not-a-file"
             / identity.PROTOCOL_MANIFEST).mkdir(parents=True)
            identities = identity.read_run_identities(protocol_dir)
        self.assertEqual(len(identities), 5)
        by_directory = {item.directory: item for item in identities}
        self.assertEqual(sorted(by_directory),
                         ["aaa-bbb-00", "absent-key", "empty-id", "not-a-file", "wrong-type"])
        self.assertEqual(by_directory["aaa-bbb-00"].error, "")
        self.assertEqual(by_directory["aaa-bbb-00"].run_id_source, identity.RUN_ID_RECORDED)
        for directory in ("absent-key", "empty-id", "wrong-type", "not-a-file"):
            self.assertNotEqual(by_directory[directory].error, "")
            self.assertEqual(by_directory[directory].run_id, "")
            self.assertEqual(by_directory[directory].run_id_source, identity.RUN_ID_UNREADABLE)
            self.assertFalse(by_directory[directory].renamed)
        # a value that is present but unusable is not the same cause as a key that is absent,
        # and neither is the same cause as a file that cannot be read (R49)
        self.assertEqual(_reason(by_directory["wrong-type"].error),
                         _reason(by_directory["empty-id"].error))
        self.assertNotEqual(_reason(by_directory["absent-key"].error),
                            _reason(by_directory["empty-id"].error))
        self.assertNotEqual(_reason(by_directory["not-a-file"].error),
                            _reason(by_directory["empty-id"].error))
        self.assertNotEqual(_reason(by_directory["not-a-file"].error),
                            _reason(by_directory["absent-key"].error))
        # design 8.1's formula is `not error and run_id and run_id != directory`: a read
        # failure suppresses the rename claim even when an id was read, so a broken manifest
        # can never be reported as a mere renaming
        failed = identity.RunIdentity(protocol_dir=_PROTOCOL, directory="renamed-later",
                                      run_id="aaa-bbb-00", path="", error="unreadable")
        self.assertFalse(failed.renamed)
        self.assertEqual(failed.run_id_source, identity.RUN_ID_RECORDED)

    def test_identities_are_ordered_by_protocol_version_then_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._tree(tmp, protocol="delta-20261016", runs=(("ddd-ddd-00", "ddd-ddd-00"),))
            self._tree(tmp, protocol="beta-20261016",
                       runs=(("bbb-bbb-01", "bbb-bbb-01"), ("bbb-bbb-00", "bbb-bbb-00")))
            self._tree(tmp, protocol="epsilon-20261016", runs=(("eee-eee-00", "eee-eee-00"),))
            self._tree(tmp, protocol="alpha-20261016",
                       runs=(("ccc-ccc-00", "ccc-ccc-00"), ("aaa-aaa-00", "aaa-aaa-00")))
            self._tree(tmp, protocol="gamma-20261016", runs=(("ggg-ggg-00", "ggg-ggg-00"),))
            identities = identity.load_run_identities(Path(tmp))
        self.assertEqual([(item.protocol_dir, item.directory) for item in identities],
                         [("alpha-20261016", "aaa-aaa-00"),
                          ("alpha-20261016", "ccc-ccc-00"),
                          ("beta-20261016", "bbb-bbb-00"),
                          ("beta-20261016", "bbb-bbb-01"),
                          ("delta-20261016", "ddd-ddd-00"),
                          ("epsilon-20261016", "eee-eee-00"),
                          ("gamma-20261016", "ggg-ggg-00")])
        keys = [(item.protocol_dir, item.directory, item.path) for item in identities]
        self.assertEqual(len(set(keys)), len(keys))

    def test_an_absent_runs_directory_yields_no_identities(self):
        with tempfile.TemporaryDirectory() as tmp:
            empty_tree = identity.load_run_identities(Path(tmp))
            protocol_dir = Path(tmp) / "results" / _PROTOCOL
            protocol_dir.mkdir(parents=True)
            without_runs = identity.load_run_identities(Path(tmp))
            (protocol_dir / identity.RUNS_DIR).mkdir()
            empty_runs = identity.load_run_identities(Path(tmp))
        self.assertEqual(empty_tree, ())
        self.assertEqual(without_runs, ())
        self.assertEqual(empty_runs, ())


class RunIdSourceTests(unittest.TestCase):
    def test_a_recorded_id_that_looks_derived_is_still_recorded(self):
        recorded = identity.DERIVED_RUN_ID_PREFIX + "standard-100-v1:496767b6"
        with tempfile.TemporaryDirectory() as tmp:
            protocol_dir = Path(tmp) / "results" / _PROTOCOL
            run_dir = protocol_dir / identity.RUNS_DIR / "looks-derived"
            run_dir.mkdir(parents=True)
            (run_dir / identity.PROTOCOL_MANIFEST).write_text(
                json.dumps({"run_id": recorded}), encoding="utf-8")
            identities = identity.read_run_identities(protocol_dir)
        self.assertEqual(identities[0].run_id, recorded)
        self.assertEqual(identities[0].run_id_source, identity.RUN_ID_RECORDED)
        self.assertEqual(identity.run_id_source(recorded), identity.RUN_ID_RECORDED)

    def test_a_derived_id_is_derived_because_it_was_derived(self):
        derived = identity.derived_run_id("standard-100-v1", "results/summary.json", _MTIME_STAMP)
        self.assertTrue(derived.startswith(identity.DERIVED_RUN_ID_PREFIX))
        self.assertEqual(identity.run_id_source(derived, derived=True), identity.RUN_ID_DERIVED)
        self.assertEqual(identity.run_id_source(""), identity.RUN_ID_UNREADABLE)


if __name__ == "__main__":
    unittest.main()
