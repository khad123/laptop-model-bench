import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from dashboard import evidence, score


_SOURCE = "results/standard-100-v1/all-models-20261005/summary.json"
_MTIME = "2026-10-15T00:00:00+00:00"
_FOUR_CHOICE = ("arc_challenge", "hellaswag")

# evalplus 21/30 -> 70.00, gsm8k 20/25 -> 80.00, arc 15/20 -> 66.67,
# hellaswag 12/15 -> 73.33, practical 8/10 -> 80.00; mean = 74.00.
_FULL_COVERAGE = {
    "evalplus": (21, 30),
    "gsm8k": (20, 25),
    "arc_challenge": (15, 20),
    "hellaswag": (12, 15),
    "practical": (8, 10),
}


def _record(model_key, axis, metric, value=None, *, correct=None, n=None,
            num_choices=None, notes="", installed=True, model_path=None, label=None,
            comparable_group="standard-100-v1", protocol_version="v1"):
    return evidence.EvidenceRecord(
        model_key=model_key,
        model_label=label or f"{model_key}.gguf",
        model_file=f"{model_key}.gguf",
        model_path=model_path if model_path is not None
        else (f"/cache/{model_key}.gguf" if installed else None),
        axis=axis, metric=metric, value=value, unit="",
        correct=correct, n=n, num_choices=num_choices,
        protocol="standard-100-v1", protocol_version=protocol_version,
        comparable_group=comparable_group,
        source_path=_SOURCE, source_mtime=_MTIME,
        installed=installed, notes=notes,
    )


def _quality(model_key, category, correct, n, **kw):
    choices = 4 if category in _FOUR_CHOICE else None
    value = round(100 * correct / n, 2) if n else None
    return _record(model_key, "quality", category, value,
                   correct=correct, n=n, num_choices=choices, **kw)


def _model(model_key, categories, **kw):
    return [_quality(model_key, name, correct, n, **kw)
            for name, (correct, n) in categories.items()]


