import functools

import typer
from commands import *
from source.helpers.errors import DQEngineError
from source.logger import setup, get_logger

app = typer.Typer()
setup()

_logger = get_logger("cli")


def cli_guard(fn):
    """
    Decorator for CLI commands: catches DQEngineError (already logged at the
    raise site) to show a clean message, and logs any unexpected exception
    with its traceback before exiting with a non-zero code.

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
        except DQEngineError as e:
            typer.echo(f"Error: {e}", err=True)
            raise typer.Exit(code=1)
        except Exception:
            _logger.exception(f"Unexpected error in command '{fn.__name__}'")
            typer.echo("Unexpected error — see the log for details.", err=True)
            raise typer.Exit(code=1)
    return wrapper
