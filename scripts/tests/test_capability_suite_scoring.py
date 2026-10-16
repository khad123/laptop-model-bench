"""Tests for the scoring seam: MMLU-Pro scored, IFEval and BFCL deliberately not.

Design references: §10.2 (MMLU-Pro's letter comparison and its aggregate), §5.5 (an extraction
failure is a failure, not a dropped item), §5.1/§6.2 (one chance-correction, ten choices), §4 (no
second implementation of one measurement) and §6.1 (a version change is a new protocol, inside
``suite_digest``). The revision note of 2026-10-16 makes MMLU-Pro scored here and leaves IFEval's 25
checkers and BFCL's normalised-value matcher to the §10 plan.

The two functions this seam consumes are asserted by **object identity**, not by equality: a second
choice parser or a second chance-correction would drift, which is the anti-goal (§4).
"""

import inspect
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

import fetch_capability_suite_data as fetch
from capability_suite import manifest, scoring
from dashboard import stats
from standard100 import scoring as standard100_scoring


class SeamTests(unittest.TestCase):
    def test_ifeval_and_bfcl_items_are_unscored_not_wrong(self):
        for suite in ("ifeval", "bfcl"):
            self.assertIsNone(scoring.score_item(suite, {"id": "x"}, "some response")["correct"])

    def test_an_unscored_value_is_none_never_zero(self):
        result = scoring.score_item("bfcl", {}, "I")
        self.assertIsNone(result["correct"])
        self.assertIsNot(result["correct"], 0)
        self.assertIsNot(result["correct"], False)

    def test_a_mmlu_pro_letter_matching_the_gold_is_correct(self):
        # design 10.2: correct == 1 when the extracted letter equals answer_index (as a letter)
        result = scoring.score_item("mmlu_pro", {"gold": "I"}, "The answer is I")
        self.assertIs(result["correct"], True)
        self.assertEqual(result["parsed_answer"], "I")
        self.assertEqual(result["expected_answer"], "I")
        self.assertIsNone(result["failure_type"])

    def test_a_mmlu_pro_letter_differing_from_the_gold_is_wrong(self):
        result = scoring.score_item("mmlu_pro", {"gold": "I"}, "B")
        self.assertIs(result["correct"], False)
        self.assertEqual(result["parsed_answer"], "B")
        self.assertEqual(result["expected_answer"], "I")

    def test_a_mmlu_pro_output_with_no_letter_is_a_failure_not_an_exclusion(self):
        # design 5.5 / 10.2: extraction failure is a failure, not a dropped item
        result = scoring.score_item("mmlu_pro", {"gold": "I"}, "I am not sure.")
        self.assertIs(result["correct"], False)
        self.assertIsNone(result["parsed_answer"])
        self.assertEqual(result["failure_type"], "unparseable_answer")

    def test_the_mmlu_pro_letter_parser_is_the_standard_100_one(self):
        # object identity: a second choice parser would drift (design 4)
        self.assertIs(scoring.parse_choice, standard100_scoring.parse_choice)

    def test_the_chance_correction_is_the_existing_function(self):
        # design 5.1 / 6.2: one chance-correction in the tree
        self.assertIs(scoring.chance_corrected_score, stats.chance_corrected_score)

    def test_the_registry_covers_exactly_the_three_suites(self):
        self.assertEqual(sorted(scoring.SCORERS), sorted(manifest.SUITES))

    def test_an_unknown_suite_raises_rather_than_scoring_nothing(self):
        with self.assertRaises(ValueError):
            scoring.score_item("gpqa", {}, "x")
        with self.assertRaises(ValueError):
            scoring.is_scored("gpqa")

    def test_only_mmlu_pro_is_scored(self):
        self.assertTrue(scoring.is_scored("mmlu_pro"))
        self.assertFalse(scoring.is_scored("ifeval"))
        self.assertFalse(scoring.is_scored("bfcl"))

    def test_the_return_shape_is_the_standard_100_shape(self):
        # the same four keys standard100.scoring.score_task returns, for every suite
        standard_shape = sorted(standard100_scoring.score_task(
            {"category": "arc_challenge", "gold_answer": "A"}, "A"))
        self.assertEqual(
            standard_shape,
            ["correct", "expected_answer", "failure_type", "parsed_answer"])
        for suite in manifest.SUITES:
            with self.subTest(suite=suite):
                self.assertEqual(
                    sorted(scoring.score_item(suite, {"gold": "I"}, "I")), standard_shape)

    def test_the_seam_does_not_compute_tool_parse_mode(self):
        # acquisition is engine.py's; a scorer that guessed it would be a second implementation
        self.assertNotIn("tool_parse_mode", scoring.score_item("bfcl", {}, "x"))

    def test_the_scorer_takes_no_status_and_so_cannot_judge_a_failure(self):
        # a failed item is the runner's, recorded False with its own failure_type (R49)
        self.assertEqual(list(inspect.signature(scoring.score_item).parameters),
                         ["suite", "task", "response"])

    def test_a_failed_item_and_an_unscored_item_get_different_reasons(self):
        self.assertNotEqual(scoring.UNSCORED_FAILURE_TYPE, "generation_error")
        self.assertNotEqual(scoring.UNSCORED_FAILURE_TYPE, "requires_sandbox_score")
        self.assertNotEqual(scoring.UNSCORED_FAILURE_TYPE, "unparseable_answer")

    def test_the_unscored_dict_is_every_suite_the_registry_leaves_unchecked(self):
        # one dict, referenced by the two no-op entries, never rebuilt per call
        self.assertEqual(
            sorted(scoring.UNSCORED),
            ["correct", "expected_answer", "failure_type", "parsed_answer"])
        self.assertIsNone(scoring.UNSCORED["correct"])
        for suite in ("ifeval", "bfcl"):
            with self.subTest(suite=suite):
                self.assertEqual(scoring.score_item(suite, {"gold": "I"}, "I"), scoring.UNSCORED)

    def test_the_ten_choices_are_exactly_the_ten_labels(self):
        self.assertEqual(scoring.MMLU_PRO_CHOICES, tuple("ABCDEFGHIJ"))
        self.assertEqual(scoring.MMLU_PRO_NUM_CHOICES, 10)
        # object identity: the eligibility count has one home (manifest), not a second copy here
        self.assertIs(scoring.MMLU_PRO_NUM_CHOICES, manifest.MMLU_PRO_NUM_CHOICES)
        self.assertEqual(len(scoring.MMLU_PRO_CHOICES), scoring.MMLU_PRO_NUM_CHOICES)


