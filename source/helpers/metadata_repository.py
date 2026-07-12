import sqlite3
from enum import Enum

from source.helpers.db_path import getDatabasePath
from source.helpers.errors import (
    ContextLoadError,
    ContextRegistrationError,
    DatabaseConnectionError,
    DQEngineError,
    ErrorLogError,
    ErrorsHistoryError,
    ProcessedFileLogError,
    ProcessedFilesHistoryError,
)
from source.logger import get_logger

_logger = get_logger("metadata")


class fileStatus(Enum):
    """
    Enum-like class to represent the status of a processed file.
    """
    SUCCESS = "SUCCESS"
    FAILURE = "FAILURE"
    PARTIAL = "PARTIAL"


# The complete schema of the engine metadata database. Every table lives here
# and nowhere else; the repository creates them lazily so no command depends
# on `init` having been run first.
_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS context "
    "(id TEXT PRIMARY KEY, client_name TEXT, project_name TEXT, working_dir TEXT, "
    "input_dir TEXT, output_dir TEXT, rules_config TEXT, run_id TEXT)",

    "CREATE TABLE IF NOT EXISTS processed_files "
    "(id TEXT PRIMARY KEY, run_id TEXT, client_name TEXT, file_path TEXT, sheet_name TEXT, "
    "extension TEXT, file_name TEXT, processed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, "
    "status TEXT, error_code TEXT, error_msg TEXT, rowCount INTEGER, columnCount INTEGER, "
    "execution_time_s REAL)",

    "CREATE TABLE IF NOT EXISTS processed_files_metadata "
    "(id TEXT PRIMARY KEY, run_id TEXT, client_name TEXT, file_path TEXT, sheet_name TEXT, "
    "extension TEXT, file_name TEXT, sheets TEXT, header TEXT, rowCount INTEGER, columnCount INTEGER)",

    "CREATE TABLE IF NOT EXISTS errors "
    "(id TEXT PRIMARY KEY, run_id TEXT, client_name TEXT, error_code TEXT, error_msg TEXT, "
    "occurred_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
)


