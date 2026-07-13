import datetime
import json
import os
import shutil
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import polars as pl
import yaml

from source.core.pipeline import AuditPipeline, AuditResult, ProfileResult
from source.helpers.errors import ConfigLoadError, CSVReadError


def make_data():
    return pl.DataFrame({
        "age": [25, 30, None, 45],
        "name": ["ada", "grace", "linus", None],
    })


class PipelineTestCase(unittest.TestCase):
    """Base: a real context directory, a stub connector and a mock repository."""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        rules_file = os.path.join(self.tmpdir, "rules.yaml")
        with open(rules_file, "w") as f:
            yaml.dump({"rules": [
                {"rule_name": "not_null", "column_id": "age", "threshold": 0.5},
                {"rule_name": "unique", "column_id": "name", "threshold": 0.5},
            ]}, f)

        self.ctx = SimpleNamespace(
            runId="run-1",
            clientName="client",
            projectName="proj",
            workingDir=self.tmpdir,
            inputDir=self.tmpdir,
            outputDir=self.tmpdir,
            rulesConfig=rules_file,
        )
        self.input_config = {"type": "csv", "file_path": os.path.join(self.tmpdir, "data.csv")}

        self.factory_patcher = patch("source.core.pipeline.pipeline.connectorFactory")
        self.mock_factory = self.factory_patcher.start()
        self.mock_factory.get_connector.return_value.load.return_value = make_data()

        self.repository = MagicMock()
        self.pipeline = AuditPipeline(repository=self.repository)

    def tearDown(self):
        self.factory_patcher.stop()
        shutil.rmtree(self.tmpdir, ignore_errors=True)


class TestAuditRun(PipelineTestCase):
    def test_returns_audit_result(self):
        result = self.pipeline.run(self.ctx, self.input_config)
        self.assertIsInstance(result, AuditResult)
        self.assertEqual(result.run_id, "run-1")
        self.assertEqual(result.dataset_name, "data.csv")
        self.assertEqual(result.row_count, 4)
        self.assertEqual(result.column_count, 2)
        self.assertGreaterEqual(result.duration_s, 0)

    def test_report_is_written_to_output_dir(self):
        result = self.pipeline.run(self.ctx, self.input_config)
        self.assertTrue(os.path.exists(result.report_path))
        self.assertEqual(os.path.dirname(result.report_path), self.tmpdir)
        self.assertIn("data_quality_report_run-1", os.path.basename(result.report_path))

    def test_score_and_recommendations_are_populated(self):
        result = self.pipeline.run(self.ctx, self.input_config)
        self.assertIsNotNone(result.score.overall_score)
        self.assertIsNotNone(result.recommendations)
        self.assertEqual(len(result.validation_results.expression_results), 2)

    def test_successful_run_is_recorded(self):
        self.pipeline.run(self.ctx, self.input_config)
        self.repository.logProcessedFile.assert_called_once()
        params = self.repository.logProcessedFile.call_args.args[0]
        self.assertEqual(params["run_id"], "run-1")
        self.assertEqual(params["client_name"], "client")
        self.assertEqual(params["file_name"], "data.csv")
        self.assertEqual(params["extension"], "csv")
        self.assertEqual(params["status"], "SUCCESS")
        self.assertIsNone(params["error_code"])
        self.assertEqual(params["rowCount"], 4)
        self.assertEqual(params["columnCount"], 2)
        self.assertGreaterEqual(params["execution_time_s"], 0)
        self.repository.logError.assert_not_called()

    def test_connector_failure_is_recorded_and_reraised(self):
        self.mock_factory.get_connector.return_value.load.side_effect = CSVReadError("bad file")
        with self.assertRaises(CSVReadError):
            self.pipeline.run(self.ctx, self.input_config)

        self.repository.logError.assert_called_once()
        error_params = self.repository.logError.call_args.args[0]
        self.assertEqual(error_params["run_id"], "run-1")
        self.assertEqual(error_params["error_code"], "E019")
        self.assertIn("bad file", error_params["error_msg"])

        self.repository.logProcessedFile.assert_called_once()
        file_params = self.repository.logProcessedFile.call_args.args[0]
        self.assertEqual(file_params["status"], "FAILURE")
        self.assertEqual(file_params["error_code"], "E019")
        self.assertIsNone(file_params["rowCount"])

    def test_broken_repository_does_not_mask_success(self):
        self.repository.logProcessedFile.side_effect = Exception("db unavailable")
        with self.assertLogs("dq_engine.pipeline", level="WARNING"):
            result = self.pipeline.run(self.ctx, self.input_config)
        self.assertIsInstance(result, AuditResult)
        self.assertTrue(os.path.exists(result.report_path))

    def test_broken_repository_does_not_mask_the_original_error(self):
        self.mock_factory.get_connector.return_value.load.side_effect = CSVReadError("bad file")
        self.repository.logError.side_effect = Exception("db unavailable")
        self.repository.logProcessedFile.side_effect = Exception("db unavailable")
        with self.assertLogs("dq_engine.pipeline", level="WARNING"), self.assertRaises(CSVReadError):
            self.pipeline.run(self.ctx, self.input_config)

    def test_missing_rules_file_fails_before_report(self):
        self.ctx.rulesConfig = os.path.join(self.tmpdir, "nonexistent.yaml")
        with self.assertRaises(ConfigLoadError):
            self.pipeline.run(self.ctx, self.input_config)
        self.assertFalse(os.path.exists(os.path.join(self.tmpdir, "data_quality_report_run-1.html")))

    def test_dataset_name_falls_back_to_project_for_non_file_sources(self):
        result = self.pipeline.run(self.ctx, {"type": "sqlite", "connection_uri": "sqlite://x", "query": "SELECT 1"})
        self.assertEqual(result.dataset_name, "proj")


