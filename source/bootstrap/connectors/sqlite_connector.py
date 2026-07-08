import sqlite3

import polars as pl

from source.bootstrap.connectors.aconnector import abstractConnector
from source.helpers.errors import (
    DatabaseConnectionError,
    NoDatabaseConnectionError,
    QueryExecutionError,
)


class SQLiteConnector(abstractConnector):
    def __init__(self, db_path):
        self.db_path = db_path
        self.connection = None

    def load(self, params) -> pl.DataFrame:
        """
        Load data from the SQLite database into a Polars DataFrame.

        @param params : A dictionary containing "query" and "connection_uri".
        @return : A Polars DataFrame with the query results.
        @raise QueryExecutionError : If no query is provided or the query fails.
        """
        query = params.get("query", None) if params else None
        connection_uri = params.get("connection_uri", None) if params else None

        if not query:
            raise QueryExecutionError("No SQL query provided in parameters.")
        try:
            return pl.read_database_uri(connection_uri, query)
        except Exception as e:
            raise QueryExecutionError(f"Error executing query: {e}") from e

    def connect(self):
        """
        Opens a connection to the SQLite database.

        @return : The SQLite connection object.
        @raise DatabaseConnectionError : If the connection fails.
        """
        try:
            self.connection = sqlite3.connect(self.db_path)
            # allow rows to be accessed by column name
            self.connection.row_factory = sqlite3.Row
            return self.connection
        except sqlite3.Error as e:
            raise DatabaseConnectionError(f"Error connecting to SQLite database: {e}") from e

    def execute_query(self, query, params=None):
        """
        Executes an SQL query on the connected SQLite database.

        @param query : The SQL query to be executed.
        @param params : Optional parameters for parameterized queries.
        @return : The result of the query execution.
        @raise NoDatabaseConnectionError : If connect() was not called first.
        @raise QueryExecutionError : If the execution fails.
        """
        if not self.connection:
            raise NoDatabaseConnectionError("No active database connection.")
        try:
            cursor = self.connection.cursor()
            if params:
                cursor.execute(query, params)
            else:
                cursor.execute(query)

            self.connection.commit()

            return cursor.fetchall()
        except sqlite3.Error as e:
            raise QueryExecutionError(f"Error executing query: {e}") from e

    def close(self):
        if self.connection:
            self.connection.close()
            self.connection = None