class IndexTests(unittest.TestCase):
    def test_index_is_equal_weight_mean_of_chance_corrected_categories(self):
        # arc 15/20 with 4 choices -> 66.67 (not 75); the raw mean would be 77.0
        ms = score.score_models(_model("a", _FULL_COVERAGE))[0]
        self.assertAlmostEqual(ms.quality_index, 74.0, places=2)
        self.assertNotEqual(ms.quality_index, 77.0)
        self.assertAlmostEqual(ms.categories["arc_challenge"].score, 66.67, places=2)

    def test_index_pulls_out_instruction_following(self):
        # spec 12.2: a non-index category must never enter the headline number
        records = _model("a", _FULL_COVERAGE)
        records.append(_record("a", "quality", "instruction", 0.0, correct=0, n=10))
        without = score.score_models(_model("a", _FULL_COVERAGE))[0]
        ms = score.score_models(records)[0]
        self.assertAlmostEqual(ms.quality_index, 74.0, places=2)
        self.assertEqual(ms.quality_index, without.quality_index)

    def test_category_below_chance_clamps_to_zero_in_the_index(self):
        # Jamba's 15% ARC (3/20) is below the 25% baseline -> contributes 0.0, not 15.0
        records = _model("jamba", {
            "evalplus": (30, 30),
            "gsm8k": (25, 25),
            "arc_challenge": (3, 20),
            "hellaswag": (15, 15),
            "practical": (10, 10),
        })
        ms = score.score_models(records)[0]
        self.assertEqual(ms.categories["arc_challenge"].score, 0.0)
        self.assertAlmostEqual(ms.quality_index, 80.0, places=2)

    def test_generative_categories_keep_the_raw_percent(self):
        # spec 5.2: no chance correction where there is no chance baseline
        ms = score.score_models(_model("a", {"evalplus": (21, 30)}))[0]
        self.assertEqual(ms.categories["evalplus"].score, 70.0)
        self.assertNotEqual(ms.categories["evalplus"].score, 60.0)

    def test_partial_coverage_is_flagged(self):
        categories = {name: counts for name, counts in _FULL_COVERAGE.items()
                      if name != "practical"}
        ms = score.score_models(_model("a", categories))[0]
        self.assertTrue(ms.is_partial)
        self.assertIsNone(ms.categories["practical"].score)
        contributing = [c for c in ms.categories.values() if c.score is not None]
        self.assertEqual(len(contributing), 4)
        self.assertAlmostEqual(ms.quality_index, (70.0 + 80.0 + 66.67 + 73.33) / 4, places=2)

    def test_full_coverage_is_not_partial(self):
        ms = score.score_models(_model("a", _FULL_COVERAGE))[0]
        self.assertFalse(ms.is_partial)

    def test_index_se_is_propagated_from_categories(self):
        # evalplus half-width 16.3986, gsm8k 15.68 -> sqrt(sum of squares) / 2 = 11.34
        ms = score.score_models(_model("a", {"evalplus": (21, 30), "gsm8k": (20, 25)}))[0]
        self.assertAlmostEqual(ms.quality_index, 75.0, places=2)
        self.assertAlmostEqual(ms.quality_index_se, 11.34, places=2)

    def test_category_interval_is_on_the_same_percent_scale_as_the_score(self):
        cat = score.score_models(_model("a", {"arc_challenge": (15, 20)}))[0].categories[
            "arc_challenge"]
        low, high = cat.interval
        self.assertLess(low, cat.score)
        self.assertGreater(high, cat.score)
        self.assertLessEqual(high, 100.0)

    def test_low_power_categories_are_marked(self):
        ms = score.score_models(_model("a", {"evalplus": (30, 30), "gsm8k": (20, 25)}))[0]
        self.assertEqual(ms.categories["evalplus"].notes, "")
        self.assertIn(score.LOW_POWER_NOTE, ms.categories["gsm8k"].notes)

    def test_zero_n_category_is_none_not_an_error(self):
        ms = score.score_models(_model("a", {"arc_challenge": (0, 0)}))[0]
        self.assertIsNone(ms.categories["arc_challenge"].score)
        self.assertEqual(ms.categories["arc_challenge"].n, 0)
        self.assertIsNone(ms.quality_index)
        self.assertTrue(ms.is_partial)

    def test_unknown_correctness_is_not_counted_as_zero(self):
        records = [_record("a", "quality", "arc_challenge", None, correct=None, n=None,
                           num_choices=4)]
        ms = score.score_models(records)[0]
        self.assertIsNone(ms.categories["arc_challenge"].score)
        self.assertIsNone(ms.quality_index)

    def test_categories_are_the_five_index_categories(self):
        ms = score.score_models(_model("a", _FULL_COVERAGE))[0]
        self.assertEqual(tuple(ms.categories), score.INDEX_CATEGORIES)

    def test_single_and_five_run_categories_do_not_divide_by_zero(self):
        # boundary sizes: n=1 and n=5 (n=0 is covered separately)
        ms = score.score_models(_model("a", {"arc_challenge": (1, 1), "gsm8k": (3, 5)}))[0]
        self.assertEqual(ms.categories["arc_challenge"].score, 100.0)
        self.assertEqual(ms.categories["gsm8k"].score, 60.0)
        self.assertAlmostEqual(ms.quality_index, 80.0, places=2)
        self.assertIn(score.LOW_POWER_NOTE, ms.categories["gsm8k"].notes)


