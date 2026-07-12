"""
Keeps the files in examples/ from rotting: they must stay loadable by the same
code paths the CLI uses, and the README's rule catalogue must cover every rule
the engine actually ships.
"""
import os
import unittest

import yaml

from source.core.validation_engine.rules import RULE_SPECS, parseRules
from source.helpers.filemanager import fileManager

EXAMPLES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")


class TestExampleInputConfigs(unittest.TestCase):
    def test_csv_config_is_accepted(self):
        config = fileManager.validateJsonFile(os.path.join(EXAMPLES_DIR, "config.csv.json"))
        self.assertEqual(config["type"], "csv")
        self.assertIn("file_path", config)

    def test_sqlite_config_is_accepted(self):
        config = fileManager.validateJsonFile(os.path.join(EXAMPLES_DIR, "config.sqlite.json"))
        self.assertEqual(config["type"], "sqlite")
        self.assertIn("connection_uri", config)
        self.assertIn("query", config)

    def test_parquet_config_is_accepted(self):
        config = fileManager.validateJsonFile(os.path.join(EXAMPLES_DIR, "config.parquet.json"))
        self.assertEqual(config["type"], "parquet")
        self.assertIn("file_path", config)

    def test_ndjson_config_is_accepted(self):
        config = fileManager.validateJsonFile(os.path.join(EXAMPLES_DIR, "config.ndjson.json"))
        self.assertEqual(config["type"], "ndjson")
        self.assertIn("file_path", config)


class TestExampleRules(unittest.TestCase):
    def load_rules(self):
        with open(os.path.join(EXAMPLES_DIR, "rules.yaml"), encoding="utf-8") as f:
            return yaml.safe_load(f)["rules"]

    def test_rules_parse_cleanly(self):
        rules = parseRules(self.load_rules(), source="examples/rules.yaml")
        self.assertGreater(len(rules), 0)

    def test_every_example_rule_is_in_the_catalogue(self):
        for raw in self.load_rules():
            self.assertIn(raw["rule_name"], RULE_SPECS)


class TestReadmeCatalogue(unittest.TestCase):
    def test_readme_names_every_rule(self):
        with open(os.path.join(EXAMPLES_DIR, "README.md"), encoding="utf-8") as f:
            readme = f.read()
        for name in RULE_SPECS:
            self.assertIn(f"`{name}`", readme, f"rule '{name}' missing from examples/README.md")


if __name__ == "__main__":
    unittest.main()
