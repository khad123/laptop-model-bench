"""Tests for the frozen capability-suite contract: selection, allocation, digests, validation.

Design references: §9.2 (the selection rule and the three allocation rules), §8.1 (the
comparability digest), §6.1-§6.3 (the suites) and §20 (the model set is part of the digest).
"""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parents[1]))
from capability_suite import manifest
from standard100.data import canonical_json

_SCRIPTS_DIR = str(Path(__file__).parents[1])

#: The measured MMLU-Pro test-split population per discipline (design §9.2's strata, 12,032 rows).
MMLU_PRO_POPULATIONS = {
    "biology": 717,
    "business": 789,
    "chemistry": 1132,
    "computer science": 410,
    "economics": 844,
    "engineering": 969,
    "health": 818,
    "history": 381,
    "law": 1101,
    "math": 1351,
    "other": 924,
    "philosophy": 499,
    "physics": 1299,
    "psychology": 798,
}

#: The real default MMLU-Pro allocation: proportional by largest remainder, floor 3.
MMLU_PRO_DEFAULT_ALLOCATION = {
    "biology": 9,
    "business": 10,
    "chemistry": 14,
    "computer science": 5,
    "economics": 11,
    "engineering": 12,
    "health": 10,
    "history": 5,
    "law": 14,
    "math": 17,
    "other": 11,
    "philosophy": 6,
    "physics": 16,
    "psychology": 10,
}

IFEVAL_TYPES = tuple(f"instruction:type_{index:02d}" for index in range(25))

#: Computed independently of the module, so the probe pins behaviour rather than restating it.
_CHILD_PROBE = """
import json
from capability_suite import manifest

ids = {"1072", "1073", "1074", "1075", "1076", "1077"}
ordered = manifest.order_stratum("ifeval", 42, "length_constraints:number_words", ids)
selected, drawn = manifest.select_items_with_counts(
    "ifeval",
    {"length_constraints:number_words": ordered},
    {"length_constraints:number_words": 3},
)
value = {
    "sources": {"ifeval": {"repo": "google/IFEval", "revision": "a" * 40}},
    "selection": {
        "rule": "ascending sha256(capability-suite|<seed>|<stratum>|<item_id>)",
        "allocation": {"ifeval": {"length_constraints:number_words": 3}},
    },
    "suite_counts": {"ifeval": 3, "mmlu_pro": 150, "bfcl": 120, "bfcl_irrelevance": 24},
    "prompt_template_version": {"ifeval": "ifeval-verbatim-v1"},
    "checker_version": "capability-suite-checkers-v0",
    "scorer_version": "capability-suite-unscored-v0",
    "models": list({"m-one", "m-two", "m-three"}),
    "items": [
        {
            "id": item_id,
            "suite": "ifeval",
            "stratum": "length_constraints:number_words",
            "payload_sha256": "a" * 64,
        }
        for item_id in ids
    ],
}
print(json.dumps(
    {"ordered": ordered, "selected": selected, "drawn": drawn,
     "digest": manifest.suite_digest(value)},
    sort_keys=True,
))
"""


def _sha256(payload) -> str:
    return hashlib.sha256(canonical_json(payload)).hexdigest()


def _item(item_id: str, suite: str, stratum: str, payload: dict) -> dict:
    return {
        "id": item_id,
        "suite": suite,
        "stratum": stratum,
        "source": {"repo": "example/dataset", "revision": "0" * 40, "file": "data.jsonl"},
        "source_sha256": _sha256({"source": item_id}),
        "payload_sha256": _sha256(payload),
    }


