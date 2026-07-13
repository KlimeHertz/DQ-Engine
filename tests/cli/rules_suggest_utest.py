import os
import shutil
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import polars as pl
import yaml

from source.core.pipeline import AuditPipeline
from source.core.validation_engine.rules import parseRules


def make_messy_data():
    # engineered to trigger several suggestion sources: nulls (not_null),
    # outliers (range), castable strings (type_castable), emails (regex)
    return pl.DataFrame({
        "age": [25.0, 30.0, None, None, 28.0, 27.0, 26.0, 29.0, 31.0, 9000.0] * 3,
        "count_str": [str(i) for i in range(30)],
        "email": [f"user{i}@example.com" for i in range(30)],
    })


class SuggestTestCase(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.ctx = SimpleNamespace(
            runId="run-suggest", clientName="client", projectName="proj",
            workingDir=self.tmpdir, inputDir=self.tmpdir, outputDir=self.tmpdir,
            rulesConfig=os.path.join(self.tmpdir, "rules.yaml"),
        )
        self.input_config = {"type": "csv", "file_path": os.path.join(self.tmpdir, "data.csv")}
        self.factory_patcher = patch("source.core.pipeline.pipeline.connectorFactory")
        mock_factory = self.factory_patcher.start()
        mock_factory.get_connector.return_value.load.return_value = make_messy_data()
        self.pipeline = AuditPipeline(repository=MagicMock())

    def tearDown(self):
        self.factory_patcher.stop()
        shutil.rmtree(self.tmpdir, ignore_errors=True)


class TestSuggestRules(SuggestTestCase):
    def test_produces_suggestions(self):
        suggestions = self.pipeline.suggestRules(self.ctx, self.input_config)
        self.assertGreater(len(suggestions), 0)
        names = {s["rule_name"] for s in suggestions}
        self.assertIn("not_null", names)

    def test_keystone_every_suggestion_round_trips_through_parse_rules(self):
        suggestions = self.pipeline.suggestRules(self.ctx, self.input_config)
        parsed = parseRules(suggestions, source="suggested")
        self.assertEqual(len(parsed), len(suggestions))

    def test_range_suggestions_carry_bounds(self):
        suggestions = self.pipeline.suggestRules(self.ctx, self.input_config)
        for suggestion in suggestions:
            if suggestion["rule_name"] == "range":
                self.assertIn("min_value", suggestion)
                self.assertIn("max_value", suggestion)

    def test_no_duplicate_rule_column_pairs(self):
        suggestions = self.pipeline.suggestRules(self.ctx, self.input_config)
        keys = [(s["rule_name"], s.get("column_id")) for s in suggestions]
        self.assertEqual(len(keys), len(set(keys)))


class TestSuggestCommand(SuggestTestCase):
    def render(self, suggestions):
        from source.cli.commands.rules_cmd import renderSuggestedRules
        return renderSuggestedRules(suggestions, self.ctx)

    def test_rendered_yaml_loads_and_round_trips(self):
        suggestions = self.pipeline.suggestRules(self.ctx, self.input_config)
        text = self.render(suggestions)
        loaded = yaml.safe_load(text)
        parsed = parseRules(loaded["rules"], source="rendered")
        self.assertEqual(len(parsed), len(suggestions))

    def test_header_carries_attribution_and_review_notice(self):
        text = self.render([])
        self.assertIn("REVIEW BEFORE USE", text)
        self.assertIn("client", text)

    def test_suggest_then_audit_end_to_end(self):
        # the emitted file is directly usable as the context's rules config
        suggestions = self.pipeline.suggestRules(self.ctx, self.input_config)
        with open(self.ctx.rulesConfig, "w", encoding="utf-8") as f:
            f.write(self.render(suggestions))
        result = self.pipeline.run(self.ctx, self.input_config)
        self.assertEqual(len(result.score.rule_scores), len(suggestions))

    def test_cli_command_is_registered(self):
        import source.cli.commands  # noqa: F401
        from source.cli.app import app
        registered = {group.name for group in app.registered_groups}
        self.assertIn("rules", registered)


if __name__ == "__main__":
    unittest.main()
