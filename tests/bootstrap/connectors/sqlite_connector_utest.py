import os
import shutil
import tempfile
import unittest

from source.helpers.errors import NoDatabaseConnectionError, QueryExecutionError
from source.bootstrap.connectors.sqlite_connector import SQLiteConnector


class TestSQLiteConnectorConnect(unittest.TestCase):
    def test_returns_connection_object(self):
        db = SQLiteConnector(":memory:")
        result = db.connect()
        self.assertIsNotNone(result)
        db.close()

    def test_connection_set_on_instance(self):
        db = SQLiteConnector(":memory:")
        db.connect()
        self.assertIsNotNone(db.connection)
        db.close()

    def test_connection_is_none_before_connect(self):
        db = SQLiteConnector(":memory:")
        self.assertIsNone(db.connection)

    def test_file_db_creates_file(self):
        tmpdir = tempfile.mkdtemp()
        path = os.path.join(tmpdir, "test.db")
        db = SQLiteConnector(path)
        db.connect()
        db.close()
        self.assertTrue(os.path.exists(path))
        shutil.rmtree(tmpdir)


class TestSQLiteConnectorExecuteQuery(unittest.TestCase):
    def setUp(self):
        self.db = SQLiteConnector(":memory:")
        self.db.connect()

    def tearDown(self):
        self.db.close()

    def test_no_connection_raises(self):
        db = SQLiteConnector(":memory:")
        with self.assertRaises(NoDatabaseConnectionError):
            db.execute_query("SELECT 1")

    def test_no_connection_error_code_is_E014(self):
        db = SQLiteConnector(":memory:")
        with self.assertRaises(NoDatabaseConnectionError) as cm:
            db.execute_query("SELECT 1")
        self.assertEqual(cm.exception.error_code, "E014")

    def test_create_table_returns_empty_list(self):
        result = self.db.execute_query(
            "CREATE TABLE t (id INTEGER PRIMARY KEY, name TEXT)"
        )
        self.assertEqual(result, [])

    def test_insert_and_select(self):
        self.db.execute_query("CREATE TABLE t (id INTEGER, val TEXT)")
        self.db.execute_query("INSERT INTO t VALUES (?, ?)", (1, "hello"))
        rows = self.db.execute_query("SELECT * FROM t")
        self.assertEqual([tuple(row) for row in rows], [(1, "hello")])

    def test_rows_accessible_by_column_name(self):
        self.db.execute_query("CREATE TABLE t (id INTEGER, val TEXT)")
        self.db.execute_query("INSERT INTO t VALUES (?, ?)", (1, "hello"))
        rows = self.db.execute_query("SELECT * FROM t")
        self.assertEqual(rows[0]["val"], "hello")

    def test_parameterized_query_with_filter(self):
        self.db.execute_query("CREATE TABLE t (id INTEGER, val TEXT)")
        self.db.execute_query("INSERT INTO t VALUES (?, ?)", (1, "alpha"))
        self.db.execute_query("INSERT INTO t VALUES (?, ?)", (2, "beta"))
        rows = self.db.execute_query("SELECT val FROM t WHERE id = ?", (2,))
        self.assertEqual(rows[0][0], "beta")

    def test_multiple_rows_returned(self):
        self.db.execute_query("CREATE TABLE t (id INTEGER)")
        for i in range(3):
            self.db.execute_query("INSERT INTO t VALUES (?)", (i,))
        rows = self.db.execute_query("SELECT * FROM t")
        self.assertEqual(len(rows), 3)

    def test_invalid_sql_raises(self):
        with self.assertRaises(QueryExecutionError):
            self.db.execute_query("SELEKT * FORM nowhere")

    def test_invalid_sql_error_code_is_E015(self):
        with self.assertRaises(QueryExecutionError) as cm:
            self.db.execute_query("NOT VALID SQL")
        self.assertEqual(cm.exception.error_code, "E015")

    def test_insert_is_committed_to_disk(self):
        tmpdir = tempfile.mkdtemp()
        path = os.path.join(tmpdir, "persist.db")

        db1 = SQLiteConnector(path)
        db1.connect()
        db1.execute_query("CREATE TABLE t (v TEXT)")
        db1.execute_query("INSERT INTO t VALUES (?)", ("persisted",))
        db1.close()

        db2 = SQLiteConnector(path)
        db2.connect()
        rows = db2.execute_query("SELECT * FROM t")
        db2.close()
        shutil.rmtree(tmpdir)

        self.assertEqual([tuple(row) for row in rows], [("persisted",)])

    def test_select_returns_empty_list_when_no_rows(self):
        self.db.execute_query("CREATE TABLE t (id INTEGER)")
        rows = self.db.execute_query("SELECT * FROM t")
        self.assertEqual(rows, [])


class TestSQLiteConnectorClose(unittest.TestCase):
    def test_close_does_not_raise(self):
        db = SQLiteConnector(":memory:")
        db.connect()
        db.close()  # must not raise

    def test_close_without_connect_is_safe(self):
        db = SQLiteConnector(":memory:")
        db.close()  # must not raise


if __name__ == "__main__":
    unittest.main()
