"""
Guards the §2.10 naming cleanup: the typo'd module names are gone, the renamed
modules are importable, and the connectors package no longer contains a module
shadowing the stdlib `csv` name.
"""
import importlib
import importlib.util
import unittest


class TestRenamedModules(unittest.TestCase):
    def test_sqlite_connector_module_importable(self):
        module = importlib.import_module("source.bootstrap.connectors.sqlite_connector")
        self.assertTrue(hasattr(module, "SQLiteConnector"))

    def test_csv_connector_module_importable(self):
        module = importlib.import_module("source.bootstrap.connectors.csv_connector")
        self.assertTrue(hasattr(module, "CSVLoader"))

    def test_inference_engine_module_importable(self):
        module = importlib.import_module("source.core.inference_engine.inference_engine")
        self.assertTrue(hasattr(module, "InferenceEngine"))

    def test_metadata_repository_module_importable(self):
        module = importlib.import_module("source.helpers.metadata_repository")
        self.assertTrue(hasattr(module, "MetadataRepository"))

    def test_old_typo_module_names_are_gone(self):
        for old_name in (
            "source.bootstrap.connectors.sqllite",
            "source.core.inference_engine.inferance_engine",
            "source.helpers.persistance",
            # replaced by source.helpers.metadata_repository in the §3.4 split
            "source.helpers.persistence",
        ):
            self.assertIsNone(
                importlib.util.find_spec(old_name),
                f"typo'd module '{old_name}' should no longer exist",
            )

    def test_stdlib_csv_is_not_shadowed(self):
        # importing the connectors package must not hijack the stdlib csv module
        importlib.import_module("source.bootstrap.connectors")
        import csv
        self.assertTrue(hasattr(csv, "reader"))
        self.assertNotIn("source", (csv.__file__ or ""))


if __name__ == "__main__":
    unittest.main()