def _build_manifest(**overrides):
    """Return a small but fully valid manifest, resealed after the overrides are applied."""
    items = [
        _item("ifeval-1072", "ifeval", "length_constraints:number_words", {"prompt": "a"}),
        _item("ifeval-1073", "ifeval", "length_constraints:number_words", {"prompt": "b"}),
        _item("mmlu_pro-1", "mmlu_pro", "biology", {"question": "q1"}),
        _item("mmlu_pro-2", "mmlu_pro", "law", {"question": "q2"}),
        _item("bfcl-simple-0", "bfcl", "simple", {"question": "call"}),
        _item("bfcl-irrelevance-0", "bfcl", "irrelevance", {"question": "none"}),
    ]
    value = {
        "protocol": manifest.PROTOCOL,
        "protocol_version": manifest.PROTOCOL_VERSION,
        "seed": manifest.SEED,
        "manifest_version": 1,
        "models": ["MiniCPM5-1B-Q4_K_M.gguf", "Nanbeige4.2-3B-Q4_K_M.gguf"],
        "suite_counts": {"ifeval": 2, "mmlu_pro": 2, "bfcl": 1, "bfcl_irrelevance": 1},
        "task_counts": {"ifeval": 2, "mmlu_pro": 2, "bfcl": 2},
        "prompt_template_version": {
            "ifeval": "ifeval-verbatim-v1",
            "mmlu_pro": "mmlu-pro-zero-shot-letter-v1",
            "bfcl": "bfcl-tools-v1",
        },
        "checker_version": "capability-suite-checkers-v0",
        "scorer_version": "capability-suite-unscored-v0",
        "selection": {
            "rule": "ascending sha256(capability-suite|<seed>|<stratum>|<item_id>) within a stratum",
            "allocation": {
                "ifeval": {"length_constraints:number_words": 2},
                "mmlu_pro": {"biology": 1, "law": 1},
                "bfcl": {"simple": 1, "irrelevance": 1},
            },
            "exclusions": {"ifeval:language_only": 17},
        },
        "sources": {
            "ifeval": {"repo": "google/IFEval", "revision": "966cd89545d6b6acfd7638bc708b98261ca58e84"}
        },
        "items": items,
    }
    value.update(overrides)
    value["manifest_sha256"] = manifest.manifest_digest(value)
    return value


class SelectionKeyTests(unittest.TestCase):
    def test_the_selection_key_is_the_design_string_hashed(self):
        expected = hashlib.sha256(b"ifeval|42|length_constraints:number_words|1072").hexdigest()
        self.assertEqual(
            manifest.selection_key("ifeval", 42, "length_constraints:number_words", "1072"), expected
        )

    def test_the_key_order_is_suite_then_seed_then_stratum_not_the_standard_100_order(self):
        reused = hashlib.sha256(b"ifeval|length_constraints:number_words|42|1072").hexdigest()
        self.assertNotEqual(
            manifest.selection_key("ifeval", 42, "length_constraints:number_words", "1072"), reused
        )

    def test_order_is_independent_of_the_input_order(self):
        ids = ["1072", "1073", "1074", "1075", "999", "42"]
        expected = manifest.order_stratum("ifeval", 42, "t", ids)
        self.assertEqual(manifest.order_stratum("ifeval", 42, "t", list(reversed(ids))), expected)
        self.assertEqual(manifest.order_stratum("ifeval", 42, "t", ids[3:] + ids[:3]), expected)
        self.assertEqual(sorted(manifest.order_stratum("ifeval", 42, "t", ids)), sorted(ids))

    def test_order_is_the_hash_order_and_not_the_id_order(self):
        ids = ["1072", "1073", "1074", "999"]
        expected = sorted(
            ids,
            key=lambda item_id: (
                hashlib.sha256(f"ifeval|42|t|{item_id}".encode("utf-8")).hexdigest(),
                item_id,
            ),
        )
        self.assertEqual(manifest.order_stratum("ifeval", 42, "t", ids), expected)
        self.assertNotEqual(expected, sorted(ids))

    def test_order_ties_break_on_the_item_id(self):
        ids = ["c", "a", "b"]
        with mock.patch.object(manifest, "selection_key", lambda *arguments: "collision"):
            self.assertEqual(manifest.order_stratum("ifeval", 42, "t", ids), ["a", "b", "c"])


