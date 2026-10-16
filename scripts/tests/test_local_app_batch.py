import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
import local_app_benchmark as launcher


class LocalAppBatchTests(unittest.TestCase):
    def test_all_flag_is_available(self):
        args = launcher.build_parser().parse_args(["--all", "--mode", "normal"])
        self.assertTrue(args.all)

    def test_resume_flag_is_available(self):
        args = launcher.build_parser().parse_args(["--all", "--mode", "normal", "--resume"])
        self.assertTrue(args.resume)

    def test_resume_skips_finished_or_loop_stopped_runs_but_retries_incomplete(self):
        self.assertFalse(launcher.batch_entry_needs_run({"status": "completed"}))
        self.assertFalse(launcher.batch_entry_needs_run({"status": "loop-stopped"}))
        self.assertTrue(launcher.batch_entry_needs_run({"status": "not-started"}))
        self.assertTrue(launcher.batch_entry_needs_run({"status": "interrupted"}))

    def test_batch_plan_runs_every_task_for_every_model_in_order(self):
        models = [Path("/models/alpha.gguf"), Path("/models/beta.gguf")]
        tasks = [{"id": f"task-{index}", "name": f"Task {index}"} for index in range(1, 4)]
        plan = launcher.build_batch_plan(models, tasks)
        self.assertEqual(
            [(model.name, task["id"]) for model, task in plan],
            [("alpha.gguf", "task-1"), ("alpha.gguf", "task-2"), ("alpha.gguf", "task-3"),
             ("beta.gguf", "task-1"), ("beta.gguf", "task-2"), ("beta.gguf", "task-3")],
        )

    def test_child_command_preserves_settings_and_writes_into_batch_root(self):
        args = launcher.build_parser().parse_args([
            "--all", "--mode", "normal", "--prompt-file", "/prompts/five.md",
            "--no-timeout", "--loop-action", "stop", "--context", "16384",
            "--threads", "4", "--gpu-layers", "0", "--max-tokens", "8192",
            "--temperature", "0", "--seed", "42", "--reasoning", "off",
        ])
        command = launcher.build_batch_child_command(
            args, Path("/models/alpha.gguf"), {"id": "pocket-courier"}, Path("/runs/batch"),
        )
        self.assertIn("--model", command)
        self.assertIn("/models/alpha.gguf", command)
        self.assertIn("--task", command)
        self.assertIn("pocket-courier", command)
        self.assertIn("--run-root", command)
        self.assertIn("/runs/batch", command)
        self.assertIn("--no-timeout", command)
        self.assertIn("--yes", command)
        self.assertEqual(command[command.index("--context") + 1], "16384")


if __name__ == "__main__":
    unittest.main()
