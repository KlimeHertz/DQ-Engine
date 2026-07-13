import os
import unittest
from unittest.mock import patch

from source.helpers.credentials import resolveCredential
from source.helpers.errors import CredentialResolutionError


class TestResolveCredential(unittest.TestCase):
    def test_plain_value_passes_through(self):
        self.assertEqual(resolveCredential("sqlite:///data.db"), "sqlite:///data.db")

    def test_non_string_passes_through(self):
        self.assertIsNone(resolveCredential(None))

    def test_env_reference_resolves(self):
        with patch.dict(os.environ, {"DQ_TEST_URI": "sqlite:///secret.db"}):
            self.assertEqual(resolveCredential("env:DQ_TEST_URI"), "sqlite:///secret.db")

    def test_missing_variable_raises_with_exit_code_2(self):
        with patch.dict(os.environ, {}, clear=True), self.assertRaises(CredentialResolutionError) as cm:
            resolveCredential("env:DQ_NOT_SET")
        self.assertEqual(cm.exception.error_code, "E027")
        self.assertEqual(cm.exception.exit_code, 2)

    def test_missing_variable_error_names_the_variable_not_a_value(self):
        with patch.dict(os.environ, {}, clear=True), self.assertRaises(CredentialResolutionError) as cm:
            resolveCredential("env:DQ_NOT_SET")
        self.assertIn("DQ_NOT_SET", str(cm.exception))

    def test_empty_reference_is_rejected(self):
        with self.assertRaises(CredentialResolutionError):
            resolveCredential("env:")


class TestSqliteConnectorResolvesEnvReferences(unittest.TestCase):
    def test_connection_uri_env_reference_is_resolved_at_load(self):
        import os as _os
        import sqlite3
        import tempfile

        from source.bootstrap.connectors.sqlite_connector import SQLiteConnector

        with tempfile.TemporaryDirectory() as tmp:
            db_path = _os.path.join(tmp, "data.db")
            con = sqlite3.connect(db_path)
            con.execute("CREATE TABLE t (a INTEGER)")
            con.execute("INSERT INTO t VALUES (1), (2)")
            con.commit()
            con.close()

            uri = f"sqlite://{db_path}"
            with patch.dict(os.environ, {"DQ_TEST_SQLITE": uri}):
                loaded = SQLiteConnector().load(
                    {"query": "SELECT a FROM t ORDER BY a", "connection_uri": "env:DQ_TEST_SQLITE"})
            self.assertEqual(loaded.collect()["a"].to_list(), [1, 2])

    def test_missing_variable_fails_loudly(self):
        from source.bootstrap.connectors.sqlite_connector import SQLiteConnector

        with patch.dict(os.environ, {}, clear=True), self.assertRaises(CredentialResolutionError):
            SQLiteConnector().load({"query": "SELECT 1", "connection_uri": "env:DQ_NOT_SET"})


if __name__ == "__main__":
    unittest.main()