class TestAuditJsonResults(PipelineTestCase):
    """The audit run writes a machine-readable JSON counterpart of the HTML report."""

    def test_json_results_file_is_written(self):
        result = self.pipeline.run(self.ctx, self.input_config)
        self.assertTrue(os.path.exists(result.json_report_path))
        self.assertEqual(os.path.basename(result.json_report_path), "data_quality_report_run-1.json")
        self.assertEqual(os.path.dirname(result.json_report_path), self.tmpdir)

    def test_json_results_carry_the_full_audit_result(self):
        result = self.pipeline.run(self.ctx, self.input_config)
        with open(result.json_report_path, encoding="utf-8") as f:
            payload = json.load(f)

        self.assertEqual(payload["schema_version"], 1)
        self.assertEqual(payload["run_id"], "run-1")
        self.assertEqual(payload["dataset_name"], "data.csv")
        self.assertEqual(payload["row_count"], 4)
        self.assertEqual(payload["column_count"], 2)
        # every stage's output is present and structured
        self.assertEqual(payload["score"]["overall_score"], result.score.overall_score)
        self.assertEqual(len(payload["validation_results"]["expression_results"]), 2)
        self.assertEqual(payload["validation_results"]["expression_results"][0]["rule_name"], "not_null")
        self.assertIn("age", payload["profile"]["columns"])
        self.assertIn("age", payload["inferred_schema"])
        self.assertIn("column_recommendations", payload["recommendations"])
        self.assertIn("age", payload["constraints"])
        # the path field is self-referential and stripped from the payload
        self.assertNotIn("json_report_path", payload)

    def test_json_results_serialize_non_native_types(self):
        # dates in a column's min/max must not break serialization
        self.mock_factory.get_connector.return_value.load.return_value = pl.DataFrame({
            "age": [25, 30, None, 45],
            "name": ["ada", "grace", "linus", None],
            "born": pl.Series([datetime.date(1990, 1, 1), datetime.date(1985, 6, 15),
                               datetime.date(2000, 12, 31), None]),
        })
        result = self.pipeline.run(self.ctx, self.input_config)
        with open(result.json_report_path, encoding="utf-8") as f:
            payload = json.load(f)
        self.assertIn("born", payload["profile"]["columns"])

    def test_failed_run_writes_no_json_results(self):
        self.mock_factory.get_connector.return_value.load.side_effect = CSVReadError("bad file")
        with self.assertRaises(CSVReadError):
            self.pipeline.run(self.ctx, self.input_config)
        self.assertFalse(os.path.exists(os.path.join(self.tmpdir, "data_quality_report_run-1.json")))


class TestInferenceWiring(PipelineTestCase):
    """
    Guards §3.2: the audit pipeline runs semantic-type and constraint
    inference, so the report's Semantic type column is populated and the
    result carries the inferred constraints.
    """

    def setUp(self):
        super().setUp()
        self.mock_factory.get_connector.return_value.load.return_value = pl.DataFrame({
            "email": ["ada@x.com", "grace@y.org", "linus@z.net", "alan@w.io"],
            "age": [25, 30, 35, 45],
        })
        with open(self.ctx.rulesConfig, "w") as f:
            yaml.dump({"rules": [
                {"rule_name": "not_null", "column_id": "email", "threshold": 0.5},
            ]}, f)

    def test_semantic_type_is_inferred(self):
        result = self.pipeline.run(self.ctx, self.input_config)
        self.assertEqual(result.inferred_schema["email"].semantic_type, "EMAIL")

    def test_constraints_are_populated(self):
        result = self.pipeline.run(self.ctx, self.input_config)
        self.assertIn("email", result.constraints)
        self.assertIn("age", result.constraints)
        self.assertTrue(result.constraints["email"])

    def test_semantic_type_reaches_the_report(self):
        result = self.pipeline.run(self.ctx, self.input_config)
        with open(result.report_path, encoding="utf-8") as f:
            html = f.read()
        self.assertIn("EMAIL", html)


