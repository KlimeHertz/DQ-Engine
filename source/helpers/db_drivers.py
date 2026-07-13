"""
Database drivers for the metadata repository.

The repository's SQL is plain ANSI with named parameters written sqlite-style
(:name). Each driver adapts connection handling, paramstyle and row shape for
its engine, so every statement and every public repository method stays put:

- SQLiteDriver  : the default, a per-user file (see db_path.py).
- PostgresDriver: shared team metadata — point DQ_ENGINE_DB at a
  postgresql:// DSN and install the extra (pip install "dq-engine[postgres]").
"""
import re
import sqlite3

from source.helpers.errors import DatabaseConnectionError

# :name → %(name)s for psycopg; the negative lookbehind spares '::' casts
# (none in our SQL today, but cheap insurance)
_NAMED_PARAM = re.compile(r"(?<!:):([A-Za-z_][A-Za-z0-9_]*)")

POSTGRES_PREFIXES = ("postgresql://", "postgres://")


def isPostgresDsn(location: str) -> bool:
    """
    @param location : A DQ_ENGINE_DB value — file path or DSN.
    @return : True when the value selects the Postgres driver.
    """
    return isinstance(location, str) and location.lower().startswith(POSTGRES_PREFIXES)


class SQLiteDriver:
    """
    Driver over the standard-library sqlite3, one connection per operation
    (commit + close), name-keyed rows.
    """

    def __init__(self, db_path: str):
        self.db_path = db_path

    def execute(self, query: str, params: dict = None) -> list:
        """
        Runs one statement and returns its rows as dictionaries.
        @param query : SQL with :name placeholders.
        @param params : The named parameters, if any.
        @return : A list of dict rows (empty for writes).
        @raise DatabaseConnectionError : If the database cannot be opened.
        """
        try:
            connection = sqlite3.connect(self.db_path)
        except sqlite3.Error as e:
            raise DatabaseConnectionError(f"Error connecting to metadata database: {e}") from e
        connection.row_factory = sqlite3.Row
        try:
            cursor = connection.execute(query, params) if params is not None else connection.execute(query)
            connection.commit()
            return [dict(row) for row in cursor.fetchall()]
        finally:
            connection.close()


class PostgresDriver:
    """
    Driver over psycopg (v3), one connection per operation, name-keyed rows.
    The :name placeholders are translated to %(name)s per statement.
    """

    def __init__(self, dsn: str):
        try:
            import psycopg
            from psycopg.rows import dict_row
        except ImportError as e:
            raise DatabaseConnectionError(
                "the Postgres metadata backend requires the optional dependency: "
                "pip install \"dq-engine[postgres]\""
            ) from e
        self._psycopg = psycopg
        self._dict_row = dict_row
        self.dsn = dsn

    @staticmethod
    def translate(query: str) -> str:
        """
        Rewrites sqlite-style :name placeholders to psycopg's %(name)s.
        @param query : The SQL statement.
        @return : The translated statement.
        """
        return _NAMED_PARAM.sub(r"%(\1)s", query)

    def execute(self, query: str, params: dict = None) -> list:
        """
        Runs one statement and returns its rows as dictionaries.
        @param query : SQL with :name placeholders.
        @param params : The named parameters, if any.
        @return : A list of dict rows (empty for writes).
        @raise DatabaseConnectionError : If the database cannot be reached.
        """
        try:
            connection = self._psycopg.connect(self.dsn, row_factory=self._dict_row)
        except Exception as e:
            raise DatabaseConnectionError(f"Error connecting to metadata database: {e}") from e
        try:
            with connection, connection.cursor() as cursor:
                cursor.execute(self.translate(query), params)
                if cursor.description is None:
                    return []
                return cursor.fetchall()
        finally:
            connection.close()


def driverFor(location: str):
    """
    Picks the driver for a DQ_ENGINE_DB value.
    @param location : A file path (SQLite) or a postgresql:// DSN.
    @return : The driver instance.
    """
    if isPostgresDsn(location):
        return PostgresDriver(location)
    return SQLiteDriver(location)
