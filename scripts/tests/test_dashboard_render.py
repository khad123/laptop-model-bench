import atexit
import html
import math
import re
import sys
import tempfile
import unittest
from dataclasses import replace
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


def _svg_point(svg, model_key):
    match = re.search(r'<(?:circle|polygon|rect)[^>]*data-model="%s"[^>]*>' % re.escape(model_key),
                      svg)
    return match.group(0) if match else None


def _svg_state(svg, model_key):
    element = _svg_point(svg, model_key) or ""
    match = re.search(r'class="([^"]+)"', element)
    return match.group(1) if match else ""


def _expected_frontier(scores):
    """Recompute the Pareto-optimal set from the data, independently of the renderer."""
    plotted = [item for item in scores
               if item.quality_index is not None and item.decode_tokens_per_second is not None]
    frontier = set()
    for item in plotted:
        dominated = any(
            other is not item
            and other.decode_tokens_per_second >= item.decode_tokens_per_second
            and other.quality_index >= item.quality_index
            and (other.decode_tokens_per_second > item.decode_tokens_per_second
                 or other.quality_index > item.quality_index)
            for other in plotted)
        if not dominated:
            frontier.add(item.model_key)
    return frontier


class ShellTests(unittest.TestCase):
    def setUp(self):
        self.records = _model("a", _FULL)
        self.markup, self.scores, self.groups = _render(self.records)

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
            render.write_outputs(self.scores, self.groups, [], target, _GENERATED_AT,
                                 self.records)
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

    def test_quality_table_has_an_accessible_name(self):
        markup, _, _ = _render(_model("a", _FULL))
        table = _table(markup, "quality-table")
        self.assertIn("<caption>", table)
        self.assertIn("tied-with", table.lower())

    def test_unlabelled_speed_source_uses_the_one_settled_term(self):
        records = (_model("a", _FULL)
                   + [_record("a", "speed", "decode_tokens_per_second", 4.0, notes="")])
        _, cell = render._speed_value(score.score_models(records)[0])
        self.assertIn("source unknown", cell)
        self.assertNotIn("unlabelled", cell)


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

    def test_audit_headers_are_scoped(self):
        findings = [audit.AuditFinding(severity="high", model_key="m",
                                       kind="incomplete_run", detail="d")]
        markup, _, _ = _render(_model("a", _FULL), findings=findings)
        header = markup.split('<table id="audit-table">')[1].split("</thead>")[0]
        self.assertEqual(header.count('scope="col"'), 4)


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
                                         Path(tmp), _GENERATED_AT, self.records)
            self.assertEqual(len(paths), 4)
            self.assertEqual([path.name for path in paths],
                             ["index.html", "scores.csv", "scores.json", "audit.md"])
            for path in paths:
                self.assertTrue(path.is_file())
                self.assertGreater(path.stat().st_size, 0)

    def test_audit_markdown_comes_from_the_shared_renderer(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = render.write_outputs(self.scores, self.groups, self.findings,
                                         Path(tmp), _GENERATED_AT, self.records)
            audit_text = paths[3].read_text(encoding="utf-8")
        self.assertEqual(audit_text, audit.render_audit_markdown(self.findings))

    def test_csv_has_one_row_per_model_including_unmeasured(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = render.write_outputs(self.scores, self.groups, self.findings,
                                         Path(tmp), _GENERATED_AT, self.records)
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
                                         Path(tmp), _GENERATED_AT, self.records)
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
            paths = render.write_outputs(scores, groups, [], Path(tmp), _GENERATED_AT, records)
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
                                           Path(first), _GENERATED_AT, self.records)
                two = render.write_outputs(self.scores, self.groups, self.findings,
                                           Path(second), _GENERATED_AT, self.records)
                for left, right in zip(one, two):
                    self.assertEqual(left.read_bytes(), right.read_bytes())

    def test_write_outputs_requires_records(self):
        # the build path must not be able to emit a page without provenance
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(TypeError):
                render.write_outputs(self.scores, self.groups, self.findings, Path(tmp),
                                     _GENERATED_AT)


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
        # the class is applied to the right points, per the computed dominance relation
        fast = _svg_point(svg, "fast-strong")
        slow = _svg_point(svg, "slow-weak")
        self.assertIn("frontier", _svg_state(svg, "fast-strong"))
        self.assertIn("dominated", _svg_state(svg, "slow-weak"))
        # secondary: the stylesheet draws the two classes distinctly
        self.assertIn(".pareto .pt.dominated{fill:none", markup)
        self.assertIn(".pareto .pt.frontier{fill:#1a5276", markup)
        self.assertNotIn("fill:none", fast)
        self.assertNotIn("frontier", slow)

    def test_dominance_is_on_both_axes_not_speed_alone(self):
        # a point that is faster but worse must NOT dominate a slower, better point
        records = (_model("quick-low", {"evalplus": (3, 30)})
                   + [_record("quick-low", "speed", "decode_tokens_per_second", 20.0,
                              notes=evidence.SPEED_SOURCE_LLAMA_BENCH)]
                   + _model("slow-high", {"evalplus": (27, 30)})
                   + [_record("slow-high", "speed", "decode_tokens_per_second", 5.0,
                              notes=evidence.SPEED_SOURCE_LLAMA_BENCH)])
        _, scores, _ = _render(records)
        svg = render.pareto_svg(scores)
        self.assertIn("frontier", _svg_state(svg, "quick-low"))
        self.assertIn("frontier", _svg_state(svg, "slow-high"))
        self.assertEqual(_expected_frontier(scores), {"quick-low", "slow-high"})

    def test_pareto_emits_a_visible_legend_for_each_source(self):
        markup, scores, _ = _render(self._records())
        svg = render.pareto_svg(scores)
        self.assertRegex(svg, r'<circle class="legend"')
        self.assertRegex(svg, r'<polygon class="legend"')
        self.assertRegex(svg, r'<rect class="legend"')
        self.assertIn("llama-bench (circle)", svg)
        self.assertIn("standard-100-in-run (diamond)", svg)
        self.assertIn("source unknown (square)", svg)
        section = _section(markup, "pareto")
        self.assertIn("llama-bench (circle)", section)
        self.assertIn("standard-100-in-run (diamond)", section)

    def test_an_unlabelled_source_is_drawn_as_a_square_not_a_circle(self):
        records = (_model("mystery", _FULL)
                   + [_record("mystery", "speed", "decode_tokens_per_second", 5.0)])
        scores = score.score_models(records)
        svg = render.pareto_svg(scores)
        self.assertRegex(svg, r'<rect[^>]*data-model="mystery"[^>]*'
                              r'data-source="source unknown"')
        self.assertNotRegex(svg, r'<circle[^>]*data-model="mystery"')

    def test_y_axis_is_never_ticked_below_zero(self):
        # min quality 0.0, max 80.0 -> a naive 8% pad would tick at -6.4
        records = (_model("zero", {"evalplus": (0, 30)})
                   + [_record("zero", "speed", "decode_tokens_per_second", 2.0,
                              notes=evidence.SPEED_SOURCE_LLAMA_BENCH)]
                   + _model("high", {"evalplus": (24, 30)})
                   + [_record("high", "speed", "decode_tokens_per_second", 8.0,
                              notes=evidence.SPEED_SOURCE_LLAMA_BENCH)])
        svg = render.pareto_svg(score.score_models(records))
        ticks = re.findall(r'<text class="tick"[^>]*>([^<]+)</text>', svg)
        self.assertTrue(ticks)
        for tick in ticks:
            self.assertFalse(tick.startswith("-"), tick)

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
        return (_model("legacy", _FULL)
                + [_record("legacy", "resource", "peak_rss_gib", 5.14),
                   _record("legacy", "resource", "elapsed_seconds", 1703.0),
                   _record("legacy", "resource", "peak_swap_used_gib", 2.26)]
                + _model("fitter", _FULL)
                + [_record("fitter", "resource", "peak_rss_gib", 2.0),
                   _record("fitter", "resource", "peak_swap_used_gib", 0.0),
                   _record("fitter", "resource", "swap_in_gib", 0.0013),
                   _record("fitter", "resource", "available_ram_gib", 5.0)]
                + _model("unfit", _FULL)
                + [_record("unfit", "resource", "peak_rss_gib", 5.14),
                   _record("unfit", "resource", "peak_swap_used_gib", 2.45),
                   _record("unfit", "resource", "swap_in_gib", 1.5),
                   _record("unfit", "resource", "available_ram_gib", 1.0)]
                + _model("telemetry-less", _FULL))

    def test_ram_headroom_is_shown_against_7_4_gib(self):
        markup, _, _ = _render(self._records())
        header = _table(markup, "resource-table").split("</thead>")[0]
        self.assertIn("7.4 GiB", header)
        row = _table_row(markup, "resource-table", "legacy")
        # 7.4 - 5.14 = 2.26
        self.assertEqual(_text(_td_in(row, "headroom")), "2.26")

    def test_legacy_data_renders_indeterminate_with_a_visible_reason(self):
        # R48: the verdict the legacy data cannot support must not be asserted as "does not
        # fit"; it is indeterminate and the reason is visible, not a hover title.
        markup, _, _ = _render(self._records())
        row = _table_row(markup, "resource-table", "legacy")
        fits = _td_in(row, "fits")
        self.assertTrue(_text(fits).startswith(_MISSING))
        self.assertIn("indeterminate", fits)
        self.assertNotIn("\u2717", fits)
        self.assertNotIn("\u2713", fits)
        # the reason is on the page, not only in a title attribute
        self.assertIn("kernel housekeeping", fits)
        self.assertNotIn("title=", fits)
        # the swap value is still shown beside the verdict
        self.assertIn("2.26", _td_in(row, "swap"))

    def test_not_measured_and_indeterminate_render_differently(self):
        markup, _, _ = _render(self._records())
        indeterminate = _text(_td_in(_table_row(markup, "resource-table", "legacy"), "fits"))
        not_measured = _text(
            _td_in(_table_row(markup, "resource-table", "telemetry-less"), "fits"))
        self.assertIn("indeterminate", indeterminate)
        self.assertIn("not measured", not_measured)
        self.assertNotIn("not measured", indeterminate)
        self.assertNotIn("indeterminate", not_measured)
        self.assertNotEqual(indeterminate, not_measured)

    def test_corrected_criterion_marks_a_fit(self):
        markup, _, _ = _render(self._records())
        row = _table_row(markup, "resource-table", "fitter")
        self.assertIn("\u2713", _td_in(row, "fits"))

    def test_corrected_criterion_marks_a_non_fit_with_its_reason(self):
        markup, _, _ = _render(self._records())
        row = _table_row(markup, "resource-table", "unfit")
        fits = _td_in(row, "fits")
        self.assertIn("\u2717", fits)
        self.assertIn("swap-in", fits)

    def test_all_four_known_verdicts_render(self):
        markup, _, _ = _render(self._records())
        cells = {key: _td_in(_table_row(markup, "resource-table", key), "fits")
                 for key in ("fitter", "unfit", "legacy", "telemetry-less")}
        self.assertIn("\u2713", cells["fitter"])
        self.assertIn("\u2717", cells["unfit"])
        self.assertIn("indeterminate", cells["legacy"])
        self.assertIn("not measured", cells["telemetry-less"])

    def test_unknown_fit_verdict_raises_rather_than_being_mislabelled(self):
        # a fifth verdict must fail loudly, not silently render as "not measured"
        records = (_model("a", _FULL)
                   + [_record("a", "resource", "peak_rss_gib", 3.0)])
        item = score.score_models(records)[0]
        rogue = replace(item, fit_verdict="plausible", fit_reason="invented")
        with self.assertRaises(ValueError):
            render._fits_cell(rogue)

    def test_no_fit_verdict_is_asserted_in_the_methodology_or_the_cells(self):
        markup, _, _ = _render(self._records())
        self.assertNotIn("0 of 18 models fit", markup)
        self.assertIn("could not tell kernel housekeeping from real pressure", markup)

    def test_elapsed_seconds_is_never_rendered_as_a_ram_figure(self):
        # R18: several resource records exist; elapsed_seconds is a duration, not memory
        markup, _, _ = _render(self._records())
        table = _table(markup, "resource-table")
        self.assertNotIn("1703", table)
        self.assertNotIn("elapsed", table.lower())

    def test_number_cell_renders_missing_for_none(self):
        # R46: the None branch of _number_cell must be an em dash, never "0.00"
        self.assertEqual(render._number_cell(None), _MISSING)
        self.assertEqual(render._number_cell(2.0), "2.00")

    def test_none_size_and_rss_cells_are_em_dash_not_zero(self):
        # the two columns most likely to regress; both hit the None branch on real data
        records = [_quality("uninstalled", "evalplus", 21, 30, installed=False)]
        markup, _, _ = _render(records)
        resource = _table_row(markup, "resource-table", "uninstalled")
        self.assertEqual(_text(_td_in(resource, "rss")), _MISSING)
        self.assertEqual(_text(_td_in(resource, "size")), _MISSING)
        self.assertNotIn("0.00", _td_in(resource, "rss"))
        self.assertNotIn("0.00", _td_in(resource, "size"))
        self.assertEqual(_text(_cell(markup, "uninstalled", "size")), _MISSING)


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

    def test_caption_states_when_records_were_not_supplied(self):
        # without records the em dash means "not supplied here", not "not measured"
        markup = render.render_html(score.score_models(_model("a", _FULL)), [], [],
                                    _GENERATED_AT)
        section = _section(markup, "reliability")
        self.assertIn("records were not supplied", section)

    def test_caption_does_not_claim_missing_records_when_supplied(self):
        markup, _, _ = _render(self._records())
        self.assertNotIn("records were not supplied", _section(markup, "reliability"))

    def test_truncation_column_is_labelled_inferred_and_shows_the_rate(self):
        records = (_model("truncated", _FULL)
                   + [_record("truncated", "reliability", "format_compliance", 0.7, n=100,
                              notes="test_failure=9")])
        scores = score.score_models(records, {
            "truncated": evidence.TruncationStat(
                rate=0.04, n=100,
                notes="inferred, not measured: 4 of 100 tasks hit the cap (spec 12.5)")})
        groups = score.tie_groups(scores)
        markup = render.render_html(scores, groups, [], _GENERATED_AT, records)
        header = _table(markup, "reliability-standard-table").split("</thead>")[0]
        self.assertIn("Truncation (inferred)", header)
        row = _table_row(markup, "reliability-standard-table", "truncated")
        self.assertIn("0.04", _td_in(row, "truncation"))
        self.assertIn("inferred", _td_in(row, "truncation"))

    def test_absent_truncation_renders_as_an_em_dash(self):
        markup, _, _ = _render(self._records())
        row = _table_row(markup, "reliability-standard-table", "quiet")
        self.assertEqual(_text(_td_in(row, "truncation")), _MISSING)