class AllocationTests(unittest.TestCase):
    def test_round_robin_gives_the_default_ifeval_shape(self):
        counts = manifest.round_robin_allocation(IFEVAL_TYPES, 60)
        self.assertEqual(len(counts), 25)
        self.assertEqual(sorted(counts.values()).count(2), 15)
        self.assertEqual(sorted(counts.values()).count(3), 10)
        self.assertEqual(sum(counts.values()), 60)
        self.assertEqual(counts[IFEVAL_TYPES[0]], 3)
        self.assertEqual(counts[IFEVAL_TYPES[9]], 3)
        self.assertEqual(counts[IFEVAL_TYPES[10]], 2)
        self.assertEqual(manifest.round_robin_allocation(list(reversed(IFEVAL_TYPES)), 60), counts)

    def test_round_robin_carries_the_remainder_to_the_first_strata_in_name_order(self):
        counts = manifest.round_robin_allocation(["c", "a", "b"], 5)
        self.assertEqual(counts, {"a": 2, "b": 2, "c": 1})

    def test_proportional_is_largest_remainder_over_population(self):
        counts = manifest.proportional_allocation({"a": 50, "b": 30, "c": 20}, 10, 1)
        self.assertEqual(counts, {"a": 5, "b": 3, "c": 2})
        self.assertEqual(sum(counts.values()), 10)
        self.assertGreater(counts["a"], counts["b"])
        self.assertGreater(counts["b"], counts["c"])

    def test_proportional_gives_the_last_seat_to_the_largest_remainder(self):
        counts = manifest.proportional_allocation({"a": 34, "b": 33, "c": 33}, 10, 1)
        self.assertEqual(counts, {"a": 4, "b": 3, "c": 3})
        self.assertEqual(sum(counts.values()), 10)

    def test_proportional_applies_the_floor_and_still_sums_to_the_total(self):
        counts = manifest.proportional_allocation({"a": 99, "b": 1}, 10, manifest.MMLU_PRO_ALLOCATION_FLOOR)
        self.assertEqual(counts["b"], manifest.MMLU_PRO_ALLOCATION_FLOOR)
        self.assertEqual(counts["a"], 7)
        self.assertEqual(sum(counts.values()), 10)

    def test_proportional_refuses_a_total_that_cannot_carry_the_floor(self):
        with self.assertRaises(ValueError) as caught:
            manifest.proportional_allocation({"a": 90, "b": 5, "c": 5}, 6, 3)
        self.assertIn("Floor 3", str(caught.exception))

    def test_proportional_is_deterministic_on_a_tie(self):
        self.assertEqual(
            manifest.proportional_allocation({"b": 10, "a": 10}, 3, 1),
            manifest.proportional_allocation({"a": 10, "b": 10}, 3, 1),
        )
        self.assertEqual(manifest.proportional_allocation({"b": 10, "a": 10}, 3, 1), {"a": 2, "b": 1})

    def test_equal_allocation_is_exact_or_refuses(self):
        allocation = manifest.equal_allocation(manifest.BFCL_AST_CATEGORIES, 20)
        self.assertEqual(allocation, {category: 20 for category in manifest.BFCL_AST_CATEGORIES})
        with self.assertRaises(ValueError):
            manifest.equal_allocation(manifest.BFCL_AST_CATEGORIES, 0)

    def test_allocate_routes_each_suite_to_its_own_rule(self):
        counts = dict(manifest.DEFAULT_COUNTS)
        self.assertEqual(counts, {"ifeval": 60, "mmlu_pro": 150, "bfcl": 120, "bfcl_irrelevance": 24})

        ifeval = manifest.allocate("ifeval", {name: 10 for name in IFEVAL_TYPES}, counts)
        self.assertEqual(ifeval, manifest.round_robin_allocation(IFEVAL_TYPES, 60))

        mmlu_pro = manifest.allocate("mmlu_pro", MMLU_PRO_POPULATIONS, counts)
        self.assertEqual(mmlu_pro, MMLU_PRO_DEFAULT_ALLOCATION)
        self.assertEqual(sum(mmlu_pro.values()), 150)
        self.assertTrue(
            all(value >= manifest.MMLU_PRO_ALLOCATION_FLOOR for value in mmlu_pro.values())
        )

        bfcl = manifest.allocate("bfcl", {}, counts)
        self.assertEqual(bfcl[manifest.BFCL_IRRELEVANCE], 24)
        self.assertEqual(
            {key: value for key, value in bfcl.items() if key != manifest.BFCL_IRRELEVANCE},
            {category: 20 for category in manifest.BFCL_AST_CATEGORIES},
        )
        self.assertEqual(sum(bfcl.values()), 144)

    def test_allocate_refuses_a_bfcl_total_below_one_per_category(self):
        with self.assertRaises(ValueError) as caught:
            manifest.allocate("bfcl", {}, {**manifest.DEFAULT_COUNTS, "bfcl": 5})
        self.assertIn("6", str(caught.exception))

    def test_allocate_refuses_a_bfcl_total_that_is_not_divisible_by_the_categories(self):
        with self.assertRaises(ValueError):
            manifest.allocate("bfcl", {}, {**manifest.DEFAULT_COUNTS, "bfcl": 119})

    def test_an_unknown_suite_is_refused(self):
        with self.assertRaises(ValueError):
            manifest.allocate("ifeval_pilot", {name: 10 for name in IFEVAL_TYPES}, manifest.DEFAULT_COUNTS)
        with self.assertRaises(ValueError):
            manifest.allocate("", {}, manifest.DEFAULT_COUNTS)

    def test_allocate_names_a_missing_count(self):
        with self.assertRaises(ValueError) as caught:
            manifest.allocate("ifeval", {name: 10 for name in IFEVAL_TYPES}, {"mmlu_pro": 150})
        self.assertIn("ifeval", str(caught.exception))


