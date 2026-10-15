import atexit
import html
import math
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from dashboard import audit, evidence, render, score


_ROOT = Path(__file__).parents[2]
_TMP = tempfile.TemporaryDirectory()
atexit.register(_TMP.cleanup)
_GENERATED_AT = "2026-10-15T04:00:00+00:00"
_OTHER_GENERATED_AT = "2026-10-15T05:30:00+00:00"
_SOURCE = "results/standard-100-v1/all-models-20261005/summary.json"
_MTIME = "2026-10-15T00:00:00+00:00"
_FOUR_CHOICE = ("arc_challenge", "hellaswag")
_MISSING = "\u2014"
_TIEBREAK_PHRASE = "order shown is a tiebreak"
_AXES = ("coder", "reasoner", "knowledge", "fastest", "lightest")

# evalplus 21/30 -> 70.00, gsm8k 20/25 -> 80.00, arc 15/20 -> 66.67,
# hellaswag 12/15 -> 73.33, practical 8/10 -> 80.00.
_FULL = {
    "evalplus": (21, 30),
    "gsm8k": (20, 25),
    "arc_challenge": (15, 20),
    "hellaswag": (12, 15),
    "practical": (8, 10),
}


def _model_file(model_key, gib):
    path = Path(_TMP.name) / f"{model_key}.gguf"
    with path.open("wb") as stream:
        stream.truncate(int(gib * 2 ** 30))
    return str(path)


