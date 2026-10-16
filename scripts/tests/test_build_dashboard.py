#!/usr/bin/env python3
"""Build-CLI behaviour and the acceptance criteria the build must satisfy.

Each acceptance criterion this module owns is driven through the real CLI against the
real artifacts under ``results/``:

* criterion 2  -- two builds on unchanged inputs are byte-identical,
* criterion 7  -- failed/incomplete models are present and labelled, never omitted,
* criterion 8  -- the loop-stop panel reproduces 38 of 65,
* criterion 11 -- the build only reads existing artifacts.

Run as ``python3 scripts/tests/test_build_dashboard.py`` (unittest, standard library only).
"""

import atexit
import contextlib
import datetime
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import build_dashboard
from dashboard import evidence

SCRIPT = ROOT / "scripts" / "build_dashboard.py"
RESULTS = ROOT / "results"
BATCH_SUMMARY = RESULTS / "local-app-benchmark-python-batch-20261006T045250" / "batch-summary.json"

#: Acceptance totals, hand-checked against the artifacts at this commit.
MODELS = 18
RECORDS = 231
TIE_GROUPS = 5
FINDINGS = 16
UNUSABLE = 10
#: 14 models have a Standard-100 run; 4 do not.
MEASURED = 14
UNMEASURED_MODELS = 4
#: Fit verdicts on the Standard-100 rows: the clean baseline measures 3 of the 14 a second
#: time, and spec 6.1 withholds their peak RSS from the Standard-100 table rather than
#: choosing between two comparable groups, so they read "not measured" (7 = 4 + 3) and the
#: remaining 11 are indeterminate. No Standard-100 row asserts a verdict, so `fits` is blank.
INDETERMINATE = 11
NOT_MEASURED = 7
LOOP_STOPPED = 38
LOOP_RUNS = 65
UNMEASURED = (
    "google_gemma-3-4b-it-q4_k_m",
    "minicpm5-2b-q8_0",
    "ministral-3-3b-reasoning-2512-q4_k_m",
    "qwen_qwen3.5-4b-q4_k_m",
)
OUTPUT_FILES = ("index.html", "scores.csv", "scores.json", "audit.md")

_TMP = tempfile.TemporaryDirectory()
atexit.register(_TMP.cleanup)


def _run(*extra, root=ROOT, output=None, env=None):
    """Run the CLI and return the completed process (``--output`` omitted when ``None``)."""
    command = [sys.executable, str(SCRIPT), "--root", str(root)]
    if output is not None:
        command += ["--output", str(output)]
    command += list(extra)
    return subprocess.run(command, cwd=str(ROOT), capture_output=True, text=True,
                          env=env, check=False)


def _output(name):
    """Return a not-yet-created output directory inside the module temp dir."""
    return Path(tempfile.mkdtemp(dir=_TMP.name)) / name


def _tree_state(path):
    """Return ``{relative path: sha256}`` for a tree, or ``None`` when it does not exist."""
    if not path.exists():
        return None
    return {str(item.relative_to(path)): hashlib.sha256(item.read_bytes()).hexdigest()
            for item in sorted(path.rglob("*")) if item.is_file()}


def _line_starting(text, prefix):
    """Return the first stdout line beginning with ``prefix``, or ``""``."""
    return next((line for line in text.splitlines() if line.startswith(prefix)), "")


