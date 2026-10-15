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
            num_choices=None, notes="", installed=True, model_path=None, label=None):
    return evidence.EvidenceRecord(
        model_key=model_key,
        model_label=label or f"{model_key}.gguf",
        model_file=f"{model_key}.gguf",
        model_path=model_path if model_path is not None
        else (f"/cache/{model_key}.gguf" if installed else None),
        axis=axis, metric=metric, value=value, unit="",
        correct=correct, n=n, num_choices=num_choices,
        protocol="standard-100-v1", protocol_version="v1",
        comparable_group="standard-100-v1",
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


class FitAndUsabilityTests(unittest.TestCase):
    def test_fits_is_none_when_peak_rss_unknown(self):
        ms = score.score_models(_model("a", {"evalplus": (21, 30)}))[0]
        self.assertIsNone(ms.peak_rss_gib)
        self.assertIsNone(ms.fits)
        self.assertIsNone(ms.headroom_gib)

    def test_fits_false_when_peak_rss_exceeds_budget(self):
        records = (_model("over", {"evalplus": (21, 30)})
                   + [_record("over", "resource", "peak_rss_gib", 7.6),
                      _record("over", "resource", "elapsed_seconds", 335.0)])
        over = score.score_models(records)[0]
        self.assertEqual(over.peak_rss_gib, 7.6)
        self.assertFalse(over.fits)
        self.assertAlmostEqual(over.headroom_gib, -0.2, places=4)

    def test_fits_true_below_budget(self):
        records = (_model("phi", {"evalplus": (21, 30)})
                   + [_record("phi", "resource", "peak_rss_gib", 5.1394)])
        phi = score.score_models(records)[0]
        self.assertTrue(phi.fits)
        self.assertAlmostEqual(phi.headroom_gib, 2.2606, places=4)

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


if __name__ == "__main__":
    unittest.main()