class TieGroupTests(unittest.TestCase):
    def test_identical_evalplus_scores_are_tied(self):
        # MiniCPM5-2B 21/30 and Phi-4-mini 21/30 are a genuine tie at n=30
        records = (_model("minicpm5-2b-q4_k_m", {"evalplus": (21, 30)})
                   + _model("microsoft_phi-4-mini-instruct-q4_k_m", {"evalplus": (21, 30)}))
        groups = score.tie_groups(score.score_models(records))
        self.assertEqual(groups, [["microsoft_phi-4-mini-instruct-q4_k_m",
                                   "minicpm5-2b-q4_k_m"]])

    def test_clearly_separated_models_are_not_tied(self):
        records = (_model("low", {"evalplus": (5, 30)})
                   + _model("high", {"evalplus": (29, 30)}))
        groups = score.tie_groups(score.score_models(records))
        self.assertEqual(groups, [["high"], ["low"]])

    def test_tie_propagates_from_any_category_to_the_index_level(self):
        # spec 12.7: tied when the index overlaps OR any shared category does
        strong = _model("strong", {
            "evalplus": (30, 30), "gsm8k": (25, 25), "arc_challenge": (20, 20),
            "hellaswag": (15, 15), "practical": (10, 10),
        })
        weak = _model("weak", {
            "evalplus": (0, 30), "gsm8k": (0, 25), "arc_challenge": (5, 20),
            "hellaswag": (3, 15), "practical": (10, 10),
        })
        scores = score.score_models(strong + weak)
        by_key = {s.model_key: s for s in scores}
        gap = by_key["strong"].quality_index - by_key["weak"].quality_index
        joined = by_key["strong"].quality_index_se + by_key["weak"].quality_index_se
        self.assertGreater(gap, joined)
        self.assertEqual(score.tie_groups(scores), [["strong", "weak"]])

    def test_single_model_is_its_own_group(self):
        scores = score.score_models(_model("solo", {"evalplus": (21, 30)}))
        self.assertEqual(score.tie_groups(scores), [["solo"]])

    def test_models_without_intervals_are_their_own_groups(self):
        records = (_model("a", {"evalplus": (21, 30)})
                   + [_record("b", "speed", "decode_tokens_per_second", 9.0, notes="llama-bench")])
        self.assertEqual(score.tie_groups(score.score_models(records)), [["a"], ["b"]])

    def test_tied_with_is_symmetric_and_excludes_self(self):
        records = (_model("a", {"evalplus": (21, 30)})
                   + _model("b", {"evalplus": (21, 30)})
                   + _model("c", {"evalplus": (29, 30)}))
        scores = {s.model_key: s for s in score.score_models(records)}
        for key, ms in scores.items():
            self.assertNotIn(key, ms.tied_with)
            for other in ms.tied_with:
                self.assertIn(key, scores[other].tied_with)
        self.assertIn("b", scores["a"].tied_with)
        self.assertNotIn("c", scores["a"].tied_with)

    def test_transitive_cluster_does_not_collapse_into_one_rank(self):
        # a ties b, b ties c, but a does not tie c (spec 12.7 is a pairwise rule)
        records = (_model("a", {"evalplus": (23, 30)})
                   + _model("b", {"evalplus": (29, 30)})
                   + _model("c", {"evalplus": (30, 30)}))
        scores = score.score_models(records)
        by_key = {s.model_key: s for s in scores}
        self.assertIn("b", by_key["a"].tied_with)
        self.assertNotIn("c", by_key["a"].tied_with)
        self.assertIn("b", by_key["c"].tied_with)
        self.assertEqual(score.tie_groups(scores), [["a", "b", "c"]])
        ranks = score.competition_rank(scores)
        self.assertNotEqual(ranks["a"], ranks["c"])
        self.assertEqual(ranks["b"], ranks["c"])

    def test_unranked_models_are_absent_from_competition_rank(self):
        records = (_model("a", {"evalplus": (21, 30)})
                   + [_record("b", "speed", "decode_tokens_per_second", 9.0, notes="llama-bench")])
        ranks = score.competition_rank(score.score_models(records))
        self.assertEqual(set(ranks), {"a"})

    def test_shared_rank_implies_mutual_tie(self):
        # R41: the one direction competition_rank guarantees. A transitive chain and a pair
        # are both covered, so a shared rank can only come from a mutual tie.
        records = (_model("a", {"evalplus": (23, 30)})
                   + _model("b", {"evalplus": (29, 30)})
                   + _model("c", {"evalplus": (30, 30)})
                   + _model("d", {"evalplus": (30, 30)}))
        scores = score.score_models(records)
        by_key = {s.model_key: s for s in scores}
        ranks = score.competition_rank(scores)
        for first in scores:
            for second in scores:
                if first.model_key == second.model_key:
                    continue
                if ranks[first.model_key] == ranks[second.model_key]:
                    self.assertIn(second.model_key, first.tied_with,
                                  (first.model_key, second.model_key))

    def test_mutually_tied_models_can_still_receive_different_ranks(self):
        # R41 characterisation: the converse (mutual tie => shared rank) does not hold,
        # because the tie relation is not transitive (a~b, b~c, but a not~c).
        records = (_model("a", {"evalplus": (23, 30)})
                   + _model("b", {"evalplus": (29, 30)})
                   + _model("c", {"evalplus": (30, 30)}))
        scores = score.score_models(records)
        by_key = {s.model_key: s for s in scores}
        ranks = score.competition_rank(scores)
        self.assertIn("b", by_key["a"].tied_with)
        self.assertNotIn("c", by_key["a"].tied_with)
        self.assertNotEqual(ranks["a"], ranks["c"])


