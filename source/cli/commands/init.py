import os

from source.cli.context import context
from source.cli.app import app, cli_guard
import typer
from source.helpers.secrets import Secrets
from source.helpers.filemanager import fileManager
from source.logger import configure_run
from source.bootstrap.connectors.sqlite_connector import SQLiteConnector
from source.helpers.db_path import getDatabasePath


@app.command()
@cli_guard
def init(clientName: str = typer.Option(..., help="The name of the project owner")
             , projectName: str = typer.Option(..., help="The name of the project")
             , workingDir: str = typer.Option(..., help="Working Directory")
             , inputDir: str = typer.Option(..., help="Input Directory")
             , outputDir: str = typer.Option(..., help="Results Directory")
             , rulesConfig: str = typer.Option(..., help="Rules Configuration path")
             , environmentConfig: str = typer.Option(..., help="Environment configuration file path")
             , encrypt: bool = typer.Option(False, help="Encrypt the environment configuration file")
             , password: str = typer.Option(None, hide_input=True,prompt=False, help="Password to encrypt the environment configuration file")):

    """
    Initializes a project: creates the metadata tables, the context (directories,
    rules verification, DB registration) and optionally encrypts the environment
    configuration file into the input directory.
    @param clientName : the name of project owner
    @param workingDir : Working Directory
    @param inputDir : Input Directory
    @param outputDir : Results Directory
    @param rulesConfig : Rules Configuration path
    """

    if encrypt and password is None:
        typer.echo("Password is required to encrypt the environment configuration file")
        raise typer.Exit(code=1)

    setupDbTables()

    # Create the context first so the input directory exists before we move the
    # encrypted environment file into it.
    ctx = context(clientName, projectName, workingDir, inputDir, outputDir, rulesConfig)

    if encrypt:
        secrets = Secrets()
        secrets.encryptFile(environmentConfig, password)
        fileManager.moveFile(environmentConfig, os.path.join(ctx.inputDir, "environment_config.enc"))

    configure_run(ctx.outputDir, ctx.runId)
    typer.echo(f"Project initialized for client '{clientName}' (run {ctx.runId}).")


def setupDbTables():
    """
    Sets up the necessary database tables for the application.
    """
    db = SQLiteConnector(getDatabasePath())
    db.connect()
    try:
        db.execute_query("CREATE TABLE IF NOT EXISTS processed_files (id TEXT PRIMARY KEY,run_id TEXT, client_name TEXT, file_path TEXT, sheet_name TEXT, extension TEXT, file_name TEXT, processed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, status TEXT, error_code TEXT, error_msg TEXT, rowCount INTEGER, columnCount INTEGER, execution_time_s REAL)")
        db.execute_query("CREATE TABLE IF NOT EXISTS processed_files_metadata (id TEXT PRIMARY KEY, run_id TEXT, client_name TEXT, file_path TEXT, sheet_name TEXT, extension TEXT, file_name TEXT, sheets TEXT, header TEXT, rowCount INTEGER, columnCount INTEGER)")
        db.execute_query("CREATE TABLE IF NOT EXISTS errors (id TEXT PRIMARY KEY, run_id TEXT, client_name TEXT, error_code TEXT, error_msg TEXT, occurred_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    finally:
        db.close()