class BuildCliTests(unittest.TestCase):
    def test_dry_run_prints_the_counts_and_writes_nothing(self):
        """A dry run reports the store's shape and leaves every byte on disk untouched."""
        before = _tree_state(RESULTS / "dashboard")
        default = _run("--dry-run")
        after = _tree_state(RESULTS / "dashboard")
        self.assertEqual(default.returncode, 0, default.stderr)
        self.assertEqual(before, after)
        # --root is pinned to ROOT, so the default output is <ROOT>/results/dashboard.
        self.assertFalse(_line_starting(default.stdout, "HTML:"), "a dry run printed an "
                         f"artifact path:\n{default.stdout}")
        self.assertIn(f"Models: {MODELS}", default.stdout)
        self.assertIn(f"Records: {RECORDS}", default.stdout)
        self.assertIn(f"Tie groups: {TIE_GROUPS}", default.stdout)
        self.assertIn(f"Clusters: {TIE_GROUPS}", default.stdout)
        self.assertIn(f"Audit findings: {FINDINGS}", default.stdout)
        self.assertIn("nothing written", default.stdout.lower())

        explicit = _output("dashboard")
        result = _run("--dry-run", output=explicit)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(explicit.exists())

    def test_build_is_deterministic_across_two_runs(self):
        """Acceptance criterion 2: byte-identical output across processes and hash seeds."""
        first, second = _output("one"), _output("two")
        left = _run(output=first, env={**os.environ, "PYTHONHASHSEED": "0"})
        right = _run(output=second, env={**os.environ, "PYTHONHASHSEED": "12345"})
        self.assertEqual(left.returncode, 0, left.stderr)
        self.assertEqual(right.returncode, 0, right.stderr)
        self.assertEqual(sorted(path.name for path in first.iterdir()), sorted(OUTPUT_FILES))
        for name in OUTPUT_FILES:
            self.assertTrue((first / name).is_file(), name)
            self.assertEqual((first / name).read_bytes(), (second / name).read_bytes(), name)

    def test_generated_at_is_the_newest_input_artifact_mtime_not_wall_clock(self):
        """Acceptance criterion 2: the timestamp is a property of the artifacts, not the clock."""
        output = _output("dashboard")
        result = _run(output=output)
        self.assertEqual(result.returncode, 0, result.stderr)
        generated_at = json.loads((output / "scores.json").read_text(encoding="utf-8"))["generated_at"]
        records = evidence.build_evidence_store(ROOT, {})
        self.assertEqual(generated_at, max(record.source_mtime for record in records))
        now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        self.assertLess(generated_at, now)

    def test_missing_results_tree_exits_non_zero_with_a_clear_message(self):
        """A ``--root`` without ``results/`` fails loudly and creates no output directory."""
        root = Path(tempfile.mkdtemp(dir=_TMP.name)) / "absent"
        result = _run(root=root)
        self.assertEqual(result.returncode, 2)
        self.assertIn("results", result.stderr)
        self.assertTrue(result.stderr.strip())
        self.assertEqual(result.stdout, "")
        self.assertFalse((root / "results" / "dashboard").exists())

    def test_build_does_not_modify_any_input_artifact(self):
        """Acceptance criterion 11: the build only reads."""
        before = _tree_state(RESULTS)
        output = _output("dashboard")
        result = _run(output=output)
        after = _tree_state(RESULTS)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(before, after)
        self.assertTrue((output / "index.html").is_file())

    def test_main_takes_an_argument_list_and_returns_an_exit_code(self):
        """The documented interface: ``main(argv: list[str] | None = None) -> int``."""
        output = _output("dashboard")
        with contextlib.redirect_stdout(io.StringIO()) as stdout:
            code = build_dashboard.main(["--root", str(ROOT), "--output", str(output),
                                         "--dry-run"])
        self.assertIsInstance(code, int)
        self.assertEqual(code, 0)
        self.assertIn(f"Models: {MODELS}", stdout.getvalue())
        self.assertFalse(output.exists())


class AcceptanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.output = _output("dashboard")
        cls.result = _run(output=cls.output)
        if cls.result.returncode != 0:
            raise AssertionError(f"build failed:\n{cls.result.stderr}")
        cls.payload = json.loads((cls.output / "scores.json").read_text(encoding="utf-8"))
        cls.models = cls.payload["models"]
        cls.page = (cls.output / "index.html").read_text(encoding="utf-8")

    def test_stdout_reports_reproduced_loop_stop_count_of_38(self):
        """Acceptance criterion 8, against the 65-run app batch itself."""
        batch = json.loads(BATCH_SUMMARY.read_text(encoding="utf-8"))
        runs = batch["runs"]
        stopped = sum(1 for run in runs if run.get("status") == "loop-stopped")
        self.assertEqual((stopped, len(runs)), (LOOP_STOPPED, LOOP_RUNS))
        self.assertIn(f"Loop-stop reproduction: {LOOP_STOPPED} of {LOOP_RUNS}",
                      self.result.stdout)

    def test_stdout_reports_the_missing_models_as_installed_but_unmeasured(self):
        """Spec 12.1: installed with no quality measurement, named on the terminal."""
        line = _line_starting(self.result.stdout, "Installed but unmeasured")
        self.assertTrue(line, f"no unmeasured line:\n{self.result.stdout}")
        names = line.split(":", 1)[1]
        self.assertEqual({name.strip() for name in names.split(",")}, set(UNMEASURED))

    def test_absent_hugging_face_cache_still_succeeds_with_every_model_uninstalled(self):
        """R15: the cache is an enrichment, not a prerequisite."""
        home = Path(tempfile.mkdtemp(dir=_TMP.name))
        output = _output("dashboard")
        result = _run(output=output, env={**os.environ, "HOME": str(home)})
        self.assertEqual(result.returncode, 0, result.stderr)
        models = json.loads((output / "scores.json").read_text(encoding="utf-8"))["models"]
        self.assertEqual(len(models), MODELS)
        self.assertFalse(any(model["installed"] for model in models))
        self.assertIn("Installed but unmeasured (0)", result.stdout)

    def test_index_html_is_self_contained(self):
        """Acceptance criterion 3: the page needs no network and no external script."""
        self.assertNotIn("http://", self.page)
        self.assertNotIn("https://", self.page)
        self.assertNotIn("<script src=", self.page)

    def test_provenance_table_carries_every_evidence_record(self):
        """Acceptance criterion 4: every score resolves to a source artifact path + date."""
        block = re.search(r'<table id="provenance-table">.*?</table>', self.page, re.S).group(0)
        rows = re.findall(r"<tr data-model=.*?</tr>", block, re.S)
        self.assertEqual(len(rows), RECORDS)
        for column in ("source-path", "source-date"):
            self.assertEqual(sum(f'data-col="{column}"' in row for row in rows), RECORDS)

    def test_outputs_record_the_hand_checked_acceptance_totals(self):
        """Criteria 7 and 12.6: every model present, unusable and fit flags as measured."""
        self.assertEqual(self.payload["model_count"], MODELS)
        self.assertEqual(len(self.models), MODELS)
        unusable = {model["model_key"] for model in self.models if model["unusable"]}
        self.assertEqual(len(unusable), UNUSABLE)
        self.assertIn("jamba-reasoning-3b-q4_k_m", unusable)
        self.assertIn("lfm2.5-1.2b-thinking-q4_k_m", unusable)
        unmeasured = [model["model_key"] for model in self.models
                      if model["quality_index"] is None]
        self.assertEqual(set(unmeasured), set(UNMEASURED))
        fits = [model["fits"] for model in self.models]
        self.assertEqual(fits.count(True), 0)
        self.assertEqual(fits.count(False), 0)
        self.assertEqual(fits.count(None), MODELS)
        verdicts = [model["fit_verdict"] for model in self.models]
        self.assertEqual(verdicts.count("fits"), 0)
        self.assertEqual(verdicts.count("does not fit"), 0)
        self.assertEqual(verdicts.count("indeterminate"), INDETERMINATE)
        self.assertEqual(verdicts.count("not measured"), NOT_MEASURED)

    def test_page_carries_the_historical_and_separate_protocol_groups(self):
        """R45: spec 13's two systems and spec 12.3's coding runs are visible and unmerged."""
        self.assertEqual(self.page.count('id="historical-table-'), 3)
        self.assertIn("Label-only (spec 13)", self.page)
        for label in ("v1.1", "Phase 9", "EvalPlus-164"):
            self.assertIn(label, self.page)

    def test_page_carries_the_inferred_truncation_column(self):
        """R44: the truncation column exists and is labelled inferred, valued per model."""
        self.assertIn("Truncation (inferred)", self.page)
        rates = [model["truncation_rate"] for model in self.models]
        self.assertEqual(sum(1 for rate in rates if rate is not None), MEASURED)
        self.assertEqual(sum(1 for rate in rates if rate is None), UNMEASURED_MODELS)


if __name__ == "__main__":
    unittest.main()
