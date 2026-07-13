import os
import shutil
import tempfile
import unittest

import polars as pl

from source.bootstrap.connectors.conn_factory import connectorFactory
from source.bootstrap.connectors.parquet_connector import ParquetLoader
from source.helpers.errors import ParquetReadError


def make_data():
    return pl.DataFrame({"id": [1, 2, 3], "name": ["ada", "grace", None]})


class TestParquetLoader(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.path = os.path.join(self.tmpdir, "data.parquet")
        make_data().write_parquet(self.path)

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_load_returns_a_lazyframe(self):
        self.assertIsInstance(ParquetLoader(self.path).load({}), pl.LazyFrame)

    def test_round_trip(self):
        loaded = ParquetLoader(self.path).load({}).collect()
        self.assertTrue(loaded.equals(make_data()))

    def test_missing_file_raises_parquet_read_error(self):
        with self.assertRaises(ParquetReadError) as cm:
            ParquetLoader(os.path.join(self.tmpdir, "missing.parquet")).load({})
        self.assertEqual(cm.exception.error_code, "E025")
        self.assertIn("missing.parquet", str(cm.exception))

    def test_factory_dispatches_parquet(self):
        connector = connectorFactory.get_connector("parquet", {"file_path": self.path})
        self.assertIsInstance(connector, ParquetLoader)
        self.assertEqual(connector.load({}).collect().height, 3)

    def test_factory_dispatch_is_case_insensitive(self):
        connector = connectorFactory.get_connector("Parquet", {"file_path": self.path})
        self.assertIsInstance(connector, ParquetLoader)


class TestParquetAuditEndToEnd(unittest.TestCase):
    """A full AuditPipeline.run over a real parquet file — no mocked factory."""

    def setUp(self):
        import yaml

        self.tmpdir = tempfile.mkdtemp()
        self.data_path = os.path.join(self.tmpdir, "data.parquet")
        pl.DataFrame({"age": [25, 30, None, 45], "name": ["ada", "grace", "linus", None]}) \
            .write_parquet(self.data_path)

        rules_file = os.path.join(self.tmpdir, "rules.yaml")
        with open(rules_file, "w") as f:
            yaml.dump({"rules": [
                {"rule_name": "not_null", "column_id": "age", "threshold": 0.5},
            ]}, f)

        from types import SimpleNamespace
        self.ctx = SimpleNamespace(
            runId="run-parquet", clientName="client", projectName="proj",
            workingDir=self.tmpdir, inputDir=self.tmpdir, outputDir=self.tmpdir,
            rulesConfig=rules_file,
        )

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_audit_over_parquet(self):
        from unittest.mock import MagicMock

        from source.core.pipeline import AuditPipeline

        pipeline = AuditPipeline(repository=MagicMock())
        result = pipeline.run(self.ctx, {"type": "parquet", "file_path": self.data_path})
        self.assertEqual(result.row_count, 4)
        self.assertEqual(result.column_count, 2)
        self.assertTrue(os.path.isfile(result.report_path))
        self.assertTrue(os.path.isfile(result.json_report_path))


if __name__ == "__main__":
    unittest.main()