class TestProfileRun(PipelineTestCase):
    def test_returns_profile_result(self):
        result = self.pipeline.profile(self.ctx, self.input_config)
        self.assertIsInstance(result, ProfileResult)
        self.assertEqual(result.run_id, "run-1")
        self.assertEqual(result.row_count, 4)
        self.assertEqual(result.column_count, 2)

    def test_profiling_report_is_written(self):
        result = self.pipeline.profile(self.ctx, self.input_config)
        self.assertTrue(os.path.exists(result.report_path))
        self.assertIn("data_profiling_report_run-1", os.path.basename(result.report_path))

    def test_profile_never_touches_rules_config(self):
        # profiling must not depend on the rules file at all
        self.ctx.rulesConfig = os.path.join(self.tmpdir, "nonexistent.yaml")
        result = self.pipeline.profile(self.ctx, self.input_config)
        self.assertIsInstance(result, ProfileResult)

    def test_successful_profile_is_recorded(self):
        self.pipeline.profile(self.ctx, self.input_config)
        self.repository.logProcessedFile.assert_called_once()
        params = self.repository.logProcessedFile.call_args.args[0]
        self.assertEqual(params["status"], "SUCCESS")

    def test_profile_failure_is_recorded_and_reraised(self):
        self.mock_factory.get_connector.return_value.load.side_effect = CSVReadError("bad file")
        with self.assertRaises(CSVReadError):
            self.pipeline.profile(self.ctx, self.input_config)
        self.repository.logError.assert_called_once()


class TestSampledProfiling(PipelineTestCase):
    """--sample-size: profiling runs on a systematic sample; validation and
    row counts still describe the full dataset."""

    def make_wide_data(self, rows=100):
        return pl.DataFrame({
            "age": list(range(rows)),
            "name": [f"user{i}" for i in range(rows)],
        })

    def test_profile_is_marked_sampled_with_full_row_count(self):
        self.mock_factory.get_connector.return_value.load.return_value = self.make_wide_data(100)
        result = self.pipeline.run(self.ctx, self.input_config, sample_size=10)
        self.assertTrue(result.profile.sampled)
        self.assertLessEqual(result.profile.sample_size, 10)
        self.assertEqual(result.profile.total_row_count, 100)
        # the audit-level row count is the real dataset size, not the sample
        self.assertEqual(result.row_count, 100)

    def test_validation_still_runs_on_full_data(self):
        self.mock_factory.get_connector.return_value.load.return_value = self.make_wide_data(100)
        result = self.pipeline.run(self.ctx, self.input_config, sample_size=10)
        # not_null on age over the FULL dataset: 100 valid rows, not 10
        outcome = result.validation_results.expression_results[0]
        self.assertEqual(outcome.valid_count + outcome.invalid_count, 100)

    def test_sample_size_at_least_row_count_is_a_no_op(self):
        self.mock_factory.get_connector.return_value.load.return_value = self.make_wide_data(20)
        result = self.pipeline.run(self.ctx, self.input_config, sample_size=50)
        self.assertFalse(result.profile.sampled)
        self.assertIsNone(result.profile.total_row_count)
        self.assertEqual(result.profile.row_count, 20)

    def test_no_sample_size_keeps_profile_unsampled(self):
        result = self.pipeline.run(self.ctx, self.input_config)
        self.assertFalse(result.profile.sampled)

    def test_profile_flow_supports_sampling(self):
        self.mock_factory.get_connector.return_value.load.return_value = self.make_wide_data(100)
        result = self.pipeline.profile(self.ctx, self.input_config, sample_size=10)
        self.assertTrue(result.profile.sampled)
        self.assertEqual(result.row_count, 100)

    def test_sampled_report_carries_the_banner(self):
        self.mock_factory.get_connector.return_value.load.return_value = self.make_wide_data(100)
        result = self.pipeline.run(self.ctx, self.input_config, sample_size=10)
        with open(result.report_path, encoding="utf-8") as f:
            html = f.read()
        self.assertIn("computed on a sample", html)

    def test_sampled_profiling_report_carries_the_banner(self):
        self.mock_factory.get_connector.return_value.load.return_value = self.make_wide_data(100)
        result = self.pipeline.profile(self.ctx, self.input_config, sample_size=10)
        with open(result.report_path, encoding="utf-8") as f:
            html = f.read()
        self.assertIn("computed on a sample", html)


