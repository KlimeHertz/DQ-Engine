import os
import shutil
import sqlite3
import tempfile
import unittest

import polars as pl

from source.bootstrap.connectors.sqlite_connector import SQLiteConnector
from source.helpers.errors import QueryExecutionError


def make_source_db(directory: str) -> str:
    """Creates a small user-data sqlite file and returns its path."""
    path = os.path.join(directory, "source.db")
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE people (id INTEGER, name TEXT)")
    con.execute("INSERT INTO people VALUES (1, 'ada')")
    con.execute("INSERT INTO people VALUES (2, 'grace')")
    con.commit()
    con.close()
    return path


def uri_for(path: str) -> str:
    return "sqlite://" + path.replace(os.sep, "/")


class TestSQLiteConnectorLoad(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.db_path = make_source_db(self.tmpdir)

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_no_query_raises(self):
        with self.assertRaises(QueryExecutionError):
            SQLiteConnector().load({"connection_uri": uri_for(self.db_path)})

    def test_no_params_raises(self):
        with self.assertRaises(QueryExecutionError):
            SQLiteConnector().load(None)

    def test_no_connection_uri_raises(self):
        with self.assertRaises(QueryExecutionError):
            SQLiteConnector().load({"query": "SELECT * FROM people"})

    def test_loads_lazyframe_from_database(self):
        lf = SQLiteConnector().load({
            "connection_uri": uri_for(self.db_path),
            "query": "SELECT * FROM people ORDER BY id",
        })
        self.assertIsInstance(lf, pl.LazyFrame)
        df = lf.collect()
        self.assertEqual(df.shape, (2, 2))
        self.assertEqual(df["name"].to_list(), ["ada", "grace"])

    def test_windows_drive_colon_is_tolerated(self):
        # a natural Windows uri like sqlite://C:/... must work even though
        # connectorx itself requires the drive colon percent-encoded
        df = SQLiteConnector().load({
            "connection_uri": uri_for(self.db_path),
            "query": "SELECT count(*) AS n FROM people",
        }).collect()
        self.assertEqual(df["n"].to_list(), [2])

    def test_query_selects_subset(self):
        df = SQLiteConnector().load({
            "connection_uri": uri_for(self.db_path),
            "query": "SELECT name FROM people WHERE id = 2",
        }).collect()
        self.assertEqual(df["name"].to_list(), ["grace"])

    def test_invalid_query_raises(self):
        with self.assertRaises(QueryExecutionError) as cm:
            SQLiteConnector().load({
                "connection_uri": uri_for(self.db_path),
                "query": "SELECT * FROM no_such_table",
            })
        self.assertEqual(cm.exception.error_code, "E015")


if __name__ == "__main__":
    unittest.main()
