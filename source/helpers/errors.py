import sys
from enum import Enum
from typing import Optional

from source.logger import get_logger

_logger = get_logger("errors")


class ErrorSeverity(Enum):
    WARNING  = "WARNING"
    ERROR    = "ERROR"
    CRITICAL = "CRITICAL"


class DQEngineError(Exception):
    """
    Base exception for every DQ Engine failure.

    Error codes follow the pattern E{domain}{index}:
      E00x — Context / secrets
      E01x — Connectors / filesystem
      E02x — Persistence / history
      E03x — Core engines / config / reporting

    Each subclass fixes its error_code, error_msg and severity, so raising an
    exception documents the failure domain on its own:

        raise CSVReadError(str(e)) from e

    Every DQEngineError is logged through the central logger the moment it is
    created. When it is raised from inside an `except` block (i.e. it wraps
    another exception via `raise ... from e`), the original traceback is
    included in the log record.
    """

    error_code: str           = "E000"
    error_msg:  str           = "Unexpected DQ Engine error"
    severity:   ErrorSeverity = ErrorSeverity.ERROR

    def __init__(self, details: Optional[str] = None) -> None:
        self.details = details
        super().__init__(str(self))
        self.__log()

    def __log(self) -> None:
        msg = f"{self.error_code}: {self.error_msg}"
        if self.details:
            msg += f" | {self.details}"

        # When constructed inside an `except` block, attach the traceback of
        # the exception currently being handled to the log record.
        exc_info = sys.exc_info()[1] is not None

        if self.severity == ErrorSeverity.WARNING:
            _logger.warning(msg, exc_info=exc_info)
        elif self.severity == ErrorSeverity.CRITICAL:
            _logger.critical(msg, exc_info=exc_info)
        else:
            _logger.error(msg, exc_info=exc_info)

    def __str__(self) -> str:
        base = f"[{self.severity.value}] {self.error_code}: {self.error_msg}"
        return f"{base} — {self.details}" if self.details else base

    def __repr__(self) -> str:
        return (
            f"{type(self).__name__}(error_code={self.error_code!r}, "
            f"error_msg={self.error_msg!r}, "
            f"severity={self.severity!r}, "
            f"details={self.details!r})"
        )


# ----------------------------------------------------------------------
# Context / secrets (E00x)
# ----------------------------------------------------------------------

class InvalidRulesFileError(DQEngineError):
    error_code = "E001"
    error_msg  = "Invalid rules file"


class WorkingDirCreationError(DQEngineError):
    error_code = "E002"
    error_msg  = "Failed to create working directory"


class InputDirCreationError(DQEngineError):
    error_code = "E003"
    error_msg  = "Failed to create input directory"


class OutputDirCreationError(DQEngineError):
    error_code = "E004"
    error_msg  = "Failed to create output directory"


class KeyGenerationError(DQEngineError):
    error_code = "E005"
    error_msg  = "Failed to generate key from password"


class EncryptionError(DQEngineError):
    error_code = "E006"
    error_msg  = "Failed to encrypt or decrypt file"


# ----------------------------------------------------------------------
# Filesystem (E007-E012)
# ----------------------------------------------------------------------

class FileMoveError(DQEngineError):
    error_code = "E007"
    error_msg  = "Failed to move file"


class FileDeleteError(DQEngineError):
    error_code = "E008"
    error_msg  = "Failed to delete file"


class FileCreateError(DQEngineError):
    error_code = "E009"
    error_msg  = "Failed to create file"


class DirectoryCreateError(DQEngineError):
    error_code = "E010"
    error_msg  = "Failed to create directory"


class DirectoryDeleteError(DQEngineError):
    error_code = "E011"
    error_msg  = "Failed to delete directory"


class DirectoryListError(DQEngineError):
    error_code = "E012"
    error_msg  = "Failed to list files in directory"


# ----------------------------------------------------------------------
# Connectors (E013-E020)
# ----------------------------------------------------------------------

class DatabaseConnectionError(DQEngineError):
    error_code = "E013"
    error_msg  = "Failed to connect to SQLite database"


class NoDatabaseConnectionError(DQEngineError):
    error_code = "E014"
    error_msg  = "No active database connection"


class QueryExecutionError(DQEngineError):
    error_code = "E015"
    error_msg  = "Failed to execute database query"


class ContextRegistrationError(DQEngineError):
    error_code = "E016"
    error_msg  = "Failed to register context in database"


class ExcelReadError(DQEngineError):
    error_code = "E017"
    error_msg  = "Failed to read Excel file"


class RecordNotFoundError(DQEngineError):
    error_code = "E018"
    error_msg  = "No record found with the specified criteria"


class CSVReadError(DQEngineError):
    error_code = "E019"
    error_msg  = "Failed to read CSV file"


class UnsupportedConnectorError(DQEngineError):
    error_code = "E020"
    error_msg  = "Unsupported connector type"


# ----------------------------------------------------------------------
# Persistence / history (E021-E024)
# ----------------------------------------------------------------------

class ProcessedFileLogError(DQEngineError):
    error_code = "E021"
    error_msg  = "Failed to log processed file"


class ErrorLogError(DQEngineError):
    error_code = "E022"
    error_msg  = "Failed to log error"


class ProcessedFilesHistoryError(DQEngineError):
    error_code = "E023"
    error_msg  = "Failed to retrieve processed files history"


class ErrorsHistoryError(DQEngineError):
    error_code = "E024"
    error_msg  = "Failed to retrieve errors history"


# ----------------------------------------------------------------------
# Core engines / config / reporting (E03x)
# ----------------------------------------------------------------------

class ProfilingError(DQEngineError):
    error_code = "E030"
    error_msg  = "Failed to profile data"


class InferenceError(DQEngineError):
    error_code = "E031"
    error_msg  = "Failed to infer schema"


class ScoringError(DQEngineError):
    error_code = "E032"
    error_msg  = "Failed to score data quality"


class ConfigLoadError(DQEngineError):
    error_code = "E033"
    error_msg  = "Failed to load config file"


class ContextNotFoundError(DQEngineError):
    error_code = "E034"
    error_msg  = "No context found for client"


class RecommendationError(DQEngineError):
    error_code = "E035"
    error_msg  = "Failed to generate recommendations"


class ReportGenerationError(DQEngineError):
    error_code = "E036"
    error_msg  = "Failed to generate data quality report"


class ContextLoadError(DQEngineError):
    error_code = "E037"
    error_msg  = "Failed to load context"


# ----------------------------------------------------------------------
# Core engines / config / reporting (E04x)
# ----------------------------------------------------------------------

class ValidationError(DQEngineError):
    error_code = "E040"
    error_msg  = "Failed to validate data"