class MetadataRepository:
    """
    Single owner of the engine's metadata database (DQEngine.db): contexts and
    run history. All SQL against the metadata tables lives in this class; the
    SQLiteConnector in bootstrap/connectors is only a user-data source connector.

    @param db_path : Optional path of the metadata database file; defaults to
                     the centralized location from getDatabasePath().
    """

    def __init__(self, db_path: str = None):
        self.db_path = db_path or getDatabasePath()
        self._schema_ready = False

    def ensureSchema(self) -> None:
        """
        Creates every metadata table if it does not exist yet. Called lazily by
        every public method, so commands work against a fresh database without
        requiring `init` to have been run first.
        @raise DatabaseConnectionError : If the database cannot be opened.
        """
        connection = self.__connect()
        try:
            for statement in _SCHEMA:
                connection.execute(statement)
            connection.commit()
            self._schema_ready = True
        finally:
            connection.close()

    def __connect(self) -> sqlite3.Connection:
        """
        private
        Opens a connection to the metadata database with name-based row access.
        @return : The SQLite connection object.
        @raise DatabaseConnectionError : If the connection fails.
        """
        try:
            connection = sqlite3.connect(self.db_path)
            connection.row_factory = sqlite3.Row
            return connection
        except sqlite3.Error as e:
            raise DatabaseConnectionError(f"Error connecting to metadata database: {e}") from e

    def __execute(self, query: str, params=None) -> list:
        """
        private
        Ensures the schema, then runs one query on a fresh connection
        (commit + close per operation).
        @param query : The SQL query to be executed.
        @param params : Optional parameters for parameterized queries.
        @return : The fetched rows.
        """
        if not self._schema_ready:
            self.ensureSchema()
        connection = self.__connect()
        try:
            cursor = connection.execute(query, params) if params is not None else connection.execute(query)
            connection.commit()
            return cursor.fetchall()
        finally:
            connection.close()

    # ------------------------------------------------------------------ context

    def registerContext(self, id: str, client_name: str, project_name: str, working_dir: str,
                        input_dir: str, output_dir: str, rules_config: str, run_id: str) -> bool:
        """
        Registers a context in the database.
        @return : True if the registration succeeded.
        @raise ContextRegistrationError : If the insert fails.
        """
        try:
            self.__execute(
                "INSERT INTO context (id, client_name, project_name, working_dir, "
                "input_dir, output_dir, rules_config, run_id) "
                "VALUES (:id, :client_name, :project_name, :working_dir, "
                ":input_dir, :output_dir, :rules_config, :run_id)",
                {
                    "id": id, "client_name": client_name, "project_name": project_name,
                    "working_dir": working_dir, "input_dir": input_dir, "output_dir": output_dir,
                    "rules_config": rules_config, "run_id": run_id,
                },
            )
            return True
        except DQEngineError:
            raise
        except Exception as e:
            raise ContextRegistrationError(str(e)) from e

    def loadContexts(self, client_name: str) -> list[dict]:
        """
        Loads every stored context for a client.
        @param client_name : The name of the project owner.
        @return : A list of name-keyed row dictionaries (possibly empty).
        @raise ContextLoadError : If the query fails.
        """
        try:
            rows = self.__execute(
                "SELECT project_name, working_dir, input_dir, output_dir, rules_config, run_id "
                "FROM context WHERE client_name = :client_name",
                {"client_name": client_name},
            )
            return [dict(row) for row in rows]
        except DQEngineError:
            raise
        except Exception as e:
            raise ContextLoadError(str(e)) from e

    # ------------------------------------------------------------------ history writes

    def logProcessedFile(self, params: dict) -> bool:
        """
        Logs a processed file into the database.
        @param params : A dictionary containing details of the processed file.
        @return : True if the log was successful.
        @raise ProcessedFileLogError : If the insert fails.
        """
        try:
            self.__execute(
                "INSERT INTO processed_files (id, run_id, client_name, file_path, sheet_name, extension, file_name, "
                "status, error_code, error_msg, rowCount, columnCount, execution_time_s) "
                "VALUES (:id, :run_id, :client_name, :file_path, :sheet_name, :extension, :file_name, "
                ":status, :error_code, :error_msg, :rowCount, :columnCount, :execution_time_s)",
                params,
            )
            _logger.info(f"Logged processed file: {params.get('file_name')} with status: {params.get('status')}")
            return True
        except DQEngineError:
            raise
        except Exception as e:
            raise ProcessedFileLogError(str(e)) from e

    def logProcessedFileMetadata(self, params: dict) -> bool:
        """
        Logs metadata of a processed file into the database.
        @param params : A dictionary containing metadata details of the processed file.
        @return : True if the log was successful.
        @raise ProcessedFileLogError : If the insert fails.
        """
        try:
            self.__execute(
                "INSERT INTO processed_files_metadata (id, run_id, client_name, file_path, sheet_name, extension, "
                "file_name, sheets, header, rowCount, columnCount) "
                "VALUES (:id, :run_id, :client_name, :file_path, :sheet_name, :extension, :file_name, "
                ":sheets, :header, :rowCount, :columnCount)",
                params,
            )
            _logger.info(f"Logged metadata for processed file: {params.get('file_name')}")
            return True
        except DQEngineError:
            raise
        except Exception as e:
            raise ProcessedFileLogError(f"Failed to log processed file metadata: {e}") from e

    def logError(self, params: dict) -> bool:
        """
        Logs an error into the database.
        @param params : A dictionary containing details of the error.
        @return : True if the log was successful.
        @raise ErrorLogError : If the insert fails.
        """
        try:
            self.__execute(
                "INSERT INTO errors (id, run_id, client_name, error_code, error_msg) "
                "VALUES (:id, :run_id, :client_name, :error_code, :error_msg)",
                params,
            )
            _logger.info(f"Logged error: {params.get('error_code')} with message: {params.get('error_msg')}")
            return True
        except DQEngineError:
            raise
        except Exception as e:
            raise ErrorLogError(str(e)) from e

    # ------------------------------------------------------------------ history reads

    def getProcessedFilesHistory(self, client_name: str) -> list[dict]:
        """
        Retrieves the history of processed files for a client, grouped by run.
        @param client_name : The name of the project owner.
        @return : A list of {"run_id": ..., "files": [...]} dictionaries.
        @raise ProcessedFilesHistoryError : If the retrieval fails.
        """
        try:
            rows = self.__execute(
                "SELECT run_id, file_name, status, error_code, error_msg, rowCount, columnCount, execution_time_s "
                "FROM processed_files WHERE client_name = :client_name ORDER BY processed_at DESC",
                {"client_name": client_name},
            )
            history = {}
            for row in rows:
                history.setdefault(row["run_id"], []).append({
                    "file_name": row["file_name"],
                    "status": row["status"],
                    "error_code": row["error_code"],
                    "error_msg": row["error_msg"],
                    "rowCount": row["rowCount"],
                    "columnCount": row["columnCount"],
                    "execution_time_s": row["execution_time_s"],
                })
            return [{"run_id": run_id, "files": files} for run_id, files in history.items()]
        except DQEngineError:
            raise
        except Exception as e:
            raise ProcessedFilesHistoryError(str(e)) from e

    def getErrorsHistory(self, client_name: str) -> list[dict]:
        """
        Retrieves the history of errors for a client, grouped by run.
        @param client_name : The name of the project owner.
        @return : A list of {"run_id": ..., "errors": [...]} dictionaries.
        @raise ErrorsHistoryError : If the retrieval fails.
        """
        try:
            rows = self.__execute(
                "SELECT run_id, error_code, error_msg, occurred_at "
                "FROM errors WHERE client_name = :client_name ORDER BY occurred_at DESC",
                {"client_name": client_name},
            )
            history = {}
            for row in rows:
                history.setdefault(row["run_id"], []).append({
                    "error_code": row["error_code"],
                    "error_msg": row["error_msg"],
                    "occurred_at": row["occurred_at"],
                })
            return [{"run_id": run_id, "errors": run_errors} for run_id, run_errors in history.items()]
        except DQEngineError:
            raise
        except Exception as e:
            raise ErrorsHistoryError(str(e)) from e
