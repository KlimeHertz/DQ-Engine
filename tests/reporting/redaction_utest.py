import json
import os
import shutil
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import polars as pl
import yaml

from source.core.pipeline import AuditPipeline
from source.reporting.redaction import REDACTED, redactConstraints, redactProfile

SENTINEL = "SENTINEL@example.com"


def make_data():
    # the sentinel sorts first, so it IS the email column's min — exactly the
    # leak --redact exists to prevent
    return pl.DataFrame({
        "email": [SENTINEL, "zz@example.com", "mm@example.com"],
        "amount": [1.5, 2.5, 3.5],
    })


class RedactionPipelineCase(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        rules_file = os.path.join(self.tmpdir, "rules.yaml")
        with open(rules_file, "w") as f:
            yaml.dump({"rules": [
                {"rule_name": "not_null", "column_id": "email", "threshold": 0.5},
            ]}, f)
        self.ctx = SimpleNamespace(
            runId="run-redact", clientName="client", projectName="proj",
            workingDir=self.tmpdir, inputDir=self.tmpdir, outputDir=self.tmpdir,
            rulesConfig=rules_file,
        )
        self.input_config = {"type": "csv", "file_path": os.path.join(self.tmpdir, "d.csv")}
        self.factory_patcher = patch("source.core.pipeline.pipeline.connectorFactory")
        self.factory_patcher.start().get_connector.return_value.load.return_value = make_data()
        self.pipeline = AuditPipeline(repository=MagicMock())

    def tearDown(self):
        self.factory_patcher.stop()
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def read(self, path):
        with open(path, encoding="utf-8") as f:
            return f.read()


class TestRedactedOutputs(RedactionPipelineCase):
    def test_unredacted_report_contains_the_sentinel(self):
        result = self.pipeline.run(self.ctx, self.input_config)
        self.assertIn(SENTINEL, self.read(result.report_path))

    def test_redacted_html_and_json_contain_no_sentinel(self):
        result = self.pipeline.run(self.ctx, self.input_config, redact=True)
        html = self.read(result.report_path)
        raw_json = self.read(result.json_report_path)
        self.assertNotIn(SENTINEL, html)
        self.assertNotIn(SENTINEL, raw_json)
        self.assertIn(REDACTED, html)
        self.assertIn("Values redacted", html)

    def test_json_carries_the_redacted_flag(self):
        result = self.pipeline.run(self.ctx, self.input_config, redact=True)
        payload = json.loads(self.read(result.json_report_path))
        self.assertTrue(payload["redacted"])

    def test_scoring_is_identical_under_both_flags(self):
        plain = self.pipeline.run(self.ctx, self.input_config)
        self.ctx.runId = "run-redact-2"
        redacted = self.pipeline.run(self.ctx, self.input_config, redact=True)
        self.assertEqual(plain.score.overall_score, redacted.score.overall_score)
        self.assertEqual(plain.score.grade, redacted.score.grade)

    def test_aggregates_survive_redaction(self):
        result = self.pipeline.run(self.ctx, self.input_config, redact=True)
        email = result.profile.columns["email"]
        self.assertEqual(email.min, REDACTED)
        self.assertNotEqual(email.count, REDACTED)
        self.assertNotEqual(email.null_percentage, REDACTED)

    def test_profiling_flow_supports_redaction(self):
        result = self.pipeline.profile(self.ctx, self.input_config, redact=True)
        html = self.read(result.report_path)
        self.assertNotIn(SENTINEL, html)
        self.assertIn("Values redacted", html)


class TestRedactionHelpers(unittest.TestCase):
    def test_constraints_value_bounds_are_redacted_but_lengths_stay(self):
        constraints = {"col": ["NOT NULL", {"min_value": "secret"}, {"max_length": 12}]}
        redacted = redactConstraints(constraints)
        self.assertEqual(redacted["col"][1], {"min_value": REDACTED})
        self.assertEqual(redacted["col"][2], {"max_length": 12})
        # the original is untouched
        self.assertEqual(constraints["col"][1], {"min_value": "secret"})

    def test_profile_redaction_copies_instead_of_mutating(self):
        from source.core.profiling_engine import profilingEngine
        profile = profilingEngine().profileData(make_data())
        redacted = redactProfile(profile)
        self.assertEqual(redacted.columns["email"].min, REDACTED)
        self.assertEqual(profile.columns["email"].min, SENTINEL)


if __name__ == "__main__":
    unittest.main()
