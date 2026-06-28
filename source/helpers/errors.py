from enum import Enum
from typing import NamedTuple, Optional

from source.logger import get_logger

_logger = get_logger("errors")


class ErrorSeverity(Enum):
    WARNING  = "WARNING"
    ERROR    = "ERROR"
    CRITICAL = "CRITICAL"


class _ErrorEntry(NamedTuple):
    message:  str
    severity: ErrorSeverity


class errors:
    """
    Centralised error representation for DQ Engine.

    Error codes follow the pattern E{domain}{index}:
      E0xx — Filesystem / context
      E1xx — Encryption / secrets
      E2xx — Data quality / rules  (reserved for future use)

    New modules can register their own codes at import time via errors.register()
    without modifying this file.
    """

    _registry: dict[str, _ErrorEntry] = {
        # Filesystem / context
        "E001": _ErrorEntry("Invalid rules file",                ErrorSeverity.ERROR),
        "E002": _ErrorEntry("Failed to create working directory", ErrorSeverity.ERROR),
        "E003": _ErrorEntry("Failed to create input directory",  ErrorSeverity.ERROR),
        "E004": _ErrorEntry("Failed to create output directory", ErrorSeverity.ERROR),
        "E007": _ErrorEntry("Failed to move file",               ErrorSeverity.ERROR),
        "E008": _ErrorEntry("Failed to delete file",             ErrorSeverity.ERROR),
        "E009": _ErrorEntry("Failed to create file",             ErrorSeverity.ERROR),
        "E010": _ErrorEntry("Failed to create directory",        ErrorSeverity.ERROR),
        "E011": _ErrorEntry("Failed to delete directory",        ErrorSeverity.ERROR),
        "E012": _ErrorEntry("Failed to list files in directory", ErrorSeverity.ERROR),
        # Encryption / secrets
        "E005": _ErrorEntry("Failed to generate key from password", ErrorSeverity.ERROR),
        "E006": _ErrorEntry("Failed to encrypt or decrypt file",    ErrorSeverity.ERROR),
        
        # DB connectors error codes
        "E013": _ErrorEntry("Failed to connect to SQLite database",  ErrorSeverity.ERROR),
        "E014": _ErrorEntry("No active database connection",         ErrorSeverity.ERROR),
        "E015": _ErrorEntry("Failed to execute database query",      ErrorSeverity.ERROR),
        "E016": _ErrorEntry("Failed to register context in database", ErrorSeverity.ERROR),
        "E018": _ErrorEntry("No record found with the specified criteria", ErrorSeverity.ERROR),
        # Excel connector error codes
        "E017": _ErrorEntry("Failed to read Excel file",                ErrorSeverity.ERROR),
    }

    def __init__(self, error_code: str, details: Optional[str] = None) -> None:
        self.error_code = error_code
        self.details    = details
        entry = self._registry.get(error_code)
        if entry:
            self.error_msg = entry.message
            self.severity  = entry.severity
        else:
            self.error_msg = "Unknown error"
            self.severity  = ErrorSeverity.ERROR

        msg = f"{self.error_code}: {self.error_msg}"
        if self.details:
            msg += f" | {self.details}"

        if self.severity == ErrorSeverity.WARNING:
            _logger.warning(msg)
        elif self.severity == ErrorSeverity.CRITICAL:
            _logger.critical(msg)
        else:
            _logger.error(msg)

    # ------------------------------------------------------------------
    # Class-level helpers
    # ------------------------------------------------------------------

    @classmethod
    def getErrorMsg(cls, error_code: str) -> str:
        """Returns the message for a given error code without instantiating."""
        entry = cls._registry.get(error_code)
        return entry.message if entry else "Unknown error"

    @classmethod
    def register(cls, error_code: str, message: str,
                 severity: ErrorSeverity = ErrorSeverity.ERROR) -> None:
        """
        Registers a new error code at runtime.
        Use this in new modules so error codes stay decentralised:

            errors.register("E101", "Connector timeout", ErrorSeverity.CRITICAL)
        """
        cls._registry[error_code] = _ErrorEntry(message, severity)

    # ------------------------------------------------------------------
    # Display
    # ------------------------------------------------------------------

    def __str__(self) -> str:
        base = f"[{self.severity.value}] {self.error_code}: {self.error_msg}"
        return f"{base} — {self.details}" if self.details else base

    def __repr__(self) -> str:
        return (
            f"errors(error_code={self.error_code!r}, "
            f"error_msg={self.error_msg!r}, "
            f"severity={self.severity!r})"
        )
