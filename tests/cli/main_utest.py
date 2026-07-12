import os
import subprocess
import sys
import unittest


class TestCliEntryPoint(unittest.TestCase):
    """
    Regression tests for the real CLI entry point. The suite mostly imports
    command modules directly, which registers them as a side effect — these
    tests run `python -m source.cli.main` the way a user does, so a broken
    side-effect import in main.py (the commands would silently vanish) fails
    loudly here.
    """

    @classmethod
    def setUpClass(cls):
        env = dict(os.environ)
        # keep the smoke run away from any real per-user metadata DB
        env.setdefault("DQ_ENGINE_DB", os.devnull)
        cls.completed = subprocess.run(
            [sys.executable, "-m", "source.cli.main", "--help"],
            capture_output=True, text=True, timeout=60, env=env,
        )

    def test_help_exits_zero(self):
        self.assertEqual(self.completed.returncode, 0, self.completed.stderr)

    def test_all_commands_are_registered(self):
        for command in ("audit", "history", "init", "profile"):
            self.assertIn(command, self.completed.stdout)


if __name__ == "__main__":
    unittest.main()
