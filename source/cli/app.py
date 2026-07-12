import functools

import typer

from source.helpers.errors import DQEngineError, QualityGateError
from source.logger import get_logger, setup

app = typer.Typer()
setup()

_logger = get_logger("cli")


def cli_guard(fn):
    """
    Decorator for CLI commands: the single error-handling boundary. It logs a
    DQEngineError once (with its traceback) and shows a clean message, and logs
    any unexpected exception with its traceback before exiting with a non-zero
    code. Exceptions do not log themselves at construction, so an error is
    reported exactly once, here.

    Apply it below @app.command so it wraps the command body:

        @app.command()
        @cli_guard
        def mycommand(...):
            ...
    """
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except typer.Exit:
            raise
        except QualityGateError as e:
            # an expected outcome, not an engine fault: no traceback, WARNING
            _logger.warning(f"Command '{fn.__name__}': {e}")
            typer.echo(f"Quality gate failed: {e.details}", err=True)
            raise typer.Exit(code=e.exit_code) from None
        except DQEngineError as e:
            _logger.error(f"Command '{fn.__name__}' failed: {e}", exc_info=True)
            typer.echo(f"Error: {e}", err=True)
            raise typer.Exit(code=e.exit_code) from None
        except Exception:
            _logger.exception(f"Unexpected error in command '{fn.__name__}'")
            typer.echo("Unexpected error — see the log for details.", err=True)
            raise typer.Exit(code=1) from None
    return wrapper
