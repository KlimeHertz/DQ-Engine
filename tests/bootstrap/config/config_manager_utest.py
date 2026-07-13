import os
import shutil
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import yaml

from source.bootstrap.config.config_manager import config_manager, contextLoader
from source.helpers.errors import ConfigLoadError, ContextLoadError, ContextNotFoundError


def make_rules_file(directory: str, content: dict = None) -> str:
    path = os.path.join(directory, "rules.yaml")
    with open(path, "w") as f:
        yaml.dump(content if content is not None else {"rules": []}, f)
    return path


class TestLoadRulesConfig(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_returns_parsed_rules(self):
        rules = [
            {"rule_name": "not_null", "column_id": "a", "threshold": 0.9},
            {"rule_name": "unique", "column_id": "b", "threshold": 1.0},
        ]
        rules_file = make_rules_file(self.tmpdir, {"rules": rules})
        manager = config_manager(SimpleNamespace(rulesConfig=rules_file))

        result = manager.loadRulesConfig()

        self.assertEqual([rule.name for rule in result], ["not_null", "unique"])
        self.assertEqual(result[0].params, {"column_id": "a", "threshold": 0.9})
        self.assertEqual(result[0].rule_id, "not_null#0")
        self.assertEqual(result[0].dimension, "completeness")
        self.assertEqual(result[0].column_id, "a")

    def test_caches_result_on_instance(self):
        rules = [{"rule_name": "not_null", "column_id": "a", "threshold": 0.9}]
        rules_file = make_rules_file(self.tmpdir, {"rules": rules})
        manager = config_manager(SimpleNamespace(rulesConfig=rules_file))

        manager.loadRulesConfig()

        self.assertEqual(manager._config, {"rules": rules})

    def test_invalid_rule_fails_at_load_time(self):
        # §1.6/§3.3: a bad rule fails when the config is loaded, not mid-audit
        rules = [{"rule_name": "not_null", "column_id": "a"}]  # missing threshold
        rules_file = make_rules_file(self.tmpdir, {"rules": rules})
        manager = config_manager(SimpleNamespace(rulesConfig=rules_file))

        with self.assertRaises(ConfigLoadError) as cm:
            manager.loadRulesConfig()

        self.assertIn("threshold", str(cm.exception))
        self.assertIn(rules_file, str(cm.exception))

    def test_unimplemented_rule_fails_at_load_time(self):
        rules = [{"rule_name": "cross_table_consistency", "table_name": "t",
                  "column_id": "a", "threshold": 0.9, "consistency_rule": "a >= 0"}]
        rules_file = make_rules_file(self.tmpdir, {"rules": rules})
        manager = config_manager(SimpleNamespace(rulesConfig=rules_file))

        with self.assertRaises(ConfigLoadError) as cm:
            manager.loadRulesConfig()

        self.assertIn("not implemented", str(cm.exception))

    def test_missing_rules_section_returns_empty_list(self):
        rules_file = make_rules_file(self.tmpdir, {"other_key": "value"})
        manager = config_manager(SimpleNamespace(rulesConfig=rules_file))

        result = manager.loadRulesConfig()

        self.assertEqual(result, [])

    def test_empty_file_returns_empty_list(self):
        path = os.path.join(self.tmpdir, "empty.yaml")
        with open(path, "w") as f:
            f.write("")
        manager = config_manager(SimpleNamespace(rulesConfig=path))

        result = manager.loadRulesConfig()

        self.assertEqual(result, [])

    def test_missing_file_raises(self):
        manager = config_manager(SimpleNamespace(rulesConfig="/nonexistent/rules.yaml"))

        with self.assertRaises(ConfigLoadError) as cm:
            manager.loadRulesConfig()

        self.assertEqual(cm.exception.error_code, "E033")

    def test_malformed_yaml_raises(self):
        path = os.path.join(self.tmpdir, "bad.yaml")
        with open(path, "w") as f:
            f.write(":\n  bad: yaml: [\n  - invalid")
        manager = config_manager(SimpleNamespace(rulesConfig=path))

        with self.assertRaises(ConfigLoadError) as cm:
            manager.loadRulesConfig()

        self.assertEqual(cm.exception.error_code, "E033")


def _ctx_row(project_name="proj", run_id="run-1"):
    return {
        "project_name": project_name, "working_dir": "/wd", "input_dir": "/wd/in",
        "output_dir": "/wd/out", "rules_config": "/wd/rules.yaml", "run_id": run_id,
    }


class TestContextLoader(unittest.TestCase):
    @patch("source.bootstrap.config.config_manager.MetadataRepository")
    def test_builds_indexed_contexts_from_rows(self, mock_cls):
        mock_cls.return_value.loadContexts.return_value = [
            _ctx_row("alpha", "run-1"),
            _ctx_row("beta", "run-2"),
        ]
        ctxs = contextLoader.loadContext("client")
        self.assertEqual(set(ctxs.keys()), {0, 1})
        self.assertEqual(ctxs[0].projectName, "alpha")
        self.assertEqual(ctxs[1].projectName, "beta")
        self.assertEqual(ctxs[1].runId, "run-2")

    @patch("source.bootstrap.config.config_manager.MetadataRepository")
    def test_loaded_contexts_do_not_touch_filesystem(self, mock_cls):
        mock_cls.return_value.loadContexts.return_value = [_ctx_row()]
        ctx = contextLoader.loadContext("client")[0]
        self.assertEqual(ctx.workingDir, "/wd")
        self.assertEqual(ctx.inputDir, "/wd/in")
        self.assertEqual(ctx.outputDir, "/wd/out")
        self.assertEqual(ctx.rulesConfig, "/wd/rules.yaml")

    @patch("source.bootstrap.config.config_manager.MetadataRepository")
    def test_no_rows_raises_context_not_found(self, mock_cls):
        mock_cls.return_value.loadContexts.return_value = []
        with self.assertRaises(ContextNotFoundError):
            contextLoader.loadContext("nobody")

    @patch("source.bootstrap.config.config_manager.MetadataRepository")
    def test_generic_failure_raises_context_load_error(self, mock_cls):
        mock_cls.return_value.loadContexts.side_effect = Exception("boom")
        with self.assertRaises(ContextLoadError):
            contextLoader.loadContext("client")


if __name__ == "__main__":
    unittest.main()