class ComparableGroupTests(unittest.TestCase):
    """R43: spec 6.1's comparability guard, enforced rather than assumed."""

    def test_conflicting_category_groups_select_neither(self):
        # the planned spec 12.3 case: same metric, two protocol versions
        records = [_record("a", "quality", "evalplus", 70.0, correct=21, n=30,
                           comparable_group="standard-100-v1", protocol_version="v1"),
                   _record("a", "quality", "evalplus", 84.1, correct=138, n=164,
                           comparable_group="evalplus-164-reasoning-off",
                           protocol_version="164")]
        ms = score.score_models(records)[0]
        self.assertIsNone(ms.categories["evalplus"].score)
        self.assertIsNone(ms.categories["evalplus"].interval)
        self.assertIsNone(ms.quality_index)
        self.assertNotEqual(ms.categories["evalplus"].score, 70.0)
        self.assertNotEqual(ms.categories["evalplus"].score, 84.1)

    def test_a_single_comparable_group_still_scores(self):
        ms = score.score_models(_model("a", {"evalplus": (21, 30)}))[0]
        self.assertAlmostEqual(ms.categories["evalplus"].score, 70.0, places=2)

    def test_conflicting_metric_groups_leave_the_scalar_unset(self):
        records = (_model("a", {"evalplus": (21, 30)})
                   + [_record("a", "speed", "decode_tokens_per_second", 24.38,
                              notes="llama-bench", comparable_group="llama-bench-20261004"),
                      _record("a", "speed", "decode_tokens_per_second", 9.0,
                              notes="standard-100-in-run", comparable_group="standard-100-v1")])
        ms = score.score_models(records)[0]
        self.assertIsNone(ms.decode_tokens_per_second)
        self.assertNotEqual(ms.decode_tokens_per_second, 24.38)
        self.assertNotEqual(ms.decode_tokens_per_second, 9.0)


class TruncationTests(unittest.TestCase):
    """R44: the inferred truncation share is carried, never fabricated."""

    def test_truncation_stat_is_carried_onto_the_score(self):
        stat = evidence.TruncationStat(rate=0.04, n=100,
                                       notes="inferred, not measured: 4 of 100 tasks hit ...")
        ms = score.score_models(_model("a", {"evalplus": (21, 30)}), {"a": stat})[0]
        self.assertEqual(ms.truncation_rate, 0.04)
        self.assertIn("inferred", ms.truncation_note)

    def test_absent_truncation_is_none_not_zero(self):
        ms = score.score_models(_model("a", {"evalplus": (21, 30)}))[0]
        self.assertIsNone(ms.truncation_rate)
        self.assertEqual(ms.truncation_note, "")