class HistoricalSectionTests(unittest.TestCase):
    def _groups(self):
        return [
            evidence.HistoricalGroup(
                label="v1.1 leaderboard", protocol="v1.1 weighted composite",
                disagreement="shares no comparable_group with Standard-100 (spec 13).",
                entries=(("Qwen3.5-2B (Q4_K_M)", 78.59),)),
            evidence.HistoricalGroup(
                label="Phase 9 composite", protocol="Phase 9 weighted composite",
                disagreement="predates Standard-100 (spec 13).",
                entries=(("K2-Horizon-0.9B (Q4_K_M)", 57.05),)),
        ]

    def test_groups_are_separate_labelled_and_unmerged(self):
        markup = render.render_html([], [], [], _GENERATED_AT, None, self._groups())
        section = _section(markup, "historical")
        self.assertIn("Label-only (spec 13)", section)
        self.assertIn("v1.1 leaderboard", section)
        self.assertIn("Phase 9 composite", section)
        self.assertEqual(section.count('id="historical-table-'), 2)
        self.assertIn("78.59", section)
        self.assertIn("57.05", section)

    def test_not_supplied_group_states_so_rather_than_going_blank(self):
        markup = render.render_html([], [], [], _GENERATED_AT)
        section = _section(markup, "historical")
        self.assertIn("No historical or separate-protocol artifacts were supplied", section)


