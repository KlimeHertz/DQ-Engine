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

    _registry: dict[str, _ErrorEntry] = {}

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