class TestRunScoreRecording(PipelineTestCase):
    def test_successful_audit_records_its_score(self):
        result = self.pipeline.run(self.ctx, self.input_config)
        self.repository.logRunScore.assert_called_once()
        recorded = self.repository.logRunScore.call_args.args[0]
        self.assertEqual(recorded["run_id"], "run-1")
        self.assertEqual(recorded["project_name"], "proj")
        self.assertAlmostEqual(recorded["overall_score"], result.score.overall_score)
        self.assertIn("completeness", recorded["dimension_scores"])

    def test_failed_audit_records_no_score(self):
        self.mock_factory.get_connector.return_value.load.side_effect = CSVReadError("boom")
        with self.assertRaises(CSVReadError):
            self.pipeline.run(self.ctx, self.input_config)
        self.repository.logRunScore.assert_not_called()

    def test_broken_score_recording_never_masks_the_result(self):
        self.repository.logRunScore.side_effect = RuntimeError("db down")
        result = self.pipeline.run(self.ctx, self.input_config)
        self.assertIsNotNone(result.score)


class TestStageTimings(PipelineTestCase):
    STAGES = {"load", "profile", "infer", "validate", "score", "recommend", "report", "serialize"}

    def test_every_stage_is_timed(self):
        result = self.pipeline.run(self.ctx, self.input_config)
        self.assertEqual(set(result.stage_timings), self.STAGES)
        for stage, seconds in result.stage_timings.items():
            self.assertGreaterEqual(seconds, 0.0, stage)

    def test_stage_sum_does_not_exceed_total_duration(self):
        result = self.pipeline.run(self.ctx, self.input_config)
        self.assertLessEqual(sum(result.stage_timings.values()),
                             result.duration_s + 0.05)

    def test_timings_flow_into_the_json_results(self):
        import json as _json
        result = self.pipeline.run(self.ctx, self.input_config)
        with open(result.json_report_path, encoding="utf-8") as f:
            payload = _json.load(f)
        # serialization cannot time itself into its own output; every
        # earlier stage must be present
        self.assertLessEqual(self.STAGES - {"serialize"}, set(payload["stage_timings"]))

    def test_timings_are_recorded_in_run_scores(self):
        import json as _json
        self.pipeline.run(self.ctx, self.input_config)
        recorded = self.repository.logRunScore.call_args.args[0]
        timings = _json.loads(recorded["stage_timings"])
        self.assertEqual(set(timings), self.STAGES)

    def test_stage_lines_land_in_the_run_log(self):
        with self.assertLogs("dq_engine.pipeline", level="INFO") as captured:
            self.pipeline.run(self.ctx, self.input_config)
        stage_lines = [r.getMessage() for r in captured.records if r.getMessage().startswith("stage=")]
        self.assertGreaterEqual(len(stage_lines), 7)
        self.assertTrue(any("stage=validate" in line for line in stage_lines))


class TestValidationBackendSelection(PipelineTestCase):
    def test_duckdb_backend_runs_rate_rules_end_to_end(self):
        import pytest
        pytest.importorskip("duckdb")
        result = self.pipeline.run(self.ctx, self.input_config, backend="duckdb")
        self.assertEqual(len(result.validation_results.expression_results), 2)

    def test_duckdb_backend_rejects_unsupported_rules_via_the_guard(self):
        import pytest
        import yaml

        from source.helpers.errors import ValidationError
        pytest.importorskip("duckdb")
        with open(self.ctx.rulesConfig, "w") as f:
            yaml.dump({"rules": [
                {"rule_name": "type_check", "column_id": "age", "expected_type": "int64"},
            ]}, f)
        with self.assertRaises(ValidationError) as cm:
            self.pipeline.run(self.ctx, self.input_config, backend="duckdb")
        self.assertIn("type_check", str(cm.exception))

    def test_unknown_backend_fails_with_config_error(self):
        from source.helpers.errors import ValidatorBackendError
        with self.assertRaises(ValidatorBackendError):
            self.pipeline.run(self.ctx, self.input_config, backend="spark")


class TestLoadInputConfig(PipelineTestCase):
    def test_resolves_relative_name_against_input_dir(self):
        config_path = os.path.join(self.tmpdir, "config.json")
        with open(config_path, "w") as f:
            json.dump({"type": "csv", "file_path": "data.csv"}, f)
        config = AuditPipeline.loadInputConfig(self.ctx, "config.json")
        self.assertEqual(config["type"], "csv")

    def test_missing_config_raises(self):
        with self.assertRaises(ConfigLoadError):
            AuditPipeline.loadInputConfig(self.ctx, "nonexistent.json")


class TestPipelineDefaults(unittest.TestCase):
    def test_default_repository_is_created_when_not_injected(self):
        with patch("source.core.pipeline.pipeline.MetadataRepository") as mock_cls:
            AuditPipeline()
            mock_cls.assert_called_once()


if __name__ == "__main__":
    unittest.main()