class LoopDenominatorTests(unittest.TestCase):
    def _row(self, counts):
        records = (_model("m", _FULL)
                   + [_record("m", "reliability", "loop_stop_rate", 0.4),
                      _record("m", "reliability", "loop_stop_counts", 2.0, notes=counts)])
        markup, _, _ = _render(records)
        return _table_row(markup, "reliability-app-table", "m")

    def test_denominator_is_read_from_the_recorded_counts_string(self):
        # the "N of M" format is evidence.py's contract; if it changes this fails loudly
        row = self._row("3 of 7")
        self.assertEqual(_text(_td_in(row, "loop_counts")), "3 of 7")
        self.assertIn("n=7", _td_in(row, "loop_fraction"))

    def test_counts_string_without_a_denominator_degrades_without_an_n(self):
        row = self._row("some stops")
        self.assertNotIn("n=", _td_in(row, "loop_fraction"))
        self.assertIn("20-point steps", _td_in(row, "loop_fraction"))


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

    def test_provenance_details_is_open_so_a_static_capture_keeps_it(self):
        # acceptance criterion 4 reaches a printed/archived page only if it is not collapsed
        markup, _, _ = _render(_model("a", _FULL))
        self.assertIn('<details class="prov" open>', markup)

    def test_provenance_lists_the_distinct_source_artifacts_visibly(self):
        # a compact, printable path-and-date list, outside the wide table
        records = (_model("a", _FULL)
                   + [_record("b", "speed", "decode_tokens_per_second", 4.0,
                              notes=evidence.SPEED_SOURCE_LLAMA_BENCH)])
        markup, _, _ = _render(records)
        section = _section(markup, "provenance")
        sources = re.search(r'<ul class="sources">(.*?)</ul>', section, re.S).group(1)
        self.assertIn("Source path and date", section)
        self.assertIn("1 distinct path-and-date pair", section)
        self.assertEqual(sources.count("<li>"), 1)  # both records share one source artifact
        self.assertIn(_SOURCE, sources)
        self.assertIn(_MTIME, sources)
        self.assertIn(f"{len(records)} records", sources)

    def test_source_artifact_list_counts_each_artifact(self):
        first = _record("a", "speed", "decode_tokens_per_second", 4.0, notes="llama-bench")
        second = _record("a", "speed", "prefill_tokens_per_second", 9.0, notes="llama-bench")
        records = _model("a", _FULL) + [first, second]
        markup, _, _ = _render(records)
        sources = re.search(r'<ul class="sources">(.*?)</ul>',
                            _section(markup, "provenance"), re.S).group(1)
        self.assertEqual(sources.count("<li>"), 1)  # every record shares one artifact
        self.assertIn(f"{len(records)} records", sources)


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

    def test_no_fit_verdict_is_asserted_and_every_spill_is_still_visible(self):
        # R48: the 11 Standard-100 models that nothing else measures are indeterminate, never
        # "does not fit". The 7 "not measured" rows are the 4 with no Standard-100 run plus
        # the 3 the clean baseline now also measures, whose peak RSS is withheld by spec 6.1's
        # comparable-group guard. The swap values remain on the page for all of them.
        measured = [item for item in self.scores
                    if item.fit_verdict == score.FIT_VERDICT_INDETERMINATE]
        unmeasured = [item for item in self.scores
                      if item.fit_verdict == score.FIT_VERDICT_NOT_MEASURED]
        self.assertEqual(len(measured), 11)
        self.assertEqual(len(unmeasured), 7)
        self.assertEqual([item.model_key for item in self.scores if item.fits is not None], [])
        table = _table(self.markup, "resource-table")
        self.assertNotIn("\u2717", table)
        self.assertEqual(len(_table_rows(self.markup, "resource-table")), 18)
        for item in measured:
            row = _table_row(self.markup, "resource-table", item.model_key)
            self.assertIn("indeterminate", _td_in(row, "fits"))
            self.assertIn(f"{item.peak_swap_used_gib:.2f}", _td_in(row, "swap"))
        for item in unmeasured:
            if item.peak_swap_used_gib is None:
                continue
            row = _table_row(self.markup, "resource-table", item.model_key)
            self.assertIn(f"{item.peak_swap_used_gib:.2f}", _td_in(row, "swap"))

    def test_pareto_plots_every_model_with_a_speed_and_score(self):
        eligible = [item for item in self.scores
                    if item.quality_index is not None
                    and item.decode_tokens_per_second is not None]
        # 14 models have a Standard-100 run; 3 of them lose their decode rate to the clean
        # baseline's comparable-group conflict, so 11 remain plottable from this protocol.
        self.assertEqual(len(eligible), 11)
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

    def test_pareto_frontier_and_dominated_sets_are_exact(self):
        # protected against a dominance mutation: recompute the relation independently
        svg = render.pareto_svg(self.scores)
        expected = _expected_frontier(self.scores)
        self.assertEqual(expected, {
            "microsoft_phi-4-mini-instruct-q4_k_m", "nanbeige4.2-3b-q4_k_m",
            "neohorse-1-4b.q4_k_m", "qwen_qwen3.5-0.8b-q4_k_m", "qwen_qwen3.5-2b-q4_k_m",
            "toolcall-2b-q4_k_m"})
        plotted = [item for item in self.scores
                   if item.quality_index is not None
                   and item.decode_tokens_per_second is not None]
        self.assertEqual(len(plotted), 11)
        seen_frontier = {item.model_key for item in plotted
                         if "frontier" in _svg_state(svg, item.model_key)}
        seen_dominated = {item.model_key for item in plotted
                          if "dominated" in _svg_state(svg, item.model_key)}
        self.assertEqual(seen_frontier, expected)
        self.assertEqual(seen_dominated, {item.model_key for item in plotted} - expected)
        self.assertEqual(len(seen_dominated), 5)

    def test_pareto_note_names_every_unplottable_model(self):
        # the §12.4 never-dropped guarantee: deleting this note must fail the suite
        unplottable = ("google_gemma-3-4b-it-q4_k_m", "minicpm5-2b-q8_0",
                       "ministral-3-3b-reasoning-2512-q4_k_m", "qwen_qwen3.5-4b-q4_k_m")
        note = render._pareto_note(self.scores)
        self.assertIn("Not plottable", note)
        section = _section(self.markup, "pareto")
        for key in unplottable:
            self.assertIn(key, note, key)
            self.assertIn(key, section, key)

    def test_real_store_loop_counts_use_the_n_of_m_format(self):
        # pins the evidence.py coupling that _loop_denominator parses
        seen = 0
        for item in self.scores:
            if item.loop_stop_counts is None:
                continue
            self.assertRegex(item.loop_stop_counts, r"^\d+ of \d+$",
                             item.model_key)
            seen += 1
        self.assertEqual(seen, 13)

    def test_provenance_is_open_on_the_real_page(self):
        self.assertIn('<details class="prov" open>', self.markup)

    def test_provenance_source_list_is_complete_on_real_data(self):
        section = _section(self.markup, "provenance")
        self.assertIn("Source path and date", section)
        sources = re.search(r'<ul class="sources">(.*?)</ul>', section, re.S).group(1)
        self.assertEqual(sources.count("<li>"), 17)
        self.assertIn("231 records", section)
        self.assertIn("standard-100-v1/all-models-20261005/summary.json", sources)
        self.assertIn("local-app-benchmark-python-batch-20261006T045250/batch-summary.json",
                      sources)
        # the second protocol's own artifact is a source, listed beside the others
        self.assertIn("clean-baseline-20261015/measurements.json", sources)


if __name__ == "__main__":
    unittest.main()
