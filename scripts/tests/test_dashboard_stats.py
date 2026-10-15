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

    def test_scaled_interval_widens_with_fewer_choices(self):
        _, four_choice_high = stats.scaled_interval(15, 20, 4)
        _, two_choice_high = stats.scaled_interval(15, 20, 2)
        self.assertLess(four_choice_high, two_choice_high)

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