class SummaryTests(unittest.TestCase):
    def test_the_summary_applies_the_ten_choice_chance_correction(self):
        # 8 correct of 10 at 10 choices -> (0.8 - 0.1) / 0.9 * 100 == 77.78
        records = [{"suite": "mmlu_pro", "status": "generated", "correct": index < 8,
                    "failure_type": None} for index in range(10)]
        summary = scoring.mmlu_pro_summary(records)
        self.assertEqual(summary["n"], 10)
        self.assertEqual(summary["correct"], 8)
        self.assertAlmostEqual(summary["raw_rate"], 0.8, places=6)
        self.assertAlmostEqual(summary["chance_corrected"], 77.78, places=2)

    def test_a_failed_item_counts_as_wrong_and_is_counted_separately(self):
        # design 5.5: failures stay visible and do not vanish from n
        records = [
            {"suite": "mmlu_pro", "status": "generated", "correct": True, "failure_type": None},
            {"suite": "mmlu_pro", "status": "generated", "correct": True, "failure_type": None},
            {"suite": "mmlu_pro", "status": "failed", "correct": False,
             "failure_type": "generation_error"},
            {"suite": "mmlu_pro", "status": "generated", "correct": False,
             "failure_type": "unparseable_answer"},
        ]
        summary = scoring.mmlu_pro_summary(records)
        self.assertEqual(summary["n"], 4)
        self.assertEqual(summary["correct"], 2)
        self.assertEqual(summary["extraction_failures"], 1)
        self.assertEqual(summary["unscored"], 0)
        self.assertAlmostEqual(summary["raw_rate"], 0.5, places=6)

    def test_an_unscored_record_is_never_folded_in_as_wrong(self):
        # correct None is counted under "unscored", never under "correct" and never as a failure
        records = [
            {"suite": "mmlu_pro", "status": "generated", "correct": True, "failure_type": None},
            {"suite": "mmlu_pro", "status": "generated", "correct": None,
             "failure_type": "awaiting_scorer"},
        ]
        summary = scoring.mmlu_pro_summary(records)
        self.assertEqual(summary["n"], 2)
        self.assertEqual(summary["correct"], 1)
        self.assertEqual(summary["unscored"], 1)
        self.assertEqual(summary["extraction_failures"], 0)

    def test_only_mmlu_pro_records_are_summarised(self):
        records = [
            {"suite": "mmlu_pro", "status": "generated", "correct": True, "failure_type": None},
            {"suite": "ifeval", "status": "generated", "correct": None,
             "failure_type": "awaiting_scorer"},
            {"suite": "bfcl", "status": "failed", "correct": False,
             "failure_type": "generation_error"},
        ]
        summary = scoring.mmlu_pro_summary(records)
        self.assertEqual(summary["n"], 1)
        self.assertEqual(summary["correct"], 1)
        self.assertEqual(summary["unscored"], 0)
        self.assertEqual(summary["extraction_failures"], 0)

    def test_no_records_yields_absent_rates_not_zero(self):
        summary = scoring.mmlu_pro_summary([])
        self.assertEqual(summary["n"], 0)
        self.assertIsNone(summary["raw_rate"])
        self.assertIsNone(summary["chance_corrected"])

    def test_only_unscored_suites_yields_absent_rates_not_zero(self):
        # a run that carries no mmlu_pro record has no denominator, so nothing is measured
        records = [
            {"suite": "ifeval", "status": "generated", "correct": None,
             "failure_type": "awaiting_scorer"},
        ]
        summary = scoring.mmlu_pro_summary(records)
        self.assertEqual(summary["n"], 0)
        self.assertIsNone(summary["raw_rate"])
        self.assertIsNone(summary["chance_corrected"])

    def test_the_summary_is_order_independent_and_pure(self):
        records = [
            {"suite": "mmlu_pro", "status": "generated", "correct": True, "failure_type": None},
            {"suite": "mmlu_pro", "status": "failed", "correct": False,
             "failure_type": "generation_error"},
            {"suite": "mmlu_pro", "status": "generated", "correct": None,
             "failure_type": "awaiting_scorer"},
        ]
        forward = scoring.mmlu_pro_summary(records)
        backward = scoring.mmlu_pro_summary(list(reversed(records)))
        self.assertEqual(forward, backward)
        self.assertEqual(records[0]["correct"], True)  # no input record was mutated

    def test_the_summary_keys_are_exactly_the_documented_six(self):
        self.assertEqual(
            sorted(scoring.mmlu_pro_summary([])),
            ["chance_corrected", "correct", "extraction_failures", "n", "raw_rate", "unscored"])


