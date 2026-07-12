# side-effect import: loading the commands package registers every
# @app.command on the Typer app — without it the CLI has no commands
import source.cli.commands  # noqa: F401
from source.cli.app import app

if __name__ == "__main__":
    app()
