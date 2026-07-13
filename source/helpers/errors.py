from enum import Enum


class ErrorSeverity(Enum):
    WARNING  = "WARNING"
    ERROR    = "ERROR"
    CRITICAL = "CRITICAL"


class DQEngineError(Exception):
    """
    Base exception for every DQ Engine failure.

    Error codes follow the pattern E{domain}{index}:
      E00x — Context / credentials
      E01x — Connectors / filesystem
      E02x — Persistence / history
      E03x — Core engines / config / reporting

    Each subclass fixes its error_code, error_msg and severity, so raising an
    exception documents the failure domain on its own:

        raise CSVReadError(str(e)) from e

    Constructing an exception has no side effects: errors are logged once, at
    the boundary that handles them (the CLI's cli_guard), so an error that is
    caught and handled — or retried — never produces a false-alarm log line.

    exit_code is what the CLI process exits with when the error reaches the
    cli_guard boundary. The scheme (documented in the README, aligned with
    click's own usage-error convention of 2):
      0 — success
      1 — engine/runtime error (default)
      2 — configuration / usage error (the user can fix the invocation)
      3 — quality gate failed (the audit ran fine; the data is below the gate)
    """

    error_code: str           = "E000"
    error_msg:  str           = "Unexpected DQ Engine error"
    severity:   ErrorSeverity = ErrorSeverity.ERROR
    exit_code:  int           = 1

    def __init__(self, details: str | None = None) -> None:
        self.details = details
        super().__init__(str(self))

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
    exit_code  = 2


class WorkingDirCreationError(DQEngineError):
    error_code = "E002"
    error_msg  = "Failed to create working directory"


class InputDirCreationError(DQEngineError):
    error_code = "E003"
    error_msg  = "Failed to create input directory"


class OutputDirCreationError(DQEngineError):
    error_code = "E004"
    error_msg  = "Failed to create output directory"


class CredentialResolutionError(DQEngineError):
    error_code = "E027"
    error_msg  = "Failed to resolve credential reference"
    exit_code  = 2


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
    exit_code  = 2


class CSVReadError(DQEngineError):
    error_code = "E019"
    error_msg  = "Failed to read CSV file"


class UnsupportedConnectorError(DQEngineError):
    error_code = "E020"
    error_msg  = "Unsupported connector type"
    exit_code  = 2


class ParquetReadError(DQEngineError):
    error_code = "E025"
    error_msg  = "Failed to read Parquet file"


class NDJSONReadError(DQEngineError):
    error_code = "E026"
    error_msg  = "Failed to read NDJSON file"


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


class RunScoreLogError(DQEngineError):
    error_code = "E028"
    error_msg  = "Failed to record the run score"


class ScoreHistoryError(DQEngineError):
    error_code = "E029"
    error_msg  = "Failed to retrieve the score history"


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
    exit_code  = 2


class ContextNotFoundError(DQEngineError):
    error_code = "E034"
    error_msg  = "No context found for client"
    exit_code  = 2


class RecommendationError(DQEngineError):
    error_code = "E035"
    error_msg  = "Failed to generate recommendations"


class ReportGenerationError(DQEngineError):
    error_code = "E036"
    error_msg  = "Failed to generate data quality report"


class ContextLoadError(DQEngineError):
    error_code = "E037"
    error_msg  = "Failed to load context"
    exit_code  = 2


# ----------------------------------------------------------------------
# Core engines / config / reporting (E04x)
# ----------------------------------------------------------------------

class ValidationError(DQEngineError):
    error_code = "E040"
    error_msg  = "Failed to validate data"


class ValidatorBackendError(DQEngineError):
    error_code = "E042"
    error_msg  = "Validation backend unavailable"
    exit_code  = 2


class HistoryPruneError(DQEngineError):
    error_code = "E043"
    error_msg  = "Failed to prune the run history"


class QualityGateError(DQEngineError):
    """
    The audit itself succeeded but the overall score is below the gate the
    user set with --fail-under. An expected outcome, not an engine fault:
    logged without a traceback and exiting 3 so pipelines can tell "bad
    data" from "broken tool".
    """
    error_code = "E041"
    error_msg  = "Data quality below the required gate"
    severity   = ErrorSeverity.WARNING
    exit_code  = 3
