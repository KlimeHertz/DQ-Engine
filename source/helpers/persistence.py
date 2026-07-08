from enum import Enum

from source.bootstrap.connectors.sqlite_connector import SQLiteConnector
from source.helpers.db_path import getDatabasePath
from source.helpers.errors import (
    DQEngineError,
    ErrorLogError,
    ErrorsHistoryError,
    ProcessedFileLogError,
    ProcessedFilesHistoryError,
)
from source.logger import get_logger

_logger = get_logger("history")


class fileStatus(Enum):
    """
    Enum-like class to represent the status of a processed file.
    """
    SUCCESS = "SUCCESS"
    FAILURE = "FAILURE"
    PARTIAL = "PARTIAL"

class HistoryType(Enum):
    """
    Enum-like class to represent the type of history entry.
    """
    PROCESSED_FILE = "PROCESSED_FILE"
    ERROR = "ERROR"

class HistoryManager:
    """
    Manages the history of processed files, including logging and retrieval.
    """

    def __init__(self):
        pass

    @classmethod
    def getProcessedFilesHistory(cls, clientName: str) -> list[dict]:
        """
        class method
        Retrieves the history of processed files for a given client.
        the history format is :
            client name - run_id :
                file name - status - error code - error message - row count - column count - execution time
                ...
        @param clientName : The name of the project owner.
        @return : A list of dictionaries by run_id.
        @raise ProcessedFilesHistoryError : If the retrieval fails.
        """
        db_connector = SQLiteConnector(getDatabasePath())
        try:
            db_connector.connect()
            query = """
                SELECT run_id, file_name, status, error_code, error_msg, rowCount, columnCount, execution_time_s
                FROM processed_files
                WHERE client_name = :client_name
                ORDER BY processed_at DESC
            """
            results = db_connector.execute_query(query, {"client_name": clientName})

            history = {}
            for row in results:
                run_id = row["run_id"]
                if run_id not in history:
                    history[run_id] = []
                history[run_id].append({
                    "file_name": row["file_name"],
                    "status": row["status"],
                    "error_code": row["error_code"],
                    "error_msg": row["error_msg"],
                    "rowCount": row["rowCount"],
                    "columnCount": row["columnCount"],
                    "execution_time_s": row["execution_time_s"]
                })

            return [{"run_id": run_id, "files": files} for run_id, files in history.items()]

        except DQEngineError:
            raise
        except Exception as e:
            raise ProcessedFilesHistoryError(str(e)) from e
        finally:
            db_connector.close()

    def getErrorsHistory(self, clientName: str) -> list[dict]:
        """
        Retrieves the history of errors for a given client.
        format is :
            client name - run_id :
                error code - error message - occurred at
        @param clientName : The name of the project owner.
        @return : A list of dictionaries containing error details.
        @raise ErrorsHistoryError : If the retrieval fails.
        """
        db_connector = SQLiteConnector(getDatabasePath())
        try:
            db_connector.connect()
            query = """
                SELECT run_id, error_code, error_msg, occurred_at
                FROM errors
                WHERE client_name = :client_name
                ORDER BY occurred_at DESC
            """
            results = db_connector.execute_query(query, {"client_name": clientName})

            error_history = {}
            for row in results:
                run_id = row["run_id"]
                if run_id not in error_history:
                    error_history[run_id] = []
                error_history[run_id].append({
                    "error_code": row["error_code"],
                    "error_msg": row["error_msg"],
                    "occurred_at": row["occurred_at"]
                })

            return [{"run_id": run_id, "errors": run_errors} for run_id, run_errors in error_history.items()]

        except DQEngineError:
            raise
        except Exception as e:
            raise ErrorsHistoryError(str(e)) from e
        finally:
            db_connector.close()

    @classmethod
    def logProcessedFile(cls, params : dict) -> bool:
        """
        class method
        Logs a processed file into the database.

        @param params : A dictionary containing details of the processed file.
        @return : True if the log was successful.
        @raise ProcessedFileLogError : If the insert fails.
        """
        db_connector = SQLiteConnector(getDatabasePath())
        try:
            query = """
                INSERT INTO processed_files (id, run_id, client_name, file_path, sheet_name, extension, file_name, status, error_code, error_msg, rowCount, columnCount, execution_time_s)
                VALUES (:id, :run_id, :client_name, :file_path, :sheet_name, :extension, :file_name, :status, :error_code, :error_msg, :rowCount, :columnCount, :execution_time_s)
            """
            db_connector.connect()
            db_connector.execute_query(query, params)

            _logger.info(f"Logged processed file: {params.get('file_name')} with status: {params.get('status')}")
            return True
        except DQEngineError:
            raise
        except Exception as e:
            raise ProcessedFileLogError(str(e)) from e
        finally:
            db_connector.close()

    @classmethod
    def logProcessedFileMetadata(cls, params : dict) -> bool:
        """
        class method
        Logs metadata of a processed file into the database.

        @param params : A dictionary containing metadata details of the processed file.
        @return : True if the log was successful.
        @raise ProcessedFileLogError : If the insert fails.
        """
        db_connector = SQLiteConnector(getDatabasePath())
        try:
            query = """
                INSERT INTO processed_files_metadata (id, run_id, client_name, file_path, sheet_name, extension, file_name, sheets, header, rowCount, columnCount)
                VALUES (:id, :run_id, :client_name, :file_path, :sheet_name, :extension, :file_name, :sheets, :header, :rowCount, :columnCount)
            """
            db_connector.connect()
            db_connector.execute_query(query, params)

            _logger.info(f"Logged metadata for processed file: {params.get('file_name')}")
            return True
        except DQEngineError:
            raise
        except Exception as e:
            raise ProcessedFileLogError(f"Failed to log processed file metadata: {e}") from e
        finally:
            db_connector.close()

    def logError(self, params : dict) -> bool:
        """
        Logs an error into the database.

        @param params : A dictionary containing details of the error.
        @return : True if the log was successful.
        @raise ErrorLogError : If the insert fails.
        """
        db_connector = SQLiteConnector(getDatabasePath())
        try:
            query = """
                INSERT INTO errors (id, run_id, client_name, error_code, error_msg)
                VALUES (:id, :run_id, :client_name, :error_code, :error_msg)
            """
            db_connector.connect()
            db_connector.execute_query(query, params)

            _logger.info(f"Logged error: {params.get('error_code')} with message: {params.get('error_msg')}")
            return True
        except DQEngineError:
            raise
        except Exception as e:
            raise ErrorLogError(str(e)) from e
        finally:
            db_connector.close()
