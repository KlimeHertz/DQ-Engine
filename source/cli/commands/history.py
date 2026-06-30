import typer
from source.cli.context import context
from source.cli.app import app
from source.helpers.errors import errors, ErrorSeverity
from source.helpers.persistance import HistoryManager


@app.command()
def history(clientName: str = typer.Option(..., help="The name of the project owner"),
            historyType: str = typer.Option(..., help="The type of history entry to display. Options: PROCESSED_FILE, ERROR")):
    """
    This class is responsible for displaying the history of processed files.
    @param clientName : the name of project owner
    """
    if clientName is None:
        typer.echo("Client name is required to display history.")
        raise typer.Exit(code=1)
    
    if historyType not in ["PROCESSED_FILE", "ERROR"]:
        typer.echo("Invalid history type. Please choose either 'PROCESSED_FILE' or 'ERROR'.")
        raise typer.Exit(code=1)
    
    ctx = context.getContextByClientName(clientName)
    
    if historyType == "PROCESSED_FILE":
        history = HistoryManager.getProcessedFilesHistory(clientName)
        if isinstance(history, errors):
            typer.echo(f"Error retrieving processed files history: {history.message}")
            raise typer.Exit(code=1)
        else:
            typer.echo(f"Processed Files History for {clientName}:")
            for run_id, entries in history.items():
                typer.echo(f"\nRun ID: {run_id}")
                for entry in entries:
                    typer.echo(f"File Name: {entry['file_name']}, Status: {entry['status']}, Error Code: {entry['error_code']}, Error Message: {entry['error_msg']}, Row Count: {entry['rowCount']}, Column Count: {entry['columnCount']}, Execution Time (s): {entry['execution_time_s']}")
                    
    if historyType == "ERROR":
        history = HistoryManager.getErrorsHistory(clientName)
        if isinstance(history, errors):
            typer.echo(f"Error retrieving errors history: {history.message}")
            raise typer.Exit(code=1)
        else:
            typer.echo(f"Errors History for {clientName}:")
            for run_id, entries in history.items():
                typer.echo(f"\nRun ID: {run_id}")
                for entry in entries:
                    typer.echo(f"Error Code: {entry['error_code']}, Error Message: {entry['error_msg']}, Occurred At: {entry['occurred_at']}")