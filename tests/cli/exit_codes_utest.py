import json
import os
import shutil
import tempfile
import unittest
from unittest.mock import patch

import polars as pl
import yaml
from typer.testing import CliRunner

import source.cli.commands  # noqa: F401 — registers the commands on the app
import source.logger
from source.cli.app import app
from source.helpers.metadata_repository import MetadataRepository


class ExitCodeTestCase(unittest.TestCase):
    """
    End-to-end exit-code contract of the CLI, exercised through the real app
    with a temp metadata DB and a real context on disk:
      0 — success (gate passed or absent)
      1 — engine/runtime error
      2 — configuration / usage error
      3 — quality gate failed
    """

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.tmpdir, "meta.db")
        self.env_patcher = patch.dict(os.environ, {"DQ_ENGINE_DB": self.db_path})
        self.env_patcher.start()

        self.input_dir = os.path.join(self.tmpdir, "input")
        self.output_dir = os.path.join(self.tmpdir, "output")
        self.rules_file = os.path.join(self.tmpdir, "rules.yaml")
        with open(self.rules_file, "w") as f:
            yaml.dump({"rules": [
                {"rule_name": "not_null", "column_id": "age", "threshold": 0.99},
            ]}, f)

        self.runner = CliRunner()
        result = self.runner.invoke(app, [
            "init",
            "--clientname", "acme", "--projectname", "demo",
            "--workingdir", os.path.join(self.tmpdir, "work"),
            "--inputdir", self.input_dir,
            "--outputdir", self.output_dir,
            "--rulesconfig", self.rules_file,
            "--environmentconfig", os.path.join(self.tmpdir, "env.json"),
            "--no-encrypt",
        ])
        assert result.exit_code == 0, result.output

        # one row is null → not_null(threshold .99) fails → score well below 100
        data_path = os.path.join(self.input_dir, "data.csv")
        pl.DataFrame({"age": [25, 30, None, 45]}).write_csv(data_path)
        self.config_path = os.path.join(self.input_dir, "config.json")
        with open(self.config_path, "w") as f:
            json.dump({"type": "csv", "file_path": data_path}, f)

    def tearDown(self):
        self.env_patcher.stop()
        source.logger.reset()
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def audit(self, *extra):
        return self.runner.invoke(app, ["audit", "acme", "--project", "demo", *extra])


class TestSuccessExitCode(ExitCodeTestCase):
    def test_audit_without_gate_exits_0(self):
        result = self.audit()
        self.assertEqual(result.exit_code, 0, result.output)

    def test_audit_with_passing_gate_exits_0(self):
        result = self.audit("--fail-under", "1")
        self.assertEqual(result.exit_code, 0, result.output)


class TestGateFailure(ExitCodeTestCase):
    def test_failing_gate_exits_3(self):
        result = self.audit("--fail-under", "100")
        self.assertEqual(result.exit_code, 3, result.output)

    def test_failing_gate_message_names_score_and_gate(self):
        result = self.audit("--fail-under", "100")
        self.assertIn("Quality gate failed", result.output)
        self.assertIn("100", result.output)

    def test_reports_are_still_written_when_gate_fails(self):
        self.audit("--fail-under", "100")
        written = os.listdir(self.output_dir)
        self.assertTrue(any(f.startswith("data_quality_report_") and f.endswith(".html") for f in written))
        self.assertTrue(any(f.startswith("data_quality_report_") and f.endswith(".json") for f in written))

    def test_gated_run_is_recorded_as_success_in_history(self):
        self.audit("--fail-under", "100")
        history = MetadataRepository(self.db_path).getProcessedFilesHistory("acme")
        statuses = [entry["status"] for run in history for entry in run["files"]]
        self.assertIn("SUCCESS", statuses)
        self.assertNotIn("FAILURE", statuses)


class TestConfigErrorExitCode(ExitCodeTestCase):
    def test_missing_config_file_exits_2(self):
        result = self.audit("--config-file", "does_not_exist.json")
        self.assertEqual(result.exit_code, 2, result.output)

    def test_unknown_context_exits_2(self):
        result = self.runner.invoke(app, ["audit", "nobody", "--project", "demo"])
        self.assertEqual(result.exit_code, 2, result.output)

    def test_unknown_flag_exits_2(self):
        result = self.audit("--no-such-flag")
        self.assertEqual(result.exit_code, 2, result.output)


class TestEngineErrorExitCode(ExitCodeTestCase):
    def test_unreadable_data_file_exits_1(self):
        with open(self.config_path, "w") as f:
            json.dump({"type": "csv", "file_path": os.path.join(self.input_dir, "missing.csv")}, f)
        result = self.audit()
        self.assertEqual(result.exit_code, 1, result.output)


if __name__ == "__main__":
    unittest.main()
