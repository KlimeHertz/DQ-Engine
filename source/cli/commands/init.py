import typer

from source.cli.app import app, cli_guard
from source.cli.context import context
from source.helpers.metadata_repository import MetadataRepository
from source.logger import configure_run


@app.command()
@cli_guard
def init(clientName: str = typer.Option(..., help="The name of the project owner")
             , projectName: str = typer.Option(..., help="The name of the project")
             , workingDir: str = typer.Option(..., help="Working Directory")
             , inputDir: str = typer.Option(..., help="Input Directory")
             , outputDir: str = typer.Option(..., help="Results Directory")
             , rulesConfig: str = typer.Option(..., help="Rules Configuration path")):

    """
    Initializes a project: creates the metadata tables and the context
    (directories, rules verification, DB registration).

    Credentials never belong in project files: data-source configs reference
    them as "env:VAR_NAME" in config.json, resolved from the environment at
    load time — see SECURITY.md.
    @param clientName : the name of project owner
    @param projectName : the name of the project
    @param workingDir : Working Directory
    @param inputDir : Input Directory
    @param outputDir : Results Directory
    @param rulesConfig : Rules Configuration path
    """

    # The repository creates the metadata tables lazily on first use; doing it
    # here keeps init's "set everything up" contract explicit.
    MetadataRepository().ensureSchema()

    ctx = context(clientName, projectName, workingDir, inputDir, outputDir, rulesConfig)

    configure_run(ctx.outputDir, ctx.runId)
    typer.echo(f"Project initialized for client '{clientName}' (run {ctx.runId}).")
