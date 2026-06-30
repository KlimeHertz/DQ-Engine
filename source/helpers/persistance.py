from source.bootstrap.connectors.sqllite import SQLiteConnector
from source.helpers.errors import errors, ErrorSeverity
from source.logger import get_logger
from enum import Enum
from typing import Union

_logger = get_logger("history")
errors.register("E021", "Failed to log processed file", ErrorSeverity.ERROR)
errors.register("E022", "Failed to log error", ErrorSeverity.ERROR)
errors.register("E023", "Failed to retrieve processed files history", ErrorSeverity.ERROR)
errors.register("E024", "Failed to retrieve errors history", ErrorSeverity.ERROR)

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
    def getProcessedFilesHistory(cls, clientName: str) -> Union[list[dict], errors]:
        """
        class method
        Retrieves the history of processed files for a given client.
        the history format is :
            client name - run_id :
                file name - status - error code - error message - row count - column count - execution time
                ...
        @param clientName : The name of the project owner.
        @return : A list of dictionaries by run_id.
        """
        
        try:
            db_connector = SQLiteConnector("DQEngine.db")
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
        
        except Exception as e:
            return errors("E023", f"Failed to retrieve processed files history: {e}")
        
    def getErrorsHistory(self, clientName: str) -> Union[list[dict], errors]:
        """
        Retrieves the history of errors for a given client.
        format is :
            client name - run_id : 
                error code - error message - occurred at
        @param clientName : The name of the project owner.
        @return : A list of dictionaries containing error details.
        """
        try:
            db_connector = SQLiteConnector("DQEngine.db")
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
            
            return [{"run_id": run_id, "errors": errors} for run_id, errors in error_history.items()]
        
        except Exception as e:
            return errors("E024", f"Failed to retrieve errors history: {e}")
        
    @classmethod
    def logProcessedFile(cls, params : dict) -> Union[bool, errors]:
        """
        class method
        Logs a processed file into the database.
        
        @param params : A dictionary containing details of the processed file.
        @return : True if the log was successful, False otherwise.
        """
        try:
            query = """
                INSERT INTO processed_files (id, run_id, client_name, file_path, sheet_name, extension, file_name, status, error_code, error_msg, rowCount, columnCount, execution_time_s)
                VALUES (:id, :run_id, :client_name, :file_path, :sheet_name, :extension, :file_name, :status, :error_code, :error_msg, :rowCount, :columnCount, :execution_time_s)
            """
            db_connector =SQLiteConnector("DQEngine.db")
            db_connector.execute_query(query, params)
            
            _logger.info(f"Logged processed file: {params.get('file_name')} with status: {params.get('status')}")
            return True
        except Exception as e:
            return errors("E021", f"Failed to log processed file: {e}")
        
    @classmethod
    def logProcessedFileMetadata(cls, params : dict) -> Union[bool, errors]:
        """
        class method
        Logs metadata of a processed file into the database.
        
        @param params : A dictionary containing metadata details of the processed file.
        @return : True if the log was successful, False otherwise.
        """
        try:
            query = """
                INSERT INTO processed_files_metadata (id, run_id, client_name, file_path, sheet_name, extension, file_name, sheets, header, rowCount, columnCount)
                VALUES (:id, :run_id, :client_name, :file_path, :sheet_name, :extension, :file_name, :sheets, :header, :rowCount, :columnCount)
            """
            db_connector = SQLiteConnector("DQEngine.db")
            db_connector.execute_query(query, params)
            
            _logger.info(f"Logged metadata for processed file: {params.get('file_name')}")
            return True
        except Exception as e:
            return errors("E021", f"Failed to log processed file metadata: {e}")
        
        
    def logError(self, params : dict) -> Union[bool, errors]:
        """
        Logs an error into the database.
        
        @param params : A dictionary containing details of the error.
        @return : True if the log was successful, False otherwise.
        """
        try:
            query = """
                INSERT INTO errors (id, run_id, client_name, error_code, error_msg)
                VALUES (:id, :run_id, :client_name, :error_code, :error_msg)
            """
            db_connector = SQLiteConnector("DQEngine.db")
            db_connector.execute_query(query, params)
            
            _logger.info(f"Logged error: {params.get('error_code')} with message: {params.get('error_msg')}")
            return True
        except Exception as e:
            return errors("E022", f"Failed to log error: {e}")