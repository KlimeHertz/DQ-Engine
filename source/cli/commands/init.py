import os

import typer

from source.cli.app import app, cli_guard
from source.cli.context import context
from source.helpers.filemanager import fileManager
from source.helpers.metadata_repository import MetadataRepository
from source.helpers.secrets import Secrets
from source.logger import configure_run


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
             , password: str = typer.Option(None, hide_input=True, prompt=False,
                                             help="Password to encrypt the environment configuration file")):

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

    # The repository creates the metadata tables lazily on first use; doing it
    # here keeps init's "set everything up" contract explicit.
    MetadataRepository().ensureSchema()

    # Create the context first so the input directory exists before we move the
    # encrypted environment file into it.
    ctx = context(clientName, projectName, workingDir, inputDir, outputDir, rulesConfig)

    if encrypt:
        secrets = Secrets()
        secrets.encryptFile(environmentConfig, password)
        fileManager.moveFile(environmentConfig, os.path.join(ctx.inputDir, "environment_config.enc"))

    configure_run(ctx.outputDir, ctx.runId)
    typer.echo(f"Project initialized for client '{clientName}' (run {ctx.runId}).")