class SelectItemsTests(unittest.TestCase):
    def test_a_prompt_nominated_by_two_strata_is_selected_once(self):
        candidates = {"a": ["x", "y", "z"], "b": ["x", "y", "w"]}
        selected = manifest.select_items("ifeval", candidates, {"a": 2, "b": 2})
        self.assertEqual(selected, ["w", "x", "y", "z"])
        self.assertEqual(len(selected), len(set(selected)))
        self.assertEqual(selected.count("x"), 1)
        self.assertEqual(selected.count("y"), 1)

    def test_a_stratum_with_no_undrawn_candidate_is_skipped_and_the_count_is_not_claimed(self):
        candidates = {"a": ["x"], "b": ["x", "y"]}
        selected, drawn = manifest.select_items_with_counts("ifeval", candidates, {"a": 1, "b": 1})
        self.assertEqual(set(selected), {"x", "y"})
        self.assertEqual(drawn, {"a": 1, "b": 1})

        selected, drawn = manifest.select_items_with_counts("ifeval", candidates, {"a": 2, "b": 1})
        self.assertEqual(set(selected), {"x", "y"})
        self.assertEqual(drawn, {"a": 1, "b": 1})
        self.assertLess(sum(drawn.values()), 3)

    def test_selection_is_independent_of_the_insertion_order(self):
        # "x" is contested: only the strata's name order may decide who gets it, so neither the
        # candidates' nor the allocation's insertion order may reach the result.
        cases = (
            ({"a": ["x"], "b": ["x", "y"]}, {"a": 1, "b": 1}),
            ({"b": ["x", "y"], "a": ["x"]}, {"b": 1, "a": 1}),
        )
        results = [
            manifest.select_items_with_counts("ifeval", candidates, allocation)
            for candidates, allocation in cases
        ]
        self.assertEqual(results[0], results[1])
        self.assertEqual(results[0], (["x", "y"], {"a": 1, "b": 1}))

    def test_selection_covers_the_smaller_strata_before_the_larger(self):
        candidates = {"big": [f"b{index}" for index in range(10)], "small": ["s0", "s1"]}
        selected, drawn = manifest.select_items_with_counts("ifeval", candidates, {"big": 4, "small": 2})
        self.assertEqual(drawn, {"big": 4, "small": 2})
        self.assertEqual(len(selected), 6)

    def test_an_allocation_for_a_stratum_with_no_candidates_is_refused(self):
        with self.assertRaises(ValueError) as caught:
            manifest.select_items("ifeval", {"a": ["x"]}, {"a": 1, "b": 1})
        self.assertIn("b", str(caught.exception))

    def test_an_unknown_suite_is_refused(self):
        with self.assertRaises(ValueError):
            manifest.select_items("nope", {"a": ["x"]}, {"a": 1})

    def test_selection_of_the_real_default_shape_covers_every_type_at_least_twice(self):
        candidates = {
            name: manifest.order_stratum("ifeval", manifest.SEED, name, [f"{name}#{index}" for index in range(10)])
            for name in IFEVAL_TYPES
        }
        allocation = manifest.round_robin_allocation(IFEVAL_TYPES, 60)
        selected, drawn = manifest.select_items_with_counts("ifeval", candidates, allocation)
        self.assertEqual(len(selected), 60)
        self.assertEqual(drawn, allocation)
        self.assertEqual(min(drawn.values()), 2)
        self.assertEqual(sorted(selected), selected)


