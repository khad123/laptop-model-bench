import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from dashboard import evidence, render_methodology, score

_SOURCE = "results/standard-100-v1/all-models-20261005/summary.json"
_MTIME = "2026-10-15T00:00:00+00:00"


def _record(model_key, axis, metric, value, notes=""):
    return evidence.EvidenceRecord(
        model_key=model_key, model_label=f"{model_key}.gguf", model_file=f"{model_key}.gguf",
        model_path=None, axis=axis, metric=metric, value=value, unit="",
        correct=None, n=None, num_choices=None, protocol="standard-100-v1",
        protocol_version="v1", comparable_group="standard-100-v1",
        source_path=_SOURCE, source_mtime=_MTIME, installed=False, notes=notes)


def _block(records):
    return render_methodology.methodology_block(score.score_models(records))


class MethodologyModuleTests(unittest.TestCase):
    def test_swap_sentence_reports_the_range_and_refuses_a_verdict(self):
        # R48: both models carry only peak swap used, so neither can be verdicted
        records = [_record("a", "resource", "peak_rss_gib", 3.0),
                   _record("a", "resource", "peak_swap_used_gib", 1.5),
                   _record("b", "resource", "peak_rss_gib", 4.0),
                   _record("b", "resource", "peak_swap_used_gib", 2.5)]
        text = _block(records)
        self.assertIn("between 1.50 and 2.50 GiB", text)
        self.assertIn("no fit verdict is asserted for this dataset", text)
        self.assertIn("2 models are indeterminate", text)
        self.assertIn("exists", text)
        self.assertNotIn("0 of 2 models fit", text)

    def test_swap_sentence_states_absence_rather_than_claiming_a_fit(self):
        text = _block([_record("a", "quality", "evalplus", 70.0)])
        self.assertIn("no run in this store recorded a swap figure", text)
        self.assertIn("no fit verdict is asserted", text)
        self.assertIn("is absent", text)

    def test_absent_swap_sentence_does_not_claim_a_specific_verdict(self):
        # a model with RSS but no swap metric is "indeterminate", not "not measured", so the
        # sentence must not assert that every model is "not measured"
        records = [_record("a", "resource", "peak_rss_gib", 3.0)]
        scores = score.score_models(records)
        self.assertEqual(scores[0].fit_verdict, score.FIT_VERDICT_INDETERMINATE)
        sentence = render_methodology._swap_sentence([], scores)
        self.assertIn("no fit verdict is asserted", sentence)
        self.assertNotIn("not measured", sentence)
        self.assertNotIn("every model is", sentence)

    def test_states_the_corrected_fit_criterion_and_the_corrected_headline(self):
        text = _block([_record("a", "quality", "evalplus", 70.0),
                       _record("a", "resource", "peak_rss_gib", 3.0),
                       _record("a", "resource", "peak_swap_used_gib", 1.5)])
        self.assertIn("Fit criterion (corrected)", text)
        self.assertIn("swap_in_gib", text)
        self.assertIn("available_ram_gib", text)
        self.assertIn("2% of peak RSS", text)
        self.assertIn("zram", text)
        self.assertIn("pswpout", text)
        self.assertIn("no model fit alongside a ~5 GiB browser", text)
        self.assertIn("could not tell kernel housekeeping from real pressure", text)
        self.assertIn("147 tok/s prefill / 17.3 tok/s decode", text)
        self.assertNotIn("0 of 18 models fit", text)
        self.assertNotIn("0 of 1 models fit", text)

    def test_states_every_binding_claim_the_views_rely_on(self):
        records = [_record("a", "quality", "evalplus", 70.0),
                   _record("a", "resource", "peak_rss_gib", 3.0),
                   _record("a", "resource", "peak_swap_used_gib", 0.0)]
        text = _block(records).lower()
        for phrase in ("num_choices", "0.70", "no quality+speed composite",
                       "95% half-width", "not a standard error",
                       "labelled with its speed source", "12.4",
                       "20-point steps", "acceptance criterion 4",
                       "kv cache is already inside", "7.4 gib"):
            self.assertIn(phrase, text, phrase)

    def test_the_half_width_is_never_labelled_a_standard_error_as_a_column(self):
        text = _block([_record("a", "quality", "evalplus", 70.0)])
        self.assertIn("quality_index_se is a 95% half-width", text)

    def test_methodology_is_deterministic(self):
        records = [_record("a", "quality", "evalplus", 70.0)]
        self.assertEqual(_block(records), _block(records))


if __name__ == "__main__":
    unittest.main()
