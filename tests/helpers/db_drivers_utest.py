import os
import shutil
import tempfile
import unittest

from source.helpers.db_drivers import PostgresDriver, SQLiteDriver, driverFor, isPostgresDsn


class TestParamstyleTranslation(unittest.TestCase):
    def test_named_params_translate(self):
        self.assertEqual(
            PostgresDriver.translate("INSERT INTO t (a, b) VALUES (:a, :b)"),
            "INSERT INTO t (a, b) VALUES (%(a)s, %(b)s)",
        )

    def test_where_clause(self):
        self.assertEqual(
            PostgresDriver.translate("SELECT x FROM t WHERE a = :client_name ORDER BY b"),
            "SELECT x FROM t WHERE a = %(client_name)s ORDER BY b",
        )

    def test_double_colon_cast_is_untouched(self):
        self.assertEqual(
            PostgresDriver.translate("SELECT a::text FROM t WHERE b = :b"),
            "SELECT a::text FROM t WHERE b = %(b)s",
        )

    def test_statement_without_params_is_unchanged(self):
        ddl = "CREATE TABLE IF NOT EXISTS t (a TEXT PRIMARY KEY)"
        self.assertEqual(PostgresDriver.translate(ddl), ddl)


class TestDriverSelection(unittest.TestCase):
    def test_postgres_dsns(self):
        self.assertTrue(isPostgresDsn("postgresql://u:p@host/db"))
        self.assertTrue(isPostgresDsn("postgres://u:p@host/db"))
        self.assertTrue(isPostgresDsn("PostgreSQL://host/db"))

    def test_file_paths_select_sqlite(self):
        self.assertFalse(isPostgresDsn("/home/user/.local/share/DQEngine/DQEngine.db"))
        self.assertFalse(isPostgresDsn("C:\\Users\\x\\DQEngine.db"))
        self.assertIsInstance(driverFor("/tmp/x.db"), SQLiteDriver)


class TestSQLiteDriver(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.driver = SQLiteDriver(os.path.join(self.tmpdir, "t.db"))

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_execute_returns_name_keyed_dict_rows(self):
        self.driver.execute("CREATE TABLE t (a TEXT, rowCount INTEGER)")
        self.driver.execute("INSERT INTO t VALUES (:a, :n)", {"a": "x", "n": 3})
        rows = self.driver.execute('SELECT a, rowCount AS "rowCount" FROM t')
        self.assertEqual(rows, [{"a": "x", "rowCount": 3}])

    def test_write_returns_empty_list(self):
        self.assertEqual(self.driver.execute("CREATE TABLE t (a TEXT)"), [])


if __name__ == "__main__":
    unittest.main()
