import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from dashboard import audit, evidence, score


_SOURCE = "results/standard-100-v1/all-models-20261005/summary.json"
_MTIME = "2026-10-15T00:00:00+00:00"
_FOUR_CHOICE = ("arc_challenge", "hellaswag")
_IN_RUN = "standard-100-in-run"
_LLAMA_BENCH = "llama-bench"
_ELAPSED = "impossible_elapsed_time"
_INCOMPLETE = "incomplete_run"
_CONFLICTING = "conflicting_speed_sources"
_BELOW_CHANCE = "below_chance_performance"


def _record(model_key, axis, metric, value=None, *, correct=None, n=None,
            num_choices=None, notes="", installed=True, label=None):
    return evidence.EvidenceRecord(
        model_key=model_key,
        model_label=label or f"{model_key}.gguf",
        model_file=f"{model_key}.gguf",
        model_path=f"/cache/{model_key}.gguf" if installed else None,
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


def _findings(records):
    return audit.find_audit_findings(records, score.score_models(records))


def _kinds(findings, kind):
    return [finding for finding in findings if finding.kind == kind]


class AuditTests(unittest.TestCase):
    def test_flags_elapsed_time_inconsistent_with_decode_rate(self):
        # NeoHorse: 335.541 s at 4.25 tok/s implies 1426 tokens over 100 tasks = 14.3/task
        records = (_model("neohorse", {"evalplus": (21, 30)})
                   + [_record("neohorse", "resource", "elapsed_seconds", 335.541),
                      _record("neohorse", "speed", "decode_tokens_per_second", 4.25,
                              notes=_IN_RUN)])
        elapsed = _kinds(_findings(records), _ELAPSED)
        self.assertEqual(len(elapsed), 1)
        self.assertEqual(elapsed[0].severity, "high")
        self.assertEqual(elapsed[0].model_key, "neohorse")
        self.assertIn("14.3 tokens/task", elapsed[0].detail)
        self.assertIn("not a measurement of emitted tokens", elapsed[0].detail)

    def test_a_plausible_elapsed_time_is_not_flagged(self):
        # Nanbeige: 4889.528 s at 3.33 tok/s = 163 tokens/task, an ordinary figure
        records = (_model("nanbeige", {"evalplus": (21, 30)})
                   + [_record("nanbeige", "resource", "elapsed_seconds", 4889.528),
                      _record("nanbeige", "speed", "decode_tokens_per_second", 3.33,
                              notes=_IN_RUN)])
        self.assertEqual(_kinds(_findings(records), _ELAPSED), [])

    def test_flags_model_with_no_scored_tasks_as_incomplete(self):
        # Ministral: app-batch failures, no complete 100-task Standard-100 summary
        records = [_record("ministral", "reliability", "loop_stop_rate", 0.4, n=5),
                   _record("ministral", "reliability", "loop_stop_counts", 2.0, n=5,
                           notes="2 of 5"),
                   _record("ministral", "reliability", "app_html_complete_rate", 0.0, n=5)]
        incomplete = _kinds(_findings(records), _INCOMPLETE)
        self.assertEqual(len(incomplete), 1)
        self.assertEqual(incomplete[0].severity, "high")
        self.assertEqual(incomplete[0].model_key, "ministral")
        self.assertIn("2 of 5", incomplete[0].detail)

    def test_a_model_with_failures_but_a_complete_summary_is_not_incomplete(self):
        records = (_model("jamba", {"evalplus": (2, 30)})
                   + [_record("jamba", "reliability", "format_compliance", 0.08, n=100)])
        self.assertEqual(_kinds(_findings(records), _INCOMPLETE), [])

    def test_an_unmeasured_model_without_failures_is_not_incomplete(self):
        # installed but unmeasured is not the same as failed: no finding without failures
        records = [_record("qwen", "speed", "decode_tokens_per_second", 4.75,
                           notes=_LLAMA_BENCH)]
        self.assertEqual(_kinds(_findings(records), _INCOMPLETE), [])

    def test_flags_speed_sources_that_disagree_materially(self):
        # spec 12.4: same model, llama-bench vs in-run, materially different
        records = [_record("m", "speed", "decode_tokens_per_second", 24.38, notes=_LLAMA_BENCH),
                   _record("m", "speed", "decode_tokens_per_second", 9.0, notes=_IN_RUN)]
        conflicting = _kinds(_findings(records), _CONFLICTING)
        self.assertEqual(len(conflicting), 1)
        self.assertEqual(conflicting[0].severity, "high")
        self.assertIn(_LLAMA_BENCH, conflicting[0].detail)
        self.assertIn(_IN_RUN, conflicting[0].detail)

    def test_speed_sources_within_the_tolerance_are_not_flagged(self):
        # 10.0 vs 14.0 is a 40% gap, under the 50% tolerance
        records = [_record("m", "speed", "decode_tokens_per_second", 10.0, notes=_LLAMA_BENCH),
                   _record("m", "speed", "decode_tokens_per_second", 14.0, notes=_IN_RUN)]
        self.assertEqual(_kinds(_findings(records), _CONFLICTING), [])

    def test_a_single_speed_source_never_fabricates_a_conflict(self):
        # R21: no model has both sources, so this check must stay silent
        for notes in (_LLAMA_BENCH, _IN_RUN):
            records = [_record("m", "speed", "decode_tokens_per_second", 24.38, notes=notes)]
            self.assertEqual(_kinds(_findings(records), _CONFLICTING), [])

    def test_flags_a_category_below_the_chance_baseline(self):
        # Jamba's ARC-Challenge 3/20 = 15% against a 25% baseline is worse than guessing
        records = _model("jamba", {"arc_challenge": (3, 20)})
        below = _kinds(_findings(records), _BELOW_CHANCE)
        self.assertEqual(len(below), 1)
        self.assertEqual(below[0].severity, "medium")
        self.assertEqual(below[0].model_key, "jamba")
        self.assertIn("arc_challenge", below[0].detail)
        self.assertIn("15.0%", below[0].detail)
        self.assertIn("25%", below[0].detail)

    def test_a_chance_level_category_is_not_flagged(self):
        # exactly at the baseline is not below it
        records = _model("at_chance", {"arc_challenge": (5, 20)})
        self.assertEqual(_kinds(_findings(records), _BELOW_CHANCE), [])

    def test_severity_ordering_is_high_then_medium_then_low(self):
        records = (_model("zeta", {"evalplus": (21, 30)})
                   + [_record("zeta", "resource", "elapsed_seconds", 335.541),
                      _record("zeta", "speed", "decode_tokens_per_second", 4.25, notes=_IN_RUN),
                      _record("alpha", "reliability", "loop_stop_rate", 0.5, n=5),
                      _model("mid", {"arc_challenge": (3, 20)})[0]])
        findings = _findings(records)
        self.assertEqual([finding.severity for finding in findings],
                         ["high", "high", "medium"])
        self.assertEqual([finding.model_key for finding in findings],
                         ["alpha", "zeta", "mid"])
        self.assertEqual([finding.kind for finding in findings],
                         [_INCOMPLETE, _ELAPSED, _BELOW_CHANCE])

    def test_no_findings_returns_empty_list_not_an_exception(self):
        self.assertEqual(_findings([]), [])
        records = _model("clean", {"evalplus": (21, 30), "gsm8k": (20, 25)})
        self.assertEqual(_findings(records), [])

    def test_checks_with_absent_inputs_emit_nothing(self):
        # elapsed without a decode rate, and a decode rate without elapsed, are silent
        alone = [_record("a", "resource", "elapsed_seconds", 1.0),
                 _record("b", "speed", "decode_tokens_per_second", 4.25, notes=_IN_RUN)]
        self.assertEqual(_findings(alone), [])
        # a zero rate is not a rate; it must not be coerced into a finding
        zeroes = (_model("c", {"evalplus": (21, 30)})
                  + [_record("c", "resource", "elapsed_seconds", 1.0),
                     _record("c", "speed", "decode_tokens_per_second", 0.0, notes=_IN_RUN)])
        self.assertEqual(_findings(zeroes), [])

    def test_findings_are_deterministic_and_independent_of_record_order(self):
        records = (_model("zeta", {"evalplus": (21, 30)})
                   + [_record("zeta", "resource", "elapsed_seconds", 335.541),
                      _record("zeta", "speed", "decode_tokens_per_second", 4.25, notes=_IN_RUN),
                      _record("zeta", "speed", "decode_tokens_per_second", 9.0,
                              notes=_LLAMA_BENCH),
                      _record("alpha", "reliability", "loop_stop_rate", 0.5, n=5),
                      _model("mid", {"arc_challenge": (3, 20)})[0]])
        forward = _findings(records)
        self.assertEqual(forward, _findings(list(reversed(records))))
        self.assertTrue(forward)

    def test_resource_records_are_selected_by_metric_not_position(self):
        # R18: three resource records, elapsed first; the elapsed figure must be the metric's
        records = (_model("m", {"evalplus": (21, 30)})
                   + [_record("m", "resource", "elapsed_seconds", 335.541),
                      _record("m", "resource", "peak_swap_used_gib", 4.82),
                      _record("m", "resource", "peak_rss_gib", 4.94),
                      _record("m", "speed", "decode_tokens_per_second", 4.25, notes=_IN_RUN)])
        elapsed = _kinds(_findings(records), _ELAPSED)
        self.assertEqual(len(elapsed), 1)
        self.assertIn("335.541", elapsed[0].detail)


class AuditMarkdownTests(unittest.TestCase):
    def test_markdown_lists_every_finding_with_its_model(self):
        findings = [
            audit.AuditFinding("medium", "mid", _BELOW_CHANCE, "mid detail"),
            audit.AuditFinding("high", "zeta", _ELAPSED, "zeta detail"),
            audit.AuditFinding("high", "alpha", _INCOMPLETE, "alpha detail"),
        ]
        markdown = audit.render_audit_markdown(findings)
        for finding in findings:
            self.assertIn(finding.model_key, markdown)
            self.assertIn(finding.detail, markdown)
        self.assertLess(markdown.index("alpha"), markdown.index("zeta"))
        self.assertLess(markdown.index("zeta"), markdown.index("mid"))

    def test_empty_findings_render_an_explicit_none_found_line(self):
        markdown = audit.render_audit_markdown([])
        self.assertTrue(markdown.strip())
        self.assertIn("no internally inconsistent measurements", markdown.lower())
        self.assertIn("no findings", markdown.lower())

    def test_markdown_is_deterministic_regardless_of_input_order(self):
        first = audit.AuditFinding("high", "a", _ELAPSED, "one")
        second = audit.AuditFinding("low", "b", _INCOMPLETE, "two")
        self.assertEqual(audit.render_audit_markdown([first, second]),
                         audit.render_audit_markdown([second, first]))

    def test_markdown_table_cells_do_not_break_on_pipe_characters(self):
        finding = audit.AuditFinding("high", "m", _ELAPSED, "a | b")
        row = [line for line in audit.render_audit_markdown([finding]).splitlines()
               if line.startswith("| high")][0]
        self.assertIn("a \\| b", row)


_ROOT = Path(__file__).parents[2]
_STANDARD100_SUMMARY = (_ROOT / "results" / "standard-100-v1" / "all-models-20261005"
                        / "summary.json")


@unittest.skipUnless(_STANDARD100_SUMMARY.exists(), "real Standard-100 artifact not present")
class RealArtifactAuditTests(unittest.TestCase):
    NEOHORSE = "neohorse-1-4b.q4_k_m"
    NANBEIGE = "nanbeige4.2-3b-q4_k_m"
    MINICPM = "minicpm5-2b-q4_k_m"
    MINISTRAL = "ministral-3-3b-reasoning-2512-q4_k_m"
    JAMBA = "jamba-reasoning-3b-q4_k_m"
    LFM = "lfm2.5-1.2b-thinking-q4_k_m"

    @classmethod
    def setUpClass(cls):
        cls.records = evidence.build_evidence_store(_ROOT, {})
        cls.findings = audit.find_audit_findings(cls.records,
                                                score.score_models(cls.records))

    def _for(self, model_key, kind):
        return [finding for finding in self.findings
                if finding.model_key == model_key and finding.kind == kind]

    def test_neohorse_elapsed_time_is_flagged(self):
        self.assertEqual(len(self._for(self.NEOHORSE, _ELAPSED)), 1)

    def test_ordinary_elapsed_times_are_not_flagged(self):
        self.assertEqual(self._for(self.NANBEIGE, _ELAPSED), [])
        self.assertEqual(self._for(self.MINICPM, _ELAPSED), [])

    def test_ministral_is_flagged_incomplete(self):
        self.assertEqual(len(self._for(self.MINISTRAL, _INCOMPLETE)), 1)

    def test_below_chance_categories_are_flagged_for_jamba_and_lfm(self):
        self.assertEqual(len(self._for(self.JAMBA, _BELOW_CHANCE)), 2)
        self.assertEqual(len(self._for(self.LFM, _BELOW_CHANCE)), 2)

    def test_no_conflicting_speed_sources_exist_in_the_real_store(self):
        self.assertEqual([finding for finding in self.findings
                          if finding.kind == _CONFLICTING], [])


if __name__ == "__main__":
    unittest.main()
