import json
import os
import shutil
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import polars as pl
import yaml

from source.core.pipeline import AuditPipeline
from source.helpers.metadata_repository import MetadataRepository


class TrendTestCase(unittest.TestCase):
    """Two sequential audits over a REAL repository (temp SQLite) — the
    second one must carry the correct vs-previous comparison."""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        rules_file = os.path.join(self.tmpdir, "rules.yaml")
        with open(rules_file, "w") as f:
            yaml.dump({"rules": [
                {"rule_name": "not_null", "column_id": "age", "threshold": 0.5},
            ]}, f)
        self.rules_file = rules_file
        self.repo = MetadataRepository(db_path=os.path.join(self.tmpdir, "meta.db"))
        self.pipeline = AuditPipeline(repository=self.repo)
        self.factory_patcher = patch("source.core.pipeline.pipeline.connectorFactory")
        self.mock_factory = self.factory_patcher.start()

    def tearDown(self):
        self.factory_patcher.stop()
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def ctx(self, run_id):
        return SimpleNamespace(
            runId=run_id, clientName="client", projectName="proj",
            workingDir=self.tmpdir, inputDir=self.tmpdir, outputDir=self.tmpdir,
            rulesConfig=self.rules_file,
        )

    def audit(self, run_id, data):
        self.mock_factory.get_connector.return_value.load.return_value = data
        return self.pipeline.run(self.ctx(run_id),
                                 {"type": "csv", "file_path": os.path.join(self.tmpdir, "d.csv")})


class TestScoreDeltas(TrendTestCase):
    def test_first_run_has_no_comparison(self):
        result = self.audit("run-1", pl.DataFrame({"age": [1, 2, 3]}))
        self.assertIsNone(result.previous_run_id)
        self.assertIsNone(result.score_delta)

    def test_second_run_carries_the_delta(self):
        first = self.audit("run-1", pl.DataFrame({"age": [1, 2, 3]}))
        second = self.audit("run-2", pl.DataFrame({"age": [1, None, None, None]}))
        self.assertEqual(second.previous_run_id, "run-1")
        self.assertAlmostEqual(second.previous_overall_score, first.score.overall_score)
        self.assertAlmostEqual(
            second.score_delta, second.score.overall_score - first.score.overall_score)
        self.assertLess(second.score_delta, 0)

    def test_second_report_renders_the_comparison_strip(self):
        self.audit("run-1", pl.DataFrame({"age": [1, 2, 3]}))
        second = self.audit("run-2", pl.DataFrame({"age": [1, None, None, None]}))
        with open(second.report_path, encoding="utf-8") as f:
            html = f.read()
        self.assertIn("vs previous run", html)
        self.assertIn("run-1", html)

    def test_first_report_renders_without_the_strip(self):
        result = self.audit("run-1", pl.DataFrame({"age": [1, 2, 3]}))
        with open(result.report_path, encoding="utf-8") as f:
            html = f.read()
        self.assertNotIn("vs previous run", html)

    def test_json_results_carry_the_comparison(self):
        self.audit("run-1", pl.DataFrame({"age": [1, 2, 3]}))
        second = self.audit("run-2", pl.DataFrame({"age": [1, None, None, None]}))
        with open(second.json_report_path, encoding="utf-8") as f:
            payload = json.load(f)
        self.assertEqual(payload["previous_run_id"], "run-1")
        self.assertAlmostEqual(payload["score_delta"], second.score_delta)

    def test_comparison_skips_other_projects(self):
        self.audit("run-1", pl.DataFrame({"age": [1, 2, 3]}))
        other_ctx = self.ctx("run-other")
        other_ctx.projectName = "other"
        self.mock_factory.get_connector.return_value.load.return_value = pl.DataFrame({"age": [1]})
        self.pipeline.run(other_ctx, {"type": "csv", "file_path": "x.csv"})
        second = self.audit("run-2", pl.DataFrame({"age": [1, 2]}))
        self.assertEqual(second.previous_run_id, "run-1")


class TestTrendCommandOutput(TrendTestCase):
    def test_trend_lists_runs_chronologically_with_deltas(self):
        from typer.testing import CliRunner

        import source.cli.commands  # noqa: F401
        from source.cli.app import app

        self.audit("run-1", pl.DataFrame({"age": [1, 2, 3]}))
        self.audit("run-2", pl.DataFrame({"age": [1, None, None, None]}))
        with patch.dict(os.environ, {"DQ_ENGINE_DB": self.repo.db_path}):
            result = CliRunner().invoke(app, ["history", "--clientname", "client", "--trend"])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("proj", result.output)
        first = result.output.find("run-1")
        second = result.output.find("run-2")
        self.assertTrue(0 <= first < second, result.output)
        self.assertIn("-", result.output)   # the negative delta

    def test_trend_with_no_scores_says_so(self):
        from typer.testing import CliRunner

        import source.cli.commands  # noqa: F401
        from source.cli.app import app

        with patch.dict(os.environ, {"DQ_ENGINE_DB": self.repo.db_path}):
            result = CliRunner().invoke(app, ["history", "--clientname", "nobody", "--trend"])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("No recorded scores", result.output)


if __name__ == "__main__":
    unittest.main()
