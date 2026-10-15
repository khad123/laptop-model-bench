import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from dashboard import evidence, render, render_common, score


class ConstantTests(unittest.TestCase):
    def test_missing_data_markers_are_the_documented_glyphs(self):
        self.assertEqual(render_common.MISSING, "\u2014")
        self.assertEqual(render_common.FITS_YES, "\u2713")
        self.assertEqual(render_common.FITS_NO, "\u2717")
        self.assertNotEqual(render_common.FITS_YES, render_common.FITS_NO)
        self.assertNotEqual(render_common.MISSING, "0")

    def test_spec_5_7_thresholds_live_together(self):
        # the headroom warning band is re-exported from score, beside RAM_BUDGET_GIB
        self.assertIs(render_common.HEADROOM_WARNING_GIB, score.HEADROOM_WARNING_GIB)
        self.assertEqual(render_common.HEADROOM_WARNING_GIB, 1.0)
        self.assertEqual(score.RAM_BUDGET_GIB, 7.4)

    def test_unknown_source_has_one_name(self):
        self.assertEqual(render.UNKNOWN_SOURCE, evidence.UNKNOWN_SOURCE)
        self.assertEqual(evidence.UNKNOWN_SOURCE, "source unknown")

    def test_protocol_identifiers_and_run_count_are_pinned(self):
        self.assertEqual(render_common.APP_PROTOCOL, "app-generation")
        self.assertEqual(render_common.STANDARD_PROTOCOL, "standard-100-v1")
        self.assertEqual(render_common.APP_RUNS_PER_MODEL, 5)
        self.assertEqual(render_common.FORMAT_COMPLIANCE_CEILING, 0.70)

    def test_render_reexports_the_tie_marker(self):
        self.assertEqual(render.TIED_MARKER, render_common.TIED_MARKER)


class StylesheetTests(unittest.TestCase):
    def test_stylesheet_is_self_contained(self):
        css = render_common.CSS
        for token in ("http://", "https://", "@import", "url(", "<link"):
            self.assertNotIn(token, css, token)

    def test_stylesheet_styles_the_views_this_page_renders(self):
        css = render_common.CSS
        for selector in (".pareto .pt.frontier", ".pareto .pt.dominated{fill:none",
                         ".badge.swap", ".badge.tight", "details.prov",
                         "#resource-table", "#reliability-app-table",
                         "#reliability-standard-table", "#provenance-table",
                         ".nofit-row", "#quality-table th{cursor:pointer"):
            self.assertIn(selector, css, selector)


class ScriptTests(unittest.TestCase):
    def test_sort_handler_is_scoped_to_the_quality_table_only(self):
        js = render_common.JS
        self.assertIn("#quality-table", js)
        self.assertNotIn("#audit-table", js)
        self.assertNotIn("#provenance-table", js)
        self.assertNotIn("http://", js)
        self.assertNotIn("https://", js)

    def test_sort_handler_keeps_a_keyboard_path(self):
        self.assertIn("keydown", render_common.JS)
        self.assertIn("Enter", render_common.JS)


class WiringTests(unittest.TestCase):
    def test_render_html_embeds_the_extracted_assets_exactly(self):
        markup = render.render_html([], [], [], "2026-10-15T05:00:00+00:00")
        self.assertIn(f"<style>{render_common.CSS}</style>", markup)
        self.assertIn(f"<script>{render_common.JS}</script>", markup)
        self.assertEqual(markup.count("<style"), 1)
        self.assertEqual(markup.count("<script"), 1)

    def test_entry_page_renders_with_no_inputs(self):
        markup = render.render_html([], [], [], "2026-10-15T05:00:00+00:00")
        self.assertIn("<h1>Laptop model bench</h1>", markup)
        self.assertIn("No model has both a quality index and a decode rate", markup)


if __name__ == "__main__":
    unittest.main()
