import typer

from source.cli.app import app, cli_guard
from source.helpers.metadata_repository import MetadataRepository


@app.command()
@cli_guard
def history(clientName: str = typer.Option(..., help="The name of the project owner"),
            historyType: str = typer.Option(
                ..., help="The type of history entry to display. Options: PROCESSED_FILE, ERROR")):
    """
    Displays the history of processed files or errors for a client.
    @param clientName : the name of project owner
    @param historyType : PROCESSED_FILE or ERROR
    """
    if clientName is None:
        typer.echo("Client name is required to display history.")
        raise typer.Exit(code=1)

    if historyType not in ["PROCESSED_FILE", "ERROR"]:
        typer.echo("Invalid history type. Please choose either 'PROCESSED_FILE' or 'ERROR'.")
        raise typer.Exit(code=1)

    if historyType == "PROCESSED_FILE":
        history = MetadataRepository().getProcessedFilesHistory(clientName)
        typer.echo(f"Processed Files History for {clientName}:")
        for run in history:
            typer.echo(f"\nRun ID: {run['run_id']}")
            for entry in run["files"]:
                typer.echo(f"File Name: {entry['file_name']}, Status: {entry['status']}, "
                           f"Error Code: {entry['error_code']}, Error Message: {entry['error_msg']}, "
                           f"Row Count: {entry['rowCount']}, Column Count: {entry['columnCount']}, "
                           f"Execution Time (s): {entry['execution_time_s']}")

    if historyType == "ERROR":
        history = MetadataRepository().getErrorsHistory(clientName)
        typer.echo(f"Errors History for {clientName}:")
        for run in history:
            typer.echo(f"\nRun ID: {run['run_id']}")
            for entry in run["errors"]:
                typer.echo(f"Error Code: {entry['error_code']}, Error Message: {entry['error_msg']}, "
                           f"Occurred At: {entry['occurred_at']}")