class DigestTests(unittest.TestCase):
    def _manifest(self, **overrides):
        return _build_manifest(**overrides)

    def test_the_manifest_self_verifies(self):
        value = self._manifest()
        manifest.validate_manifest(value)
        self.assertEqual(value["manifest_sha256"], manifest.manifest_digest(value))

    def test_a_tampered_payload_hash_fails_validation(self):
        items = [dict(item) for item in self._manifest()["items"]]
        items[0]["payload_sha256"] = "not-a-hash"
        with self.assertRaises(ValueError) as caught:
            manifest.validate_manifest(self._manifest(items=items))
        self.assertIn("ifeval-1072", str(caught.exception))

    def test_a_stale_recorded_digest_fails_validation(self):
        value = self._manifest()
        value["manifest_sha256"] = "0" * 64
        with self.assertRaises(ValueError) as caught:
            manifest.validate_manifest(value)
        self.assertIn("SHA-256", str(caught.exception))

    def test_an_item_without_a_pinned_source_revision_fails_validation(self):
        items = [dict(item) for item in self._manifest()["items"]]
        items[1]["source"] = {"repo": "example/dataset"}
        with self.assertRaises(ValueError) as caught:
            manifest.validate_manifest(self._manifest(items=items))
        self.assertIn("ifeval-1073", str(caught.exception))

    def test_changing_one_item_payload_changes_the_suite_digest(self):
        before = self._manifest()
        items = [dict(item) for item in before["items"]]
        items[0]["payload_sha256"] = hashlib.sha256(b"an edited payload").hexdigest()
        after = self._manifest(items=items)
        manifest.validate_manifest(before)
        manifest.validate_manifest(after)
        self.assertNotEqual(manifest.suite_digest(before), manifest.suite_digest(after))
        self.assertNotEqual(manifest.comparable_group(before), manifest.comparable_group(after))

    def test_the_sources_revision_is_part_of_the_suite_digest(self):
        before = self._manifest()
        sources = {"ifeval": {**before["sources"]["ifeval"], "revision": "f" * 40}}
        after = self._manifest(sources=sources)
        self.assertNotEqual(manifest.comparable_group(before), manifest.comparable_group(after))

    def test_the_checker_version_is_part_of_the_suite_digest(self):
        before = self._manifest()
        after = self._manifest(checker_version="capability-suite-checkers-v1")
        self.assertNotEqual(manifest.comparable_group(before), manifest.comparable_group(after))

    def test_the_scorer_version_is_part_of_the_suite_digest(self):
        before = self._manifest()
        after = self._manifest(scorer_version="capability-suite-scorer-v1")
        self.assertNotEqual(manifest.comparable_group(before), manifest.comparable_group(after))

    def test_the_item_counts_are_part_of_the_suite_digest(self):
        before = self._manifest()
        after = manifest.effective_manifest(before, {**before["suite_counts"], "ifeval": 10})
        self.assertNotEqual(manifest.comparable_group(before), manifest.comparable_group(after))

    def test_the_prompt_template_version_is_part_of_the_suite_digest(self):
        before = self._manifest()
        templates = {**before["prompt_template_version"], "mmlu_pro": "mmlu-pro-zero-shot-letter-v2"}
        after = self._manifest(prompt_template_version=templates)
        self.assertNotEqual(manifest.comparable_group(before), manifest.comparable_group(after))

    def test_the_model_set_is_part_of_the_suite_digest(self):
        before = self._manifest()
        after = self._manifest(models=before["models"][:1])
        self.assertNotEqual(manifest.comparable_group(before), manifest.comparable_group(after))

    def test_a_manifest_without_a_model_set_is_refused(self):
        value = self._manifest()
        del value["models"]
        value["manifest_sha256"] = manifest.manifest_digest(value)
        with self.assertRaises(ValueError) as caught:
            manifest.validate_manifest(value)
        self.assertIn("model set", str(caught.exception))

    def test_comparable_group_is_the_protocol_plus_twelve_digest_characters(self):
        value = self._manifest()
        digest = manifest.suite_digest(value)
        self.assertEqual(manifest.comparable_group(value), f"{manifest.PROTOCOL}:{digest[:12]}")
        self.assertEqual(manifest.PROTOCOL, "capability-suite")
        self.assertEqual(manifest.PROTOCOL_VERSION, "capability-suite-20261016")
        self.assertEqual(manifest.SEED, 42)
        self.assertEqual(manifest.SUITES, ("ifeval", "mmlu_pro", "bfcl"))
        self.assertEqual(
            manifest.BFCL_AST_CATEGORIES,
            ("simple", "multiple", "parallel", "parallel_multiple", "java", "javascript"),
        )
        self.assertEqual(manifest.BFCL_IRRELEVANCE, "irrelevance")
        self.assertEqual(manifest.MMLU_PRO_NUM_CHOICES, 10)
        self.assertEqual(manifest.IFEVAL_MAX_REQUIRED_WORDS, 300)
        self.assertEqual(manifest.IFEVAL_MAX_REQUIRED_SENTENCES, 40)
        self.assertEqual(manifest.MMLU_PRO_ALLOCATION_FLOOR, 3)
        self.assertEqual(manifest.TASKS_DIR.name, "capability-suite-v1")
        self.assertEqual(manifest.MANIFEST_PATH.parent, manifest.TASKS_DIR)
        self.assertEqual(manifest.ITEMS_PATH, manifest.TASKS_DIR / "items.jsonl")
        self.assertEqual(manifest.SOURCES_PATH, manifest.TASKS_DIR / "sources.json")

    def test_effective_manifest_overrides_the_counts_and_leaves_the_file_digest_alone(self):
        value = self._manifest()
        effective = manifest.effective_manifest(value, {"ifeval": 10})
        self.assertEqual(effective["suite_counts"], {"ifeval": 10})
        self.assertNotEqual(manifest.manifest_digest(effective), value["manifest_sha256"])
        self.assertEqual(value["suite_counts"], {"ifeval": 2, "mmlu_pro": 2, "bfcl": 1, "bfcl_irrelevance": 1})
        self.assertEqual(manifest.effective_manifest(value), value)
        self.assertNotEqual(manifest.suite_digest(effective), manifest.suite_digest(value))

    def test_per_stratum_counts_are_read_from_the_recorded_selection(self):
        value = self._manifest()
        self.assertEqual(
            manifest.per_stratum_counts(value),
            {
                "ifeval": {"length_constraints:number_words": 2},
                "mmlu_pro": {"biology": 1, "law": 1},
                "bfcl": {"simple": 1, "irrelevance": 1},
            },
        )

    def test_a_negative_drawn_count_is_absent_not_a_smaller_number(self):
        selection = dict(self._manifest()["selection"])
        selection["allocation"] = {
            "ifeval": {"length_constraints:number_words": -1},
            "mmlu_pro": {"biology": 1, "law": 1},
            "bfcl": {"simple": 1, "irrelevance": 1},
        }
        with self.assertRaises(ValueError) as caught:
            manifest.per_stratum_counts(self._manifest(selection=selection))
        self.assertIn("non-negative", str(caught.exception))

    def test_a_manifest_without_the_three_suites_is_refused(self):
        value = self._manifest()
        del value["task_counts"]["bfcl"]
        value["manifest_sha256"] = manifest.manifest_digest(value)
        with self.assertRaises(ValueError):
            manifest.validate_manifest(value)

    def test_a_manifest_whose_seed_is_not_42_is_refused(self):
        with self.assertRaises(ValueError) as caught:
            manifest.validate_manifest(self._manifest(seed=41))
        self.assertIn("42", str(caught.exception))

    def test_a_manifest_whose_protocol_is_not_the_capability_suite_is_refused(self):
        with self.assertRaises(ValueError):
            manifest.validate_manifest(self._manifest(protocol="standard-100-v1"))

    def test_a_manifest_whose_item_counts_disagree_with_its_items_is_refused(self):
        with self.assertRaises(ValueError) as caught:
            manifest.validate_manifest(self._manifest(task_counts={"ifeval": 3, "mmlu_pro": 2, "bfcl": 2}))
        self.assertIn("item counts", str(caught.exception))

    def test_a_manifest_whose_allocation_does_not_sum_to_its_items_is_refused(self):
        selection = dict(self._manifest()["selection"])
        selection["allocation"] = {
            "ifeval": {"length_constraints:number_words": 1},
            "mmlu_pro": {"biology": 1, "law": 1},
            "bfcl": {"simple": 1, "irrelevance": 1},
        }
        with self.assertRaises(ValueError) as caught:
            manifest.validate_manifest(self._manifest(selection=selection))
        self.assertIn("ifeval", str(caught.exception))

    def test_a_duplicated_item_id_is_refused(self):
        items = [dict(item) for item in self._manifest()["items"]]
        items[1]["id"] = items[0]["id"]
        with self.assertRaises(ValueError) as caught:
            manifest.validate_manifest(self._manifest(items=items))
        self.assertIn("unique", str(caught.exception))

    def test_a_suite_with_no_items_is_refused(self):
        items = [item for item in self._manifest()["items"] if item["suite"] != "bfcl"]
        with self.assertRaises(ValueError) as caught:
            manifest.validate_manifest(
                self._manifest(items=items, task_counts={"ifeval": 2, "mmlu_pro": 2, "bfcl": 0})
            )
        self.assertIn("bfcl", str(caught.exception))

    def test_load_manifest_reads_and_validates_a_frozen_file(self):
        value = self._manifest()
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "manifest.json"
            path.write_text(json.dumps(value, indent=1), encoding="utf-8")
            self.assertEqual(manifest.load_manifest(path), value)
            broken = dict(value)
            broken["seed"] = 7
            path.write_text(json.dumps(broken), encoding="utf-8")
            with self.assertRaises(ValueError):
                manifest.load_manifest(path)