def _record(model_key, axis, metric, value=None, *, correct=None, n=None,
            num_choices=None, notes="", installed=True, model_path=None, label=None,
            size_gib=2.0):
    return evidence.EvidenceRecord(
        model_key=model_key,
        model_label=label or f"{model_key}.gguf",
        model_file=f"{model_key}.gguf",
        model_path=model_path if model_path is not None
        else (_model_file(model_key, size_gib) if installed else None),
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
    return _record(model_key, "quality", category, value, correct=correct, n=n,
                   num_choices=choices, **kw)


def _model(model_key, categories, **kw):
    return [_quality(model_key, name, correct, n, **kw)
            for name, (correct, n) in categories.items()]


def _render(records, generated_at=_GENERATED_AT, findings=()):
    scores = score.score_models(records)
    groups = score.tie_groups(scores)
    return (render.render_html(scores, groups, list(findings), generated_at, records),
            scores, groups)


def _row(markup, model_key):
    match = re.search(r'<tr[^>]*data-model="%s"[^>]*>(.*?)</tr>' % re.escape(model_key),
                      markup, re.S)
    return match.group(0) if match else None


def _cell(markup, model_key, column):
    row = _row(markup, model_key)
    if row is None:
        return None
    match = re.search(r'<td[^>]*data-col="%s"[^>]*>(.*?)</td>' % re.escape(column), row, re.S)
    return match.group(1) if match else None


def _text(fragment):
    return re.sub(r"<[^>]+>", " ", fragment or "").strip()


def _cell_value(scores, model_key, category):
    item = next(score_row for score_row in scores if score_row.model_key == model_key)
    return item.categories[category].score


def _card(markup, axis):
    match = re.search(r'<article class="card" data-axis="%s">(.*?)</article>' % axis,
                      markup, re.S)
    return match.group(1) if match else None


def _card_keys(markup, axis):
    card = _card(markup, axis) or ""
    return re.findall(r'class="tw[^"]*">([^<]+)<', card)


def _table(markup, table_id):
    match = re.search(r'<table id="%s">(.*?)</table>' % re.escape(table_id), markup, re.S)
    return match.group(1) if match else None


def _table_rows(markup, table_id):
    table = _table(markup, table_id) or ""
    return [row for row in re.findall(r"<tr[^>]*>.*?</tr>", table, re.S)
            if "data-model=" in row]


def _table_row(markup, table_id, model_key):
    for row in _table_rows(markup, table_id):
        if f'data-model="{model_key}"' in row:
            return row
    return None


def _td_in(row, column):
    match = re.search(r'<td[^>]*data-col="%s"[^>]*>(.*?)</td>' % re.escape(column), row or "",
                      re.S)
    return match.group(1) if match else None


def _section(markup, section_id):
    match = re.search(r'<section id="%s">(.*?)</section>' % re.escape(section_id), markup, re.S)
    return match.group(1) if match else None


class ShellTests(unittest.TestCase):
    def setUp(self):
        self.markup, self.scores, self.groups = _render(_model("a", _FULL))

    def test_html_is_self_contained(self):
        self.assertNotIn("http://", self.markup)
        self.assertNotIn("https://", self.markup)
        self.assertNotIn("<script src=", self.markup)
        self.assertEqual(self.markup.count("<script"), 1)
        self.assertEqual(self.markup.count("<style"), 1)
        self.assertEqual(self.markup.count("<link"), 0)

    def test_html_is_deterministic_for_the_same_inputs(self):
        self.assertEqual(self.markup, _render(_model("a", _FULL))[0])

    def test_output_dir_is_created_if_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "results" / "dashboard"
            render.write_outputs(self.scores, self.groups, [], target, _GENERATED_AT)
            self.assertTrue((target / "index.html").is_file())

    def test_generated_at_is_the_only_time_dependent_value(self):
        other, _, _ = _render(_model("a", _FULL), generated_at=_OTHER_GENERATED_AT)
        self.assertNotEqual(self.markup, other)
        self.assertEqual(self.markup.replace(_GENERATED_AT, _OTHER_GENERATED_AT), other)

    def test_viewport_meta_is_present_for_1366x768(self):
        self.assertIn('name="viewport"', self.markup)


class QualityTableTests(unittest.TestCase):
    def test_tied_models_share_a_visible_tie_marker(self):
        # MiniCPM5-2B 21/30 and Phi-4-mini 21/30 share EvalPlus exactly but are otherwise
        # different models, so a shared rank cannot be an artifact of identical rows
        first = {"evalplus": (21, 30), "gsm8k": (22, 25), "arc_challenge": (15, 20),
                 "hellaswag": (12, 15), "practical": (8, 10)}
        second = {"evalplus": (21, 30), "gsm8k": (8, 25), "arc_challenge": (10, 20),
                  "hellaswag": (6, 15), "practical": (5, 10)}
        records = (_model("minicpm5-2b-q4_k_m", first)
                   + _model("microsoft_phi-4-mini-instruct-q4_k_m", second))
        markup, scores, _ = _render(records)
        self.assertNotEqual(_cell_value(scores, "minicpm5-2b-q4_k_m", "gsm8k"),
                            _cell_value(scores, "microsoft_phi-4-mini-instruct-q4_k_m",
                                        "gsm8k"))
        first_rank = _text(_cell(markup, "minicpm5-2b-q4_k_m", "rank"))
        second_rank = _text(_cell(markup, "microsoft_phi-4-mini-instruct-q4_k_m", "rank"))
        self.assertEqual(first_rank, second_rank)
        self.assertIn(render.TIED_MARKER, first_rank)
        self.assertIn("microsoft_phi-4-mini-instruct-q4_k_m",
                      _cell(markup, "minicpm5-2b-q4_k_m", "ties"))

    def test_low_power_samples_are_marked_in_the_cell(self):
        # the reasoner card rides an n=25 sample: the cell must never look ordinary
        markup, _, _ = _render(_model("small", {"evalplus": (21, 30), "gsm8k": (20, 25)}))
        self.assertIn("badge lowpower", _cell(markup, "small", "gsm8k"))
        self.assertIn(html.escape(score.LOW_POWER_NOTE), _cell(markup, "small", "gsm8k"))
        self.assertNotIn("badge lowpower", _cell(markup, "small", "evalplus"))

    def test_grouped_knowledge_cell_carries_the_low_power_caveat(self):
        markup, _, _ = _render(_model("a", _FULL))
        self.assertIn("badge lowpower", _cell(markup, "a", "knowledge"))

    def test_every_score_cell_shows_its_n(self):
        markup, scores, _ = _render(_model("a", _FULL))
        expected = {"evalplus": 30, "gsm8k": 25, "knowledge": 35, "practical": 10}
        for column, n in expected.items():
            self.assertIn(f"n={n}", _cell(markup, "a", column), column)
        # the grouped Knowledge (MCQ) cell keeps each component's own n
        self.assertIn("ARC-Challenge n=20", _cell(markup, "a", "knowledge"))
        self.assertIn("HellaSwag n=15", _cell(markup, "a", "knowledge"))

    def test_index_cell_reports_the_contributing_categories(self):
        markup, _, _ = _render(_model("whole", _FULL))
        self.assertIn("n=5 of 5 categories", _cell(markup, "whole", "index"))

    def test_missing_value_renders_as_an_em_dash_not_zero(self):
        categories = {name: counts for name, counts in _FULL.items() if name != "practical"}
        markup, _, _ = _render(_model("partial", categories)
                               + [_record("unmeasured", "speed",
                                          "decode_tokens_per_second", 3.0,
                                          notes="llama-bench")])
        self.assertEqual(_text(_cell(markup, "partial", "practical")), _MISSING)
        self.assertEqual(_text(_cell(markup, "unmeasured", "index")), _MISSING)
        self.assertNotIn("0.00", _text(_cell(markup, "unmeasured", "evalplus")))

    def test_unusable_model_is_present_and_labelled(self):
        markup, scores, _ = _render(_model("looper", _FULL)
                                    + [_record("looper", "reliability", "loop_stop_rate", 1.0)])
        row = _row(markup, "looper")
        self.assertIsNotNone(row)
        self.assertIn("unusable", row.lower())
        self.assertIn("class=\"badge unusable\"", row)

    def test_model_with_no_quality_records_still_has_a_row(self):
        markup, scores, _ = _render(_model("a", _FULL)
                                    + [_record("speedonly", "speed",
                                               "decode_tokens_per_second", 3.0,
                                               notes="llama-bench")])
        self.assertIsNotNone(_row(markup, "speedonly"))
        self.assertEqual(_text(_cell(markup, "speedonly", "index")), _MISSING)

    def test_partial_index_is_visually_distinct(self):
        categories = {name: counts for name, counts in _FULL.items() if name != "practical"}
        markup, _, _ = _render(_model("partial", categories) + _model("whole", _FULL))
        partial = _cell(markup, "partial", "index")
        whole = _cell(markup, "whole", "index")
        self.assertIn("badge partial", partial)
        self.assertIn("partial (4 of 5 categories)", partial)
        self.assertIn("n=4 of 5 categories", partial)
        self.assertNotIn("partial", whole)

    def test_not_installed_has_its_own_badge_class(self):
        categories = {name: counts for name, counts in _FULL.items() if name != "practical"}
        markup, _, _ = _render(_model("gone", _FULL, installed=False)
                               + _model("partial", categories))
        gone = _row(markup, "gone")
        self.assertIn("badge notinstalled", gone)
        self.assertNotIn("badge partial", gone)
        self.assertIn("badge partial", _row(markup, "partial"))

    def test_only_the_quality_table_headers_are_marked_interactive(self):
        findings = [audit.AuditFinding(severity="high", model_key="m",
                                       kind="incomplete_run", detail="d")]
        markup, _, _ = _render(_model("a", _FULL), findings=findings)
        headers = markup.split('<table id="quality-table">')[1].split("</thead>")[0]
        self.assertEqual(headers.count('tabindex="0"'), 11)
        audit_headers = markup.split('<table id="audit-table">')[1].split("</thead>")[0]
        self.assertNotIn("tabindex", audit_headers)
        self.assertIn("#quality-table th{cursor:pointer}", markup)
        self.assertNotIn("font-size:.78rem;cursor:pointer", markup)

    def test_interpolated_values_are_escaped(self):
        key = "<img src=x onerror=alert(1)>"
        label = "\"><script>alert(2)</script>.gguf"
        findings = [audit.AuditFinding(severity="high", model_key=key, kind="incomplete_run",
                                       detail="<script>alert(3)</script>")]
        markup, _, _ = _render([_quality(key, "evalplus", 21, 30, label=label)],
                               findings=findings)
        self.assertNotIn("<img src=x", markup)
        self.assertNotIn("<script>alert", markup)
        self.assertIn("&lt;img src=x onerror=alert(1)&gt;", markup)
        self.assertIn("&lt;script&gt;alert(3)&lt;/script&gt;", markup)
        self.assertEqual(markup.count("<script"), 1)
        self.assertNotIn("http://", markup)

    def test_size_and_quant_are_rendered_from_the_model_file(self):
        markup, _, _ = _render(_model("minicpm5-2b-q4_k_m", _FULL))
        self.assertEqual(_text(_cell(markup, "minicpm5-2b-q4_k_m", "quant")), "q4_k_m")
        self.assertIn("2.00", _cell(markup, "minicpm5-2b-q4_k_m", "size"))


class RecommendationTests(unittest.TestCase):
    def test_strip_names_a_winner_for_each_axis(self):
        markup, _, _ = _render(_model("a", _FULL)
                               + [_record("a", "speed", "decode_tokens_per_second", 4.0,
                                          notes="llama-bench")])
        for axis in _AXES:
            card = _card(markup, axis)
            self.assertIsNotNone(card, axis)
            self.assertTrue(_card_keys(markup, axis), axis)

    def test_winners_are_restricted_to_installed_and_usable_models(self):
        champion = {"evalplus": (30, 30), "gsm8k": (25, 25), "arc_challenge": (20, 20),
                    "hellaswag": (15, 15), "practical": (10, 10)}
        records = (_model("champion-not-installed", champion, installed=False)
                   + _model("champion-unusable", champion)
                   + [_record("champion-unusable", "reliability", "loop_stop_rate", 1.0)]
                   + _model("runner-up", _FULL))
        markup, _, _ = _render(records)
        strip = markup.split('id="quality"')[0]
        self.assertNotIn("champion-not-installed", strip)
        self.assertNotIn("champion-unusable", strip)
        self.assertIn("runner-up", _card(strip, "coder"))

    def test_tied_winners_are_listed_together_not_arbitrarily_ordered(self):
        records = []
        for key, loop, speed in (("m1", None, None), ("m2", 0.0, None), ("m3", 0.0, 5.0),
                                 ("m4", 0.2, 9.0), ("m5", 0.1, 1.0)):
            records.extend(_model(key, _FULL))
            if loop is not None:
                records.append(_record(key, "reliability", "loop_stop_rate", loop))
            if speed is not None:
                records.append(_record(key, "speed", "decode_tokens_per_second", speed,
                                       notes="llama-bench"))
        markup, _, _ = _render(records)
        card = _card(markup, "reasoner")
        self.assertEqual(_card_keys(markup, "reasoner"), ["m3", "m2", "m5", "m4", "m1"])
        self.assertIn(_TIEBREAK_PHRASE, card)
        self.assertIn("statistically indistinguishable", card)

    def test_small_tie_sets_use_model_key_order_without_a_tiebreak_claim(self):
        markup, _, _ = _render(_model("bbb", _FULL) + _model("aaa", _FULL))
        self.assertEqual(_card_keys(markup, "reasoner"), ["aaa", "bbb"])
        self.assertNotIn(_TIEBREAK_PHRASE, _card(markup, "reasoner"))

    def test_strip_marks_the_knowledge_axis_as_a_proxy(self):
        markup, _, _ = _render(_model("a", _FULL))
        self.assertIn("Best knowledge &amp; Q&amp;A (proxy)", markup)


class AuditSectionTests(unittest.TestCase):
    def test_cleared_candidates_are_not_reported_as_defects(self):
        findings = [
            audit.AuditFinding(severity="high", model_key="m1", kind="incomplete_run",
                               detail="no complete summary"),
            audit.AuditFinding(severity="low", model_key="m2", kind=audit.CANDIDATE_CLEARED,
                               detail="examined and cleared"),
        ]
        markup, _, _ = _render(_model("a", _FULL), findings=findings)
        self.assertIn("incomplete_run", markup)
        self.assertIn("Examined and cleared", markup)
        defects = markup.split("Examined and cleared")[0]
        self.assertIn("incomplete_run", defects)
        self.assertNotIn("examined and cleared", defects)

    def test_no_findings_is_stated_explicitly(self):
        markup, _, _ = _render(_model("a", _FULL))
        self.assertIn("No findings", markup)


class MethodologyTests(unittest.TestCase):
    def setUp(self):
        records = _model("a", _FULL) + [_record("a", "resource", "peak_swap_used_gib", 2.5)]
        self.markup, _, _ = _render(records)

    def test_states_the_chance_correction_formula(self):
        self.assertIn("num_choices", self.markup)

    def test_states_the_format_compliance_ceiling(self):
        self.assertIn("0.70", self.markup)

    def test_states_the_absent_instruction_following_column(self):
        self.assertIn("Instruction-following", self.markup)
        self.assertIn("no data source", self.markup)

    def test_states_the_refusal_to_blend_quality_and_speed(self):
        self.assertIn("no quality+speed composite", self.markup.lower())

    def test_states_measurement_conditions(self):
        self.assertIn("cooldown", self.markup)
        self.assertIn("threads", self.markup)

    def test_states_that_low_power_cells_are_marked(self):
        self.assertIn("low power", self.markup)
        self.assertIn("low_power_categories", self.markup)

    def test_names_the_display_cluster_column_without_claiming_a_tie(self):
        self.assertIn("Display cluster", self.markup)
        self.assertIn("display grouping only", self.markup)

    def test_never_labels_the_half_width_a_standard_error(self):
        self.assertIn("95% half-width", self.markup)
        header = re.search(r"<thead><tr>(.*?)</tr></thead>", self.markup, re.S).group(1)
        for title in re.findall(r">([^<]+)</th>", header):
            self.assertNotIn("SE", title)
        self.assertIn("\u00b1", _cell(self.markup, "a", "index"))


class OutputTests(unittest.TestCase):
    def setUp(self):
        self.records = (_model("whole", _FULL)
                        + [_record("unmeasured", "speed", "decode_tokens_per_second", 3.0,
                                   notes="llama-bench")]
                        + [_record("whole", "reliability", "format_compliance", 0.1)])
        self.scores = score.score_models(self.records)
        self.groups = score.tie_groups(self.scores)
        self.findings = audit.find_audit_findings(self.records, self.scores)

    def test_write_outputs_creates_all_four_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = render.write_outputs(self.scores, self.groups, self.findings,
                                         Path(tmp), _GENERATED_AT)
            self.assertEqual(len(paths), 4)
            self.assertEqual([path.name for path in paths],
                             ["index.html", "scores.csv", "scores.json", "audit.md"])
            for path in paths:
                self.assertTrue(path.is_file())
                self.assertGreater(path.stat().st_size, 0)

    def test_audit_markdown_comes_from_the_shared_renderer(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = render.write_outputs(self.scores, self.groups, self.findings,
                                         Path(tmp), _GENERATED_AT)
            audit_text = paths[3].read_text(encoding="utf-8")
        self.assertEqual(audit_text, audit.render_audit_markdown(self.findings))

    def test_csv_has_one_row_per_model_including_unmeasured(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = render.write_outputs(self.scores, self.groups, self.findings,
                                         Path(tmp), _GENERATED_AT)
            rows = paths[1].read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(rows), len(self.scores) + 1)
        header = rows[0].split(",")
        column = header.index("quality_index")
        unmeasured = next(row for row in rows if row.startswith("unmeasured"))
        self.assertEqual(unmeasured.split(",")[column], "")
        self.assertNotEqual(unmeasured.split(",")[column], "0")

    def test_json_keeps_missing_as_null(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            paths = render.write_outputs(self.scores, self.groups, self.findings,
                                         Path(tmp), _GENERATED_AT)
            payload = json.loads(paths[2].read_text(encoding="utf-8"))
        models = {model["model_key"]: model for model in payload["models"]}
        self.assertIsNone(models["unmeasured"]["quality_index"])
        self.assertEqual(payload["generated_at"], _GENERATED_AT)

    def test_csv_carries_the_low_power_caveat(self):
        records = (_model("small", {"gsm8k": (20, 25)})
                   + _model("large", {"gsm8k": (24, 30)}))
        scores = score.score_models(records)
        groups = score.tie_groups(scores)
        with tempfile.TemporaryDirectory() as tmp:
            paths = render.write_outputs(scores, groups, [], Path(tmp), _GENERATED_AT)
            rows = paths[1].read_text(encoding="utf-8").splitlines()
        header = rows[0].split(",")
        low = header.index("low_power_categories")
        contributing = header.index("contributing_categories")
        small = next(row for row in rows if row.startswith("small,")).split(",")
        large = next(row for row in rows if row.startswith("large,")).split(",")
        self.assertEqual(small[low], "gsm8k")
        self.assertEqual(small[contributing], "1")
        self.assertEqual(large[low], "")
        self.assertEqual(large[contributing], "1")

    def test_outputs_are_deterministic(self):
        with tempfile.TemporaryDirectory() as first:
            with tempfile.TemporaryDirectory() as second:
                one = render.write_outputs(self.scores, self.groups, self.findings,
                                           Path(first), _GENERATED_AT)
                two = render.write_outputs(self.scores, self.groups, self.findings,
                                           Path(second), _GENERATED_AT)
                for left, right in zip(one, two):
                    self.assertEqual(left.read_bytes(), right.read_bytes())


class ParetoTests(unittest.TestCase):
    def _records(self):
        # fast-strong dominates slow-weak on both axes; slow-weak has no llama-bench run
        return (_model("fast-strong", _FULL)
                + [_record("fast-strong", "speed", "decode_tokens_per_second", 12.0,
                           notes=evidence.SPEED_SOURCE_LLAMA_BENCH)]
                + _model("slow-weak", {"evalplus": (3, 30)})
                + [_record("slow-weak", "speed", "decode_tokens_per_second", 2.0,
                           notes=evidence.SPEED_SOURCE_IN_RUN)])

    def test_pareto_is_inline_svg_with_no_external_reference(self):
        _, scores, _ = _render(self._records())
        svg = render.pareto_svg(scores)
        self.assertTrue(svg.lstrip().startswith("<svg"))
        self.assertTrue(svg.rstrip().endswith("</svg>"))
        self.assertNotIn("http://", svg)
        self.assertNotIn("https://", svg)
        self.assertNotIn("xlink:href", svg)
        self.assertNotIn("<image", svg)
        self.assertNotIn("<script", svg)

    def test_every_installed_model_with_a_speed_and_score_is_plotted(self):
        # spec 12.4: a model missing llama-bench must still be plotted from in-run data
        _, scores, _ = _render(self._records())
        svg = render.pareto_svg(scores)
        eligible = [item for item in scores
                    if item.quality_index is not None
                    and item.decode_tokens_per_second is not None]
        self.assertEqual(len(eligible), 2)
        for item in eligible:
            self.assertIn(f'data-model="{item.model_key}"', svg)
        self.assertIn('data-model="slow-weak"', svg)

    def test_points_are_labelled_by_speed_source(self):
        _, scores, _ = _render(self._records())
        svg = render.pareto_svg(scores)
        self.assertRegex(svg, r'<circle[^>]*data-model="fast-strong"[^>]*'
                              r'data-source="llama-bench"')
        self.assertRegex(svg, r'<polygon[^>]*data-model="slow-weak"[^>]*'
                              r'data-source="standard-100-in-run"')

    def test_dominated_points_are_hollow_rings(self):
        markup, scores, _ = _render(self._records())
        svg = render.pareto_svg(scores)
        frontier = re.search(r"<[^>]*data-model=\"fast-strong\"[^>]*>", svg).group(0)
        dominated = re.search(r"<[^>]*data-model=\"slow-weak\"[^>]*>", svg).group(0)
        self.assertIn("frontier", frontier)
        self.assertIn("dominated", dominated)
        # the page stylesheet draws dominated points hollow and frontier points filled
        self.assertIn(".pareto .pt.dominated{fill:none", markup)
        self.assertNotIn("fill:none", frontier)

    def test_svg_dimensions_respect_the_1366x768_target(self):
        _, scores, _ = _render(self._records())
        svg = render.pareto_svg(scores)
        self.assertIn('viewBox="0 0 900 480"', svg)
        self.assertIn('width="900"', svg)
        self.assertIn('height="480"', svg)
        self.assertLessEqual(900, 1366)
        self.assertLessEqual(480, 768)
        smaller = render.pareto_svg(scores, width=640, height=320)
        self.assertIn('viewBox="0 0 640 320"', smaller)

    def test_single_point_does_not_divide_by_zero(self):
        # Review Focus #3
        records = (_model("only", _FULL)
                   + [_record("only", "speed", "decode_tokens_per_second", 7.0,
                              notes=evidence.SPEED_SOURCE_LLAMA_BENCH)])
        scores = score.score_models(records)
        svg = render.pareto_svg(scores)
        self.assertEqual(svg.count("data-model="), 1)
        self.assertIsNone(re.search(r"\bnan\b|\binf\b", svg, re.I))
        for attribute in re.findall(r'(?:cx|cy)="([^"]+)"', svg):
            self.assertTrue(math.isfinite(float(attribute)), attribute)

    def test_empty_pareto_renders_a_note_not_a_crash(self):
        svg = render.pareto_svg([])
        self.assertTrue(svg.lstrip().startswith("<svg"))
        self.assertIn("No model", svg)


class ResourceTests(unittest.TestCase):
    def _records(self):
        return (_model("spiller", _FULL)
                + [_record("spiller", "resource", "peak_rss_gib", 5.14),
                   _record("spiller", "resource", "elapsed_seconds", 1703.0),
                   _record("spiller", "resource", "peak_swap_used_gib", 2.26)]
                + _model("roomy", _FULL)
                + [_record("roomy", "resource", "peak_rss_gib", 2.0),
                   _record("roomy", "resource", "peak_swap_used_gib", 0.0)]
                + _model("telemetry-less", _FULL))

    def test_ram_headroom_is_shown_against_7_4_gib(self):
        markup, _, _ = _render(self._records())
        header = _table(markup, "resource-table").split("</thead>")[0]
        self.assertIn("7.4 GiB", header)
        row = _table_row(markup, "resource-table", "spiller")
        # 7.4 - 5.14 = 2.26
        self.assertEqual(_text(_td_in(row, "headroom")), "2.26")

    def test_fits_unknown_renders_as_an_em_dash(self):
        markup, _, _ = _render(self._records())
        row = _table_row(markup, "resource-table", "telemetry-less")
        fits = _td_in(row, "fits")
        self.assertTrue(_text(fits).startswith(_MISSING))
        self.assertNotIn("\u2717", fits)
        self.assertNotIn("\u2713", fits)

    def test_swap_spill_explains_the_nofit_flag_beside_positive_headroom(self):
        # the single most decision-relevant finding: +2.26 GiB headroom but fits = false
        markup, _, _ = _render(self._records())
        row = _table_row(markup, "resource-table", "spiller")
        self.assertEqual(_text(_td_in(row, "headroom")), "2.26")
        fits = _td_in(row, "fits")
        self.assertIn("\u2717", fits)
        self.assertIn("swap", fits)
        self.assertIn("2.26", fits)
        self.assertIn("2.26", _td_in(row, "swap"))

    def test_a_model_that_actually_fits_is_marked(self):
        markup, _, _ = _render(self._records())
        row = _table_row(markup, "resource-table", "roomy")
        self.assertIn("\u2713", _td_in(row, "fits"))
        self.assertNotIn("swap spilled", _td_in(row, "fits"))

    def test_elapsed_seconds_is_never_rendered_as_a_ram_figure(self):
        # R18: three resource records exist; elapsed_seconds is a duration, not memory
        markup, _, _ = _render(self._records())
        table = _table(markup, "resource-table")
        self.assertNotIn("1703", table)
        self.assertNotIn("elapsed", table.lower())


class ReliabilityTests(unittest.TestCase):
    def _records(self):
        return (_model("looper", _FULL)
                + [_record("looper", "reliability", "loop_stop_rate", 0.4, n=5),
                   _record("looper", "reliability", "loop_stop_counts", 2.0, n=5,
                           notes="2 of 5"),
                   _record("looper", "reliability", "app_html_complete_rate", 0.6, n=5),
                   _record("looper", "reliability", "format_compliance", 0.7, n=100,
                           notes="test_failure=9")]
                + _model("quiet", _FULL))

    def test_loop_stop_rendered_as_counts_not_a_confidence_percentage(self):
        markup, _, _ = _render(self._records())
        row = _table_row(markup, "reliability-app-table", "looper")
        self.assertIn("2 of 5", _text(_td_in(row, "loop_counts")))
        fraction = _td_in(row, "loop_fraction")
        self.assertIn("0.40", fraction)
        self.assertNotIn("%", fraction)
        self.assertNotIn("40.0", markup)
        self.assertIn("20-point steps", _section(markup, "reliability"))

    def test_model_with_no_reliability_data_is_shown_explicitly(self):
        markup, _, _ = _render(self._records())
        app = _table_row(markup, "reliability-app-table", "quiet")
        self.assertIsNotNone(app)
        self.assertEqual(_text(_td_in(app, "loop_counts")), _MISSING)
        standard = _table_row(markup, "reliability-standard-table", "quiet")
        self.assertIsNotNone(standard)
        self.assertEqual(_text(_td_in(standard, "compliance")), _MISSING)

    def test_protocols_are_rendered_separately_never_blended(self):
        markup, _, _ = _render(self._records())
        section = _section(markup, "reliability")
        self.assertIn("app-generation", section)
        self.assertIn("standard-100-v1", section)
        app = _table(markup, "reliability-app-table")
        standard = _table(markup, "reliability-standard-table")
        self.assertIsNotNone(app)
        self.assertIsNotNone(standard)
        self.assertNotIn("format_compliance", app)
        self.assertNotIn("Format compliance", app)
        self.assertNotIn("loop_stop", standard)
        self.assertNotIn("Loop-stop", standard)

    def test_failure_categories_come_from_the_standard100_records(self):
        markup, _, _ = _render(self._records())
        row = _table_row(markup, "reliability-standard-table", "looper")
        self.assertIn("test_failure=9", _td_in(row, "failures"))


class ProvenanceTests(unittest.TestCase):
    def test_every_score_resolves_to_a_source_path_and_date(self):
        # acceptance criterion 4
        records = _model("resolved", _FULL)
        markup, _, _ = _render(records)
        rows = _table_rows(markup, "provenance-table")
        self.assertEqual(len(rows), len(records))
        for row in rows:
            self.assertIn(_SOURCE, _td_in(row, "source-path"))
            self.assertIn(_MTIME, _td_in(row, "source-date"))

    def test_one_row_per_record_carrying_all_eight_columns(self):
        records = (_model("a", _FULL)
                   + [_record("a", "speed", "decode_tokens_per_second", 4.0,
                              notes=evidence.SPEED_SOURCE_LLAMA_BENCH)]
                   + [_record("a", "resource", "peak_swap_used_gib", 1.5)])
        markup, _, _ = _render(records)
        rows = _table_rows(markup, "provenance-table")
        self.assertEqual(len(rows), len(records))
        for row in rows:
            for column in ("model", "axis", "metric", "value", "n", "protocol",
                           "source-path", "source-date"):
                self.assertIsNotNone(_td_in(row, column), column)

    def test_missing_values_render_as_an_em_dash_not_zero(self):
        records = [_record("a", "resource", "elapsed_seconds", None)]
        markup, _, _ = _render(_model("a", _FULL) + records)
        row = next(row for row in _table_rows(markup, "provenance-table")
                   if "elapsed_seconds" in row)
        self.assertEqual(_text(_td_in(row, "value")), _MISSING)
        self.assertEqual(_text(_td_in(row, "n")), _MISSING)

    def test_provenance_is_deterministic(self):
        records = _model("a", _FULL)
        self.assertEqual(render.provenance_table(records), render.provenance_table(records))


_CACHE = {path.name: str(path)
          for path in sorted(Path.home().joinpath(".cache/huggingface/hub").rglob("*.gguf"))}
_STANDARD100_SUMMARY = (_ROOT / "results" / "standard-100-v1" / "all-models-20261005"
                        / "summary.json")


@unittest.skipUnless(_STANDARD100_SUMMARY.exists(), "real Standard-100 artifact not present")
class RealArtifactRenderTests(unittest.TestCase):
    MINICPM = "minicpm5-2b-q4_k_m"
    PHI = "microsoft_phi-4-mini-instruct-q4_k_m"
    NANBEIGE = "nanbeige4.2-3b-q4_k_m"

    @classmethod
    def setUpClass(cls):
        cls.records = evidence.build_evidence_store(_ROOT, _CACHE)
        cls.scores = score.score_models(cls.records)
        cls.groups = score.tie_groups(cls.scores)
        cls.findings = audit.find_audit_findings(cls.records, cls.scores)
        cls.markup = render.render_html(cls.scores, cls.groups, cls.findings, _GENERATED_AT,
                                        cls.records)
        cls.by_key = {item.model_key: item for item in cls.scores}

    def test_every_model_including_unusable_and_unmeasured_is_visible(self):
        self.assertEqual(len(self.scores), 18)
        for item in self.scores:
            self.assertIn(f'data-model="{item.model_key}"', self.markup)

    def test_render_is_self_contained_on_real_data(self):
        self.assertNotIn("http://", self.markup)
        self.assertNotIn("https://", self.markup)
        self.assertNotIn("<script src=", self.markup)

    def test_evalplus_tie_is_not_two_distinct_ranks(self):
        self.assertEqual(self.by_key[self.MINICPM].categories["evalplus"].score,
                         self.by_key[self.PHI].categories["evalplus"].score)
        # only EvalPlus is shared: the two rows differ everywhere else, so the shared rank
        # cannot come from the rows being identical
        self.assertNotEqual(self.by_key[self.MINICPM].categories["gsm8k"].score,
                            self.by_key[self.PHI].categories["gsm8k"].score)
        self.assertNotEqual(self.by_key[self.MINICPM].categories["hellaswag"].score,
                            self.by_key[self.PHI].categories["hellaswag"].score)
        first = _text(_cell(self.markup, self.MINICPM, "rank"))
        second = _text(_cell(self.markup, self.PHI, "rank"))
        self.assertEqual(first, second)
        self.assertIn(render.TIED_MARKER, first)

    def test_low_power_marker_appears_on_the_real_page(self):
        # nanbeige's gsm8k is 22/25 -> the reasoner card rides a below-threshold sample
        self.assertIn("badge lowpower", _cell(self.markup, self.NANBEIGE, "gsm8k"))
        self.assertGreater(self.markup.count('class="badge lowpower"'), 0)

    def test_index_cells_report_their_contributing_categories_on_real_data(self):
        for item in self.scores:
            if item.quality_index is None:
                continue
            contributing = sum(1 for category in item.categories.values()
                               if category.score is not None)
            self.assertIn(f"n={contributing} of 5 categories",
                          _cell(self.markup, item.model_key, "index"), item.model_key)

    def test_the_partial_render_is_deterministic_on_real_data(self):
        again = render.render_html(self.scores, self.groups, self.findings, _GENERATED_AT,
                                   self.records)
        self.assertEqual(self.markup, again)

    def test_no_quality_speed_composite_is_the_headline(self):
        self.assertNotIn("composite index", self.markup.lower())

    def test_no_model_fits_and_every_spill_is_visible(self):
        measured = [item for item in self.scores if item.fits is not None]
        self.assertEqual(len(measured), 14)
        self.assertEqual([item.model_key for item in measured if item.fits], [])
        table = _table(self.markup, "resource-table")
        self.assertEqual(len(_table_rows(self.markup, "resource-table")), 18)
        for item in measured:
            row = _table_row(self.markup, "resource-table", item.model_key)
            self.assertIn("\u2717", _td_in(row, "fits"))
            self.assertIn(f"{item.peak_swap_used_gib:.2f}", _td_in(row, "swap"))

    def test_pareto_plots_every_model_with_a_speed_and_score(self):
        eligible = [item for item in self.scores
                    if item.quality_index is not None
                    and item.decode_tokens_per_second is not None]
        self.assertEqual(len(eligible), 14)
        svg = render.pareto_svg(self.scores)
        self.assertEqual(svg.count('class="pt '), len(eligible))
        for item in eligible:
            self.assertIn(f'data-model="{item.model_key}"', svg)
        self.assertIn('data-source="llama-bench"', svg)
        self.assertIn('data-source="standard-100-in-run"', svg)

    def test_provenance_has_one_row_per_record(self):
        rows = _table_rows(self.markup, "provenance-table")
        self.assertEqual(len(rows), len(self.records))
        self.assertGreater(len(rows), 200)

    def test_reliability_panels_are_protocol_separate_on_real_data(self):
        self.assertIsNotNone(_table(self.markup, "reliability-app-table"))
        self.assertIsNotNone(_table(self.markup, "reliability-standard-table"))
        row = _table_row(self.markup, "reliability-app-table", self.NANBEIGE)
        self.assertEqual(_text(_td_in(row, "loop_counts")), "0 of 5")
        self.assertNotIn("%", _td_in(row, "loop_fraction"))


if __name__ == "__main__":
    unittest.main()