class FitAndUsabilityTests(unittest.TestCase):
    def test_fits_is_none_when_peak_rss_unknown(self):
        ms = score.score_models(_model("a", {"evalplus": (21, 30)}))[0]
        self.assertIsNone(ms.peak_rss_gib)
        self.assertIsNone(ms.fits)
        self.assertEqual(ms.fit_verdict, score.FIT_VERDICT_NOT_MEASURED)
        self.assertIsNone(ms.headroom_gib)

    def test_legacy_swap_out_data_is_indeterminate_never_does_not_fit(self):
        # R48: peak swap USED alone cannot support a verdict - it conflates kernel
        # housekeeping with memory pressure on a zram machine. The honest verdict is
        # "indeterminate" with a stated reason, and specifically not "does not fit".
        records = (_model("legacy", {"evalplus": (21, 30)})
                   + [_record("legacy", "resource", "peak_rss_gib", 5.1394),
                      _record("legacy", "resource", "peak_swap_used_gib", 2.454002)])
        ms = score.score_models(records)[0]
        self.assertIsNone(ms.fits)
        self.assertEqual(ms.fit_verdict, score.FIT_VERDICT_INDETERMINATE)
        self.assertNotEqual(ms.fit_verdict, score.FIT_VERDICT_DOES_NOT_FIT)
        self.assertTrue(ms.fit_reason)

    def test_not_measured_and_indeterminate_are_distinct(self):
        # R43's lesson: two em dashes must not mean the same thing
        measured = score.score_models(
            _model("a", {"evalplus": (21, 30)})
            + [_record("a", "resource", "peak_rss_gib", 3.0)])[0]
        unmeasured = score.score_models(_model("b", {"evalplus": (21, 30)}))[0]
        self.assertEqual(measured.fit_verdict, score.FIT_VERDICT_INDETERMINATE)
        self.assertEqual(unmeasured.fit_verdict, score.FIT_VERDICT_NOT_MEASURED)
        self.assertNotEqual(measured.fit_verdict, unmeasured.fit_verdict)
        self.assertNotEqual(measured.fit_reason, unmeasured.fit_reason)

    def test_corrected_criterion_fits_when_all_three_limbs_hold(self):
        # the live measurement R48 rests on: 1072 MiB RSS, ~1.3 MiB swap-in, 3.9 GiB free
        records = (_model("fit", {"evalplus": (21, 30)})
                   + [_record("fit", "resource", "peak_rss_gib", 1072 / 1024),
                      _record("fit", "resource", "peak_swap_used_gib", 49.1 / 1024),
                      _record("fit", "resource", "swap_in_gib", 1.296 / 1024),
                      _record("fit", "resource", "available_ram_gib", 3.9)])
        ms = score.score_models(records)[0]
        self.assertTrue(ms.fits)
        self.assertEqual(ms.fit_verdict, score.FIT_VERDICT_FITS)

    def test_corrected_criterion_does_not_fit_when_swap_in_is_not_negligible(self):
        records = (_model("page", {"evalplus": (21, 30)})
                   + [_record("page", "resource", "peak_rss_gib", 2.0),
                      _record("page", "resource", "swap_in_gib", 0.5),
                      _record("page", "resource", "available_ram_gib", 6.0)])
        ms = score.score_models(records)[0]
        self.assertFalse(ms.fits)
        self.assertEqual(ms.fit_verdict, score.FIT_VERDICT_DOES_NOT_FIT)
        self.assertIn("swap-in", ms.fit_reason)

    def test_corrected_criterion_does_not_fit_when_rss_exceeds_budget(self):
        records = (_model("over", {"evalplus": (21, 30)})
                   + [_record("over", "resource", "peak_rss_gib", 7.6),
                      _record("over", "resource", "swap_in_gib", 0.0),
                      _record("over", "resource", "available_ram_gib", 0.5)])
        over = score.score_models(records)[0]
        self.assertFalse(over.fits)
        self.assertEqual(over.fit_verdict, score.FIT_VERDICT_DOES_NOT_FIT)
        self.assertIn("peak RSS", over.fit_reason)
        self.assertAlmostEqual(over.headroom_gib, -0.2, places=4)

    def test_corrected_criterion_does_not_fit_without_run_time_ram_headroom(self):
        records = (_model("tight", {"evalplus": (21, 30)})
                   + [_record("tight", "resource", "peak_rss_gib", 5.0),
                      _record("tight", "resource", "swap_in_gib", 0.0),
                      _record("tight", "resource", "available_ram_gib", 4.0)])
        ms = score.score_models(records)[0]
        self.assertFalse(ms.fits)
        self.assertEqual(ms.fit_verdict, score.FIT_VERDICT_DOES_NOT_FIT)
        self.assertIn("available RAM", ms.fit_reason)

    def test_indeterminate_reason_names_only_the_missing_key_when_swap_in_is_absent(self):
        # swap_in present, available RAM absent -> the reason must not claim swap-in missing
        records = (_model("half", {"evalplus": (21, 30)})
                   + [_record("half", "resource", "peak_rss_gib", 3.0),
                      _record("half", "resource", "swap_in_gib", 0.001)])
        ms = score.score_models(records)[0]
        self.assertIsNone(ms.fits)
        self.assertEqual(ms.fit_verdict, score.FIT_VERDICT_INDETERMINATE)
        self.assertIn("available RAM", ms.fit_reason)
        self.assertNotIn("swap-in", ms.fit_reason)
        self.assertNotIn("legacy", ms.fit_reason)

    def test_indeterminate_reason_names_only_the_missing_key_when_available_ram_is_absent(self):
        # available RAM present, swap_in absent -> the reason must not claim RAM missing
        records = (_model("half", {"evalplus": (21, 30)})
                   + [_record("half", "resource", "peak_rss_gib", 3.0),
                      _record("half", "resource", "available_ram_gib", 6.0)])
        ms = score.score_models(records)[0]
        self.assertIsNone(ms.fits)
        self.assertEqual(ms.fit_verdict, score.FIT_VERDICT_INDETERMINATE)
        self.assertIn("swap-in", ms.fit_reason)
        self.assertNotIn("available RAM", ms.fit_reason)
        self.assertNotIn("legacy", ms.fit_reason)

    def test_legacy_both_keys_absent_keeps_the_legacy_reason(self):
        records = (_model("legacy", {"evalplus": (21, 30)})
                   + [_record("legacy", "resource", "peak_rss_gib", 3.0),
                      _record("legacy", "resource", "peak_swap_used_gib", 1.5)])
        ms = score.score_models(records)[0]
        self.assertEqual(ms.fit_verdict, score.FIT_VERDICT_INDETERMINATE)
        self.assertIn("legacy artifact", ms.fit_reason)
        self.assertIn("kernel housekeeping", ms.fit_reason)

    def test_peak_swap_used_gib_is_read_from_its_metric_record(self):
        # R18/R37: the swap figure comes from its own metric name, and is None (never zero)
        # when the run recorded no swap metric. R48: it no longer decides the fit verdict.
        records = (_model("phi", {"evalplus": (21, 30)})
                   + [_record("phi", "resource", "elapsed_seconds", 1390.011),
                      _record("phi", "resource", "peak_swap_used_gib", 2.454002),
                      _record("phi", "resource", "peak_rss_gib", 5.1394)])
        phi = score.score_models(records)[0]
        self.assertEqual(phi.peak_swap_used_gib, 2.454002)
        self.assertEqual(phi.peak_rss_gib, 5.1394)
        self.assertIsNone(phi.fits)
        self.assertEqual(phi.fit_verdict, score.FIT_VERDICT_INDETERMINATE)
        self.assertIsNone(score.score_models(_model("a", {"evalplus": (21, 30)}))[
            0].peak_swap_used_gib)

    def test_fits_is_none_when_swap_is_unknown(self):
        # RSS known but no swap-in/available-RAM telemetry -> indeterminate, never a false
        # "does not fit" and never a false True
        records = (_model("a", {"evalplus": (21, 30)})
                   + [_record("a", "resource", "peak_rss_gib", 3.0)])
        ms = score.score_models(records)[0]
        self.assertIsNone(ms.fits)
        self.assertEqual(ms.fit_verdict, score.FIT_VERDICT_INDETERMINATE)

    def test_elapsed_seconds_is_never_read_as_ram(self):
        records = (_model("a", {"evalplus": (21, 30)})
                   + [_record("a", "resource", "elapsed_seconds", 335.0)])
        ms = score.score_models(records)[0]
        self.assertIsNone(ms.peak_rss_gib)
        self.assertIsNone(ms.fits)

    def test_loop_stop_rate_at_threshold_marks_unusable(self):
        records = (_model("a", {"evalplus": (21, 30)})
                   + [_record("a", "reliability", "loop_stop_rate", 0.5),
                      _record("a", "reliability", "loop_stop_counts", 2.0, notes="2 of 4")])
        ms = score.score_models(records)[0]
        self.assertTrue(ms.unusable)
        self.assertIn("loop-stop", ms.unusable_reason)
        self.assertEqual(ms.loop_stop_counts, "2 of 4")

    def test_loop_stop_rate_below_threshold_is_usable(self):
        records = (_model("a", {"evalplus": (21, 30)})
                   + [_record("a", "reliability", "loop_stop_rate", 0.4)])
        self.assertFalse(score.score_models(records)[0].unusable)

    def test_format_compliance_alone_marks_unusable(self):
        # Jamba and LFM2.5 are absent from the app batch: their loop-stop rate is None
        records = (_model("jamba", {"evalplus": (21, 30)})
                   + [_record("jamba", "reliability", "format_compliance", 0.08)])
        ms = score.score_models(records)[0]
        self.assertIsNone(ms.loop_stop_rate)
        self.assertEqual(ms.format_compliance, 0.08)
        self.assertTrue(ms.unusable)
        self.assertIn("format compliance", ms.unusable_reason)

    def test_format_compliance_at_the_boundary_is_usable(self):
        # MiniCPM5-1B sits at exactly 0.50 on the measured (0.70-capped) scale
        records = (_model("edge", {"evalplus": (21, 30)})
                   + [_record("edge", "reliability", "format_compliance", 0.5)])
        self.assertFalse(score.score_models(records)[0].unusable)

    def test_both_unusable_limbs_are_recorded(self):
        records = (_model("both", {"evalplus": (21, 30)})
                   + [_record("both", "reliability", "loop_stop_rate", 1.0),
                      _record("both", "reliability", "format_compliance", 0.1)])
        ms = score.score_models(records)[0]
        self.assertTrue(ms.unusable)
        self.assertIn("loop-stop", ms.unusable_reason)
        self.assertIn("format compliance", ms.unusable_reason)

    def test_unusable_flag_never_removes_the_model_from_the_list(self):
        records = (_model("good", {"evalplus": (21, 30)})
                   + _model("bad", {"evalplus": (21, 30)})
                   + [_record("bad", "reliability", "loop_stop_rate", 1.0)])
        scores = score.score_models(records)
        self.assertEqual([s.model_key for s in scores], ["bad", "good"])
        self.assertTrue(next(s for s in scores if s.model_key == "bad").unusable)

    def test_speed_source_is_the_record_notes(self):
        records = (_model("a", {"evalplus": (21, 30)})
                   + [_record("a", "speed", "decode_tokens_per_second", 24.38,
                              notes="llama-bench")])
        ms = score.score_models(records)[0]
        self.assertEqual(ms.decode_tokens_per_second, 24.38)
        self.assertEqual(ms.speed_source, "llama-bench")

    def test_size_gib_is_read_from_the_model_file_when_present(self):
        with tempfile.TemporaryDirectory() as tmp:
            model_file = Path(tmp) / "m.gguf"
            with model_file.open("wb") as stream:
                stream.truncate(3 * 2 ** 30)
            records = [_quality("a", "evalplus", 21, 30, model_path=str(model_file))]
            ms = score.score_models(records)[0]
        self.assertAlmostEqual(ms.size_gib, 3.0, places=3)

    def test_size_gib_is_none_when_the_file_is_absent(self):
        records = _model("a", {"evalplus": (21, 30)}, installed=False,
                         model_path="/nope/m.gguf")
        self.assertIsNone(score.score_models(records)[0].size_gib)

    def test_size_gib_is_none_when_not_installed_even_if_the_file_exists(self):
        with tempfile.TemporaryDirectory() as tmp:
            model_file = Path(tmp) / "m.gguf"
            with model_file.open("wb") as stream:
                stream.truncate(3 * 2 ** 30)
            records = _model("a", {"evalplus": (21, 30)}, installed=False,
                             model_path=str(model_file))
            ms = score.score_models(records)[0]
        self.assertFalse(ms.installed)
        self.assertIsNone(ms.size_gib)