class ResolutionTests(unittest.TestCase):
    def test_the_resolution_reproduces_the_design_table(self):
        # 1.96 * sqrt(0.25/n) * 100, to one decimal. The design's §7 table prints BFCL's ±9.0 pp
        # for n=120; the formula gives 8.946, which is 8.9 at one decimal. 9.0 is not reachable
        # at any rounding this function could do, so the table (not the formula) is the loose one.
        for n, expected in ((60, 12.7), (150, 8.0), (120, 8.9), (20, 21.9)):
            self.assertAlmostEqual(manifest.resolution_pp(n), expected, places=1)

    def test_a_zero_or_negative_n_is_absent_not_zero(self):
        self.assertIsNone(manifest.resolution_pp(0))
        self.assertIsNone(manifest.resolution_pp(-1))

    def test_the_resolution_is_reproducible_from_the_parameters(self):
        self.assertAlmostEqual(
            manifest.resolution_pp(150), round(1.96 * (0.25 / 150) ** 0.5 * 100, 1), places=6
        )
        self.assertAlmostEqual(manifest.resolution_pp(150, p=0.1), 4.8, places=1)

    def test_a_degenerate_p_is_refused(self):
        with self.assertRaises(ValueError):
            manifest.resolution_pp(60, p=0.0)
        with self.assertRaises(ValueError):
            manifest.resolution_pp(60, p=1.0)


