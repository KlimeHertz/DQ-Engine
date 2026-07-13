import typer

from source.cli.app import app, cli_guard
from source.helpers.metadata_repository import MetadataRepository


@app.command()
@cli_guard
def history(clientName: str = typer.Option(..., help="The name of the project owner"),
            historyType: str = typer.Option(
                None, help="The type of history entry to display. Options: PROCESSED_FILE, ERROR"),
            trend: bool = typer.Option(False, "--trend",
                                       help="Show the score trend per project instead "
                                            "(chronological, with vs-previous deltas)."),
            project: str = typer.Option(None, "--project", "-p",
                                        help="With --trend: limit to one project.")):
    """
    Displays the history of processed files or errors for a client, or —
    with --trend — the score evolution per project: one line per successful
    audit with its delta against the previous one. The trend is the product:
    a single audit is a snapshot, the trend is monitoring.
    @param clientName : the name of project owner
    @param historyType : PROCESSED_FILE or ERROR (ignored with --trend)
    """
    if clientName is None:
        typer.echo("Client name is required to display history.")
        raise typer.Exit(code=1)

    if trend:
        printScoreTrend(clientName, project)
        return

    if historyType not in ["PROCESSED_FILE", "ERROR"]:
        typer.echo("Invalid history type. Please choose either 'PROCESSED_FILE' or 'ERROR' "
                   "(or pass --trend for the score trend).")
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


def printScoreTrend(clientName: str, project: str = None) -> None:
    """
    Prints the chronological score trend, grouped by project, with the delta
    of every audit against the previous one.
    @param clientName : The name of the project owner.
    @param project : Optional single-project filter.
    """
    rows = MetadataRepository().getScoreHistory(clientName, project_name=project)
    if not rows:
        typer.echo(f"No recorded scores for {clientName}"
                   f"{f' / {project}' if project else ''} yet — run an audit first.")
        return

    by_project = {}
    for row in rows:
        by_project.setdefault(row["project_name"], []).append(row)

    typer.echo(f"Score trend for {clientName}:")
    for project_name, project_rows in by_project.items():
        typer.echo(f"\nProject: {project_name}")
        previous_score = None
        for row in project_rows:
            score = float(row["overall_score"])
            delta = "     —" if previous_score is None else f"{score - previous_score:+6.1f}"
            typer.echo(f"  {row['scored_at']}  {str(row['run_id'])[:8]}  "
                       f"{score:6.1f}  {row['grade']}  {delta}")
            previous_score = score
