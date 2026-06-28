from source.bootstrap.connectors.sqllite import SQLiteConnector
from source.helpers.errors import errors, ErrorSeverity
from source.logger import get_logger
from enum import Enum
from typing import Union

_logger = get_logger("history")
errors.register("E021", "Failed to log processed file", ErrorSeverity.ERROR)

class fileStatus(Enum):
    """
    Enum-like class to represent the status of a processed file.
    """
    SUCCESS = "SUCCESS"
    FAILURE = "FAILURE"
    PARTIAL = "PARTIAL"

class HistoryManager:
    """
    Manages the history of processed files, including logging and retrieval.
    """

    def __init__(self):
        pass
        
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