class DeterminismTests(unittest.TestCase):
    def test_a_manifest_in_another_key_order_gives_the_same_digests(self):
        value = _build_manifest()
        reordered = {key: value[key] for key in reversed(list(value))}
        self.assertEqual(manifest.manifest_digest(reordered), manifest.manifest_digest(value))
        self.assertEqual(manifest.suite_digest(reordered), manifest.suite_digest(value))
        manifest.validate_manifest(reordered)

    def test_a_manifest_with_its_items_in_another_order_gives_the_same_suite_digest(self):
        value = _build_manifest()
        shuffled = _build_manifest(items=list(reversed(value["items"])))
        self.assertEqual(manifest.suite_digest(shuffled), manifest.suite_digest(value))

    def test_a_manifest_with_its_models_in_another_order_gives_the_same_suite_digest(self):
        value = _build_manifest()
        shuffled = _build_manifest(models=list(reversed(value["models"])))
        self.assertEqual(manifest.suite_digest(shuffled), manifest.suite_digest(value))

    def test_the_selection_and_the_digest_are_identical_under_different_hash_seeds(self):
        outputs = []
        for seed in ("0", "1", "2", "random"):
            environment = {
                **os.environ,
                "PYTHONHASHSEED": seed,
                "PYTHONPATH": _SCRIPTS_DIR,
            }
            completed = subprocess.run(
                [sys.executable, "-c", _CHILD_PROBE],
                capture_output=True,
                text=True,
                env=environment,
                check=False,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertEqual(completed.stderr, "")
            outputs.append(completed.stdout)
        self.assertEqual(len(set(outputs)), 1)
        self.assertIn('"digest"', outputs[0])


if __name__ == "__main__":
    unittest.main()