class UniverseTests(unittest.TestCase):
    def test_installed_but_unmeasured_model_appears_with_null_scores(self):
        # Review Focus #4: Ministral has no complete summary but must still be a row
        key = "ministral-3-3b-reasoning-2512-q4_k_m"
        records = (_model("measured", {"evalplus": (21, 30)})
                   + [_record(key, "reliability", "loop_stop_rate", 0.4),
                      _record(key, "reliability", "loop_stop_counts", 2.0, notes="2 of 5")])
        scores = score.score_models(records)
        self.assertEqual([s.model_key for s in scores], ["measured", key])
        ministral = next(s for s in scores if s.model_key == key)
        self.assertTrue(ministral.installed)
        self.assertIsNone(ministral.quality_index)
        self.assertIsNone(ministral.quality_index_se)
        self.assertTrue(ministral.is_partial)
        self.assertFalse(ministral.unusable)

    def test_speed_only_model_appears_with_null_quality(self):
        records = [_record("qwen_qwen3.5-4b-q4_k_m", "speed",
                           "decode_tokens_per_second", 6.21, notes="llama-bench")]
        ms = score.score_models(records)[0]
        self.assertEqual(ms.model_key, "qwen_qwen3.5-4b-q4_k_m")
        self.assertIsNone(ms.quality_index)
        self.assertIsNone(ms.fits)
        self.assertEqual(ms.decode_tokens_per_second, 6.21)

    def test_empty_store_scores_to_nothing(self):
        self.assertEqual(score.score_models([]), [])

    def test_scoring_is_deterministic_and_independent_of_record_order(self):
        records = _model("a", _FULL_COVERAGE)
        forward = score.score_models(records)
        reversed_records = list(reversed(records))
        self.assertEqual(forward, score.score_models(reversed_records))


