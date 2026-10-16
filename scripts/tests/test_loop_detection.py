import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
from loop_detection import OutputLoopDetector


class OutputLoopDetectorTests(unittest.TestCase):
    def test_detects_repeated_code_block_across_stream_chunks(self):
        block = "function renderCourierStatus(){ const status = document.querySelector('#status'); status.textContent = 'Ready for delivery'; return status; }"
        detector = OutputLoopDetector()
        signal = None
        for chunk in (block[:37], block[37:] + block[:19], block[19:] + block):
            signal = detector.feed(chunk.encode()) or signal
        self.assertIsNotNone(signal)
        self.assertGreaterEqual(signal.repetitions, 3)
        self.assertIn("renderCourierStatus", signal.excerpt)

    def test_does_not_flag_two_repeats_or_short_common_code_lines(self):
        detector = OutputLoopDetector()
        block = "function updateHud(){ document.querySelector('#score').textContent = String(score); }"
        self.assertIsNone(detector.feed((block + block).encode()))
        self.assertIsNone(detector.feed(("}\n" * 20).encode()))

    def test_does_not_flag_distinct_but_similar_markup(self):
        detector = OutputLoopDetector()
        html = "".join(
            f"<article class='task'><h2>Task {i}</h2><p>Unique description {i}</p></article>"
            for i in range(1, 12)
        )
        self.assertIsNone(detector.feed(html.encode()))

    def test_reports_each_loop_only_once(self):
        detector = OutputLoopDetector()
        block = "const repeatedSection = document.createElement('section'); repeatedSection.textContent = 'same';"
        self.assertIsNotNone(detector.feed((block * 4).encode()))
        self.assertIsNone(detector.feed((block * 4).encode()))


class LauncherLoopGuardTests(unittest.TestCase):
    def test_open_ended_loop_stops_child_and_saves_visible_stream(self):
        import tempfile
        import time
        import io
        from types import SimpleNamespace
        from unittest.mock import patch
        import local_app_benchmark as launcher

        block = "function renderCourierStatus(){ const status = document.querySelector('#status'); status.textContent = 'Ready for delivery'; return status; }"
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / "run.log"
            command = [
                sys.executable,
                "-u",
                "-c",
                "import sys,time; block=" + repr(block) + "; [sys.stdout.write(block) for _ in range(40)]; sys.stdout.flush(); time.sleep(10)",
            ]
            started = time.monotonic()
            captured = SimpleNamespace(buffer=io.BytesIO())
            with patch.object(launcher.sys, "stdout", captured):
                exit_code, elapsed, timed_out, match = launcher.run_streamed(
                    command, log, None, False,
                    loop_detector=OutputLoopDetector(),
                    stop_on_loop=True,
                )
            self.assertLess(time.monotonic() - started, 5)
            self.assertFalse(timed_out)
            self.assertIsNotNone(match)
            self.assertNotEqual(exit_code, 0)
            self.assertIn(block, log.read_text())
            self.assertIn("loop detected", log.read_text())

    def test_no_timeout_option_parses_without_deadline(self):
        import local_app_benchmark as launcher
        args = launcher.build_parser().parse_args(["--no-timeout", "--model", "fake.gguf", "--task", "pocket-dodge"])
        self.assertTrue(args.no_timeout)


if __name__ == "__main__":
    unittest.main()
