import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from dashboard import stats


class ChanceCorrectionTests(unittest.TestCase):
    def test_four_choice_matches_huggingface_formula(self):
        # (0.75 - 0.25) / (1 - 0.25) = 0.6667
        self.assertAlmostEqual(stats.chance_corrected_score(15, 20, 4), 66.67, places=2)

    def test_perfect_score_is_one_hundred(self):
        self.assertAlmostEqual(stats.chance_corrected_score(20, 20, 4), 100.0, places=2)

    def test_exactly_at_chance_is_zero(self):
        self.assertAlmostEqual(stats.chance_corrected_score(5, 20, 4), 0.0, places=2)

    def test_below_chance_clamps_to_zero_not_negative(self):
        # Jamba scored 15% on ARC-Challenge with 4 choices -> below the 25% baseline
        self.assertEqual(stats.chance_corrected_score(3, 20, 4), 0.0)

    def test_two_choice_tasks_use_their_own_baseline(self):
        self.assertAlmostEqual(stats.chance_corrected_score(8, 10, 2), 60.0, places=2)

    def test_returns_none_when_undefined(self):
        self.assertIsNone(stats.chance_corrected_score(0, 0, 4))
        self.assertIsNone(stats.chance_corrected_score(1, 2, 1))
        self.assertIsNone(stats.chance_corrected_score(1, 2, 0))


class IntervalTests(unittest.TestCase):
    def test_interval_brackets_the_point_estimate(self):
        low, high = stats.proportion_interval(15, 20)
        self.assertLess(low, 0.75)
        self.assertGreater(high, 0.75)
        self.assertLessEqual(high, 1.0)

    def test_interval_is_clamped_to_zero_and_one(self):
        self.assertEqual(stats.proportion_interval(20, 20)[1], 1.0)
        self.assertEqual(stats.proportion_interval(0, 20)[0], 0.0)

    def test_interval_none_when_n_is_zero(self):
        self.assertIsNone(stats.proportion_interval(0, 0))

    def test_scaled_interval_stays_within_zero_and_one(self):
        for correct, n, choices in ((15, 20, 4), (15, 20, 2), (20, 20, 4), (0, 20, 4), (3, 20, 4)):
            low, high = stats.scaled_interval(correct, n, choices)
            self.assertGreaterEqual(low, 0.0, (correct, n, choices))
            self.assertLessEqual(high, 1.0, (correct, n, choices))
        self.assertEqual(stats.scaled_interval(20, 20, 4), (1.0, 1.0))

    def test_scaled_interval_is_wider_than_the_raw_interval(self):
        raw_low, raw_high = stats.proportion_interval(15, 20)
        scaled_low, scaled_high = stats.scaled_interval(15, 20, 4)
        self.assertGreater(scaled_high - scaled_low, raw_high - raw_low)

    def test_two_choice_scaled_interval_uses_its_own_baseline(self):
        # R42: an implementation that ignored num_choices and hardcoded the 1/4 baseline
        # would return 0.41 here. 2 choices shift the baseline to 1/2, so the lower bound is
        # (0.5602 - 0.5) * 2 = 0.12. The upper bound moves the other way (R6: 0.88 < 0.92),
        # because the baseline shift moves the centre as well as the width.
        low, high = stats.scaled_interval(15, 20, 2)
        self.assertAlmostEqual(low, 0.12, places=2)
        self.assertAlmostEqual(high, 0.88, places=2)
        four_low, four_high = stats.scaled_interval(15, 20, 4)
        self.assertLess(low, four_low)
        self.assertLess(high, four_high)

    def test_overlap_detects_the_known_evalplus_tie(self):
        # MiniCPM5-2B 21/30 and Phi-4-mini 21/30 at n=30 are identical
        a = stats.proportion_interval(21, 30)
        b = stats.proportion_interval(21, 30)
        self.assertTrue(stats.intervals_overlap(a, b))

    def test_overlap_false_when_clearly_separated(self):
        a = stats.proportion_interval(5, 100)
        b = stats.proportion_interval(50, 100)
        self.assertFalse(stats.intervals_overlap(a, b))


class PropagatedIndexTests(unittest.TestCase):
    def test_equal_weights_combine_in_quadrature(self):
        # sqrt(3^2 + 4^2) / 2 = 2.5
        self.assertAlmostEqual(stats.propagated_index_se([3.0, 4.0]), 2.5, places=6)

    def test_single_category_returns_its_own_se(self):
        self.assertAlmostEqual(stats.propagated_index_se([7.0]), 7.0, places=6)

    def test_empty_or_invalid_returns_none(self):
        self.assertIsNone(stats.propagated_index_se([]))
        self.assertIsNone(stats.propagated_index_se([None]))


if __name__ == "__main__":
    unittest.main()