class MarkerTests(unittest.TestCase):
    def test_the_artifact_marker_declares_the_run_not_fully_scored(self):
        self.assertFalse(scoring.artifact_marker()["scored"])

    def test_the_marker_names_the_scored_and_the_unscored_suites(self):
        marker = scoring.artifact_marker()
        self.assertEqual(marker["scored_suites"], ["mmlu_pro"])
        self.assertEqual(sorted(marker["unscored_suites"]), ["bfcl", "ifeval"])

    def test_the_marker_carries_both_versions(self):
        marker = scoring.artifact_marker()
        self.assertEqual(marker["scorer_version"], scoring.SCORER_VERSION)
        self.assertEqual(marker["checker_version"], scoring.CHECKER_VERSION)

    def test_the_marker_suites_partition_the_registry(self):
        marker = scoring.artifact_marker()
        self.assertEqual(
            sorted(marker["scored_suites"] + marker["unscored_suites"]), sorted(manifest.SUITES))


def _digest_manifest(**overrides):
    """Return a minimal manifest that ``suite_digest`` accepts, carrying the module's versions."""
    value = {
        "sources": {"ifeval_input_data.jsonl": {"repo": "google/IFEval", "revision": "r"}},
        "selection": {
            "rule": "ascending selection key within each stratum",
            "allocation": {
                "ifeval": {"punctuation:no_comma": 1},
                "mmlu_pro": {"math": 1},
                "bfcl": {"simple": 1},
            },
        },
        "suite_counts": {"ifeval": 1, "mmlu_pro": 1, "bfcl": 1, "bfcl_irrelevance": 1},
        "prompt_template_version": {"ifeval": "ifeval-verbatim-v1"},
        "checker_version": scoring.CHECKER_VERSION,
        "scorer_version": scoring.SCORER_VERSION,
        "models": ["m.gguf"],
        "items": [
            {"id": "mmlu_pro:1", "stratum": "math", "payload_sha256": "a" * 64},
        ],
    }
    value.update(overrides)
    return value


class DigestTests(unittest.TestCase):
    def test_the_scorer_version_is_part_of_the_suite_digest(self):
        # bump SCORER_VERSION -> a different comparable_group (design 6.1's checker rule)
        baseline = _digest_manifest()
        bumped = _digest_manifest(scorer_version="capability-suite-mmlu-pro-v2")
        self.assertEqual(baseline["scorer_version"], scoring.SCORER_VERSION)
        self.assertNotEqual(manifest.suite_digest(baseline), manifest.suite_digest(bumped))
        self.assertNotEqual(manifest.comparable_group(baseline), manifest.comparable_group(bumped))

    def test_the_checker_version_is_part_of_the_suite_digest(self):
        baseline = _digest_manifest()
        bumped = _digest_manifest(checker_version="capability-suite-checkers-v1")
        self.assertEqual(baseline["checker_version"], scoring.CHECKER_VERSION)
        self.assertNotEqual(manifest.suite_digest(baseline), manifest.suite_digest(bumped))
        self.assertNotEqual(manifest.comparable_group(baseline), manifest.comparable_group(bumped))

    def test_the_fetch_scripts_version_literals_are_gone(self):
        # the two values have exactly one home (Task 2 review finding #4 / R58)
        # no module-level SCORER_VERSION or CHECKER_VERSION survives in fetch_capability_suite_data
        # and the fetch resolves them from scoring
        self.assertNotIn("SCORER_VERSION", vars(fetch))
        self.assertNotIn("CHECKER_VERSION", vars(fetch))
        source = Path(fetch.__file__).read_text(encoding="utf-8")
        self.assertNotIn("SCORER_VERSION =", source)
        self.assertNotIn("CHECKER_VERSION =", source)
        self.assertIs(fetch.scoring.SCORER_VERSION, scoring.SCORER_VERSION)
        self.assertIs(fetch.scoring.CHECKER_VERSION, scoring.CHECKER_VERSION)


if __name__ == "__main__":
    unittest.main()
