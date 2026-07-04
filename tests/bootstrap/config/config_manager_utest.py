import os
import shutil
import tempfile
import unittest
from types import SimpleNamespace

import yaml

from source.helpers.errors import ConfigLoadError
from source.bootstrap.config.config_manager import config_manager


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

    def test_returns_rules_section(self):
        rules = [{"name": "rule1"}, {"name": "rule2"}]
        rules_file = make_rules_file(self.tmpdir, {"rules": rules})
        manager = config_manager(SimpleNamespace(rulesConfig=rules_file))

        result = manager.loadRulesConfig()

        self.assertEqual(result, rules)

    def test_caches_result_on_instance(self):
        rules = [{"name": "rule1"}]
        rules_file = make_rules_file(self.tmpdir, {"rules": rules})
        manager = config_manager(SimpleNamespace(rulesConfig=rules_file))

        manager.loadRulesConfig()

        self.assertEqual(manager._config, {"rules": rules})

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


if __name__ == "__main__":
    unittest.main()
