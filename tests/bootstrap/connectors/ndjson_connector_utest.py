import json
import os
import shutil
import tempfile
import unittest

import polars as pl

from source.bootstrap.connectors.conn_factory import connectorFactory
from source.bootstrap.connectors.ndjson_connector import NDJSONLoader
from source.helpers.errors import NDJSONReadError
from source.helpers.filemanager import fileManager


def make_data():
    return pl.DataFrame({"id": [1, 2, 3], "name": ["ada", "grace", None]})


class TestNDJSONLoader(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.path = os.path.join(self.tmpdir, "data.ndjson")
        make_data().write_ndjson(self.path)

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_load_returns_a_lazyframe(self):
        self.assertIsInstance(NDJSONLoader(self.path).load({}), pl.LazyFrame)

    def test_round_trip(self):
        loaded = NDJSONLoader(self.path).load({}).collect()
        self.assertTrue(loaded.equals(make_data()))

    def test_missing_file_raises_ndjson_read_error(self):
        with self.assertRaises(NDJSONReadError) as cm:
            NDJSONLoader(os.path.join(self.tmpdir, "missing.ndjson")).load({})
        self.assertEqual(cm.exception.error_code, "E026")

    def test_factory_dispatches_ndjson_and_jsonl(self):
        for type_name in ("ndjson", "jsonl", "NDJSON"):
            connector = connectorFactory.get_connector(type_name, {"file_path": self.path})
            self.assertIsInstance(connector, NDJSONLoader, type_name)


class TestConfigValidationForNewTypes(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def write_config(self, config):
        path = os.path.join(self.tmpdir, "config.json")
        with open(path, "w") as f:
            json.dump(config, f)
        return path

    def test_parquet_config_is_accepted(self):
        config = fileManager.validateJsonFile(self.write_config(
            {"type": "parquet", "file_path": "data.parquet"}))
        self.assertEqual(config["type"], "parquet")

    def test_jsonl_alias_normalizes_to_ndjson(self):
        config = fileManager.validateJsonFile(self.write_config(
            {"type": "jsonl", "file_path": "data.jsonl"}))
        self.assertEqual(config["type"], "ndjson")

    def test_parquet_without_file_path_is_rejected(self):
        from source.helpers.errors import ConfigLoadError
        with self.assertRaises(ConfigLoadError) as cm:
            fileManager.validateJsonFile(self.write_config({"type": "parquet"}))
        self.assertIn("file_path", str(cm.exception))

    def test_ndjson_without_file_path_is_rejected(self):
        from source.helpers.errors import ConfigLoadError
        with self.assertRaises(ConfigLoadError):
            fileManager.validateJsonFile(self.write_config({"type": "ndjson"}))


if __name__ == "__main__":
    unittest.main()