_ROOT = Path(__file__).parents[2]
_STANDARD100_SUMMARY = (_ROOT / "results" / "standard-100-v1" / "all-models-20261005"
                        / "summary.json")


@unittest.skipUnless(_STANDARD100_SUMMARY.exists(), "real Standard-100 artifact not present")
class RealArtifactRankTests(unittest.TestCase):
    NANBEIGE = "nanbeige4.2-3b-q4_k_m"
    LFM = "lfm2.5-1.2b-thinking-q4_k_m"

    @classmethod
    def setUpClass(cls):
        cls.scores = score.score_models(evidence.build_evidence_store(_ROOT, {}))
        cls.by_key = {item.model_key: item for item in cls.scores}
        cls.ranks = score.competition_rank(cls.scores)
        cls.groups = score.tie_groups(cls.scores)

    def test_nanbeige_and_lfm2_5_share_a_cluster_but_are_not_mutually_tied(self):
        nanbeige = self.by_key[self.NANBEIGE]
        lfm = self.by_key[self.LFM]
        self.assertAlmostEqual(nanbeige.quality_index, 77.15, places=2)
        self.assertAlmostEqual(nanbeige.quality_index_se, 8.87, places=2)
        self.assertAlmostEqual(lfm.quality_index, 0.0, places=2)
        self.assertAlmostEqual(lfm.quality_index_se, 2.03, places=2)
        self.assertNotIn(self.LFM, nanbeige.tied_with)
        self.assertNotIn(self.NANBEIGE, lfm.tied_with)
        cluster = next(group for group in self.groups if self.NANBEIGE in group)
        self.assertIn(self.LFM, cluster)

    def test_nanbeige_and_lfm2_5_have_different_competition_ranks(self):
        self.assertNotEqual(self.ranks[self.NANBEIGE], self.ranks[self.LFM])

    def test_shared_rank_implies_mutual_tie_on_real_data(self):
        # R41: the surviving direction holds for every ranked pair on the real store.
        for first in self.scores:
            if first.model_key not in self.ranks:
                continue
            for second in self.scores:
                if second.model_key == first.model_key:
                    continue
                if second.model_key not in self.ranks:
                    continue
                if self.ranks[first.model_key] == self.ranks[second.model_key]:
                    self.assertIn(second.model_key, first.tied_with,
                                  (first.model_key, second.model_key))

    def test_the_converse_is_false_on_real_data(self):
        # R41 characterisation: 20 of the 86 mutually-tied pairs carry different ranks, so
        # "mutually tied => shared rank" is false and must not be claimed.
        pairs = 0
        mismatches = 0
        for first in self.scores:
            for key in first.tied_with:
                if key < first.model_key:  # count each unordered pair once
                    continue
                second = self.by_key[key]
                pairs += 1
                if self.ranks.get(first.model_key) != self.ranks.get(second.model_key):
                    mismatches += 1
        self.assertEqual(pairs, 86)
        self.assertGreater(mismatches, 0)
        # a concrete witness: at least one model mutually tied with jamba carries a rank
        # different from jamba's own
        jamba = self.by_key["jamba-reasoning-3b-q4_k_m"]
        jamba_rank = self.ranks["jamba-reasoning-3b-q4_k_m"]
        self.assertTrue([key for key in jamba.tied_with
                         if self.ranks.get(key) != jamba_rank])

    def test_fit_verdict_counts_are_frozen_on_the_real_store(self):
        # R48 + the clean baseline: the legacy artifacts carry only peak swap used, so the
        # Standard-100 rows assert no verdict. Three of them (the clean-baseline models) are
        # now "not measured" rather than "indeterminate", because that second protocol
        # reports the same peak_rss_gib metric and spec 6.1 refuses to select between two
        # comparable groups - see the audit's comparable_group_conflict findings. The clean
        # baseline's own verdicts are asserted in its section, not in these rows.
        counts: dict[str, int] = {}
        for item in self.scores:
            counts[item.fit_verdict] = counts.get(item.fit_verdict, 0) + 1
        self.assertEqual(counts, {score.FIT_VERDICT_INDETERMINATE: 11,
                                  score.FIT_VERDICT_NOT_MEASURED: 7})

    def test_no_fit_verdict_is_asserted_for_the_legacy_artifacts(self):
        self.assertEqual([item.model_key for item in self.scores if item.fits is not None], [])
        for item in self.scores:
            self.assertNotEqual(item.fit_verdict, score.FIT_VERDICT_DOES_NOT_FIT)


if __name__ == "__main__":
    unittest.main()
