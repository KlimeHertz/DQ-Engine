import logging
import logging.handlers
import os
import sys

_ROOT_NAME   = "dq_engine"
_LOG_FORMAT  = "%(asctime)s [%(levelname)-8s] %(name)s | %(message)s"
_RUN_FORMAT  = "%(asctime)s [%(levelname)-8s] %(name)s [run=%(run_id)s] | %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

_configured = False


class _RunIdFilter(logging.Filter):
    """Injects run_id into every LogRecord so _RUN_FORMAT can use %(run_id)s."""
    def __init__(self, run_id: str) -> None:
        super().__init__()
        self.run_id = run_id

    def filter(self, record: logging.LogRecord) -> bool:
        record.run_id = self.run_id
        return True


def setup(log_level: int = logging.INFO) -> None:
    """
    Initialises the global console logger. Call once in app.py at startup.
    Subsequent calls are no-ops.

    @param log_level : Logging threshold (logging.DEBUG / INFO / WARNING / ERROR).
    """
    global _configured
    if _configured:
        return

    root = logging.getLogger(_ROOT_NAME)
    root.setLevel(log_level)
    root.handlers.clear()

    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT))
    root.addHandler(console)

    _configured = True


def configure_run(log_dir: str, run_id: str) -> None:
    """
    Upgrades the logger after a run context is available.
    Stamps run_id on all handlers and adds a rotating file handler.
    Call in init.py right after the context object is successfully created.

    @param log_dir : Directory where dq_engine.log is written.
    @param run_id  : UUID of the current run, stamped on every log line.
    """
    root = logging.getLogger(_ROOT_NAME)

    # Guard: skip if a file handler is already attached
    if any(isinstance(h, logging.handlers.RotatingFileHandler) for h in root.handlers):
        return

    run_formatter = logging.Formatter(_RUN_FORMAT, datefmt=_DATE_FORMAT)
    run_filter    = _RunIdFilter(run_id)

    # Upgrade existing handlers (console) to the run format
    for handler in root.handlers:
        handler.setFormatter(run_formatter)
        handler.addFilter(run_filter)

    # Add rotating file handler
    os.makedirs(log_dir, exist_ok=True)
    file_handler = logging.handlers.RotatingFileHandler(
        os.path.join(log_dir, "dq_engine.log"),
        maxBytes=5 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setFormatter(run_formatter)
    file_handler.addFilter(run_filter)
    root.addHandler(file_handler)


def get_logger(name: str) -> logging.Logger:
    """
    Returns a child logger scoped under the dq_engine namespace.
    Typical usage at module level:  logger = get_logger(__name__)

    @param name : Logger name (use __name__).
    @return     : A configured logger instance.
    """
    return logging.getLogger(f"{_ROOT_NAME}.{name}")


def reset() -> None:
    """
    Clears all handlers and resets configuration state.
    For tests only — do not call in production code.
    """
    global _configured
    root = logging.getLogger(_ROOT_NAME)
    root.handlers.clear()
    _configured = False
