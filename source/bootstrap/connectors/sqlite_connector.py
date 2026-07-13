import re

import polars as pl

from source.bootstrap.connectors.aconnector import abstractConnector
from source.helpers.credentials import resolveCredential
from source.helpers.errors import QueryExecutionError

# connectorx cannot parse a bare Windows drive colon ("sqlite://C:/...");
# the drive letter's colon must be percent-encoded ("sqlite://C%3A/...").
_WINDOWS_DRIVE = re.compile(r"^(sqlite://+)([A-Za-z]):", re.IGNORECASE)


class SQLiteConnector(abstractConnector):
    """
    Source connector loading user data from a SQLite database. The engine's
    own metadata store lives in source/helpers/metadata_repository.py.
    """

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
        if not connection_uri:
            raise QueryExecutionError("No connection_uri provided in parameters.")
        # "env:NAME" references resolve here, at load time, so config.json
        # never has to hold real credentials
        connection_uri = resolveCredential(connection_uri)
        try:
            connection_uri = _WINDOWS_DRIVE.sub(lambda m: f"{m.group(1)}{m.group(2)}%3A", connection_uri)
            return pl.read_database_uri(query, connection_uri)
        except Exception as e:
            raise QueryExecutionError(f"Error executing query: {e}") from e
