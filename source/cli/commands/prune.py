import typer

from source.cli.app import app, cli_guard
from source.helpers.errors import ConfigLoadError
from source.helpers.metadata_repository import MetadataRepository


@app.command("prune", help="Delete old run history from the metadata database (reports on disk are untouched).")
@cli_guard
def prune(client_name: str = typer.Argument(..., help="The name of the project owner."),
          keep_days: int = typer.Option(None, "--keep-days", min=0,
                                        help="Keep runs whose last activity is at most this many days old."),
          keep_runs: int = typer.Option(None, "--keep-runs", min=0,
                                        help="Keep at most this many most-recent runs."),
          dry_run: bool = typer.Option(False, "--dry-run",
                                       help="Report what would be deleted without deleting anything.")):
    """
    Retention for the metadata database: under scheduled daily audits the
    history tables grow unbounded — prune keeps them at a chosen size. A run
    is kept when it satisfies EVERY given criterion. Only metadata rows are
    deleted; report/log files in the output directories are never touched.
    """
    if keep_days is None and keep_runs is None:
        raise ConfigLoadError("pass at least one retention criterion: --keep-days and/or --keep-runs")

    counts = MetadataRepository().pruneHistory(
        client_name, keep_days=keep_days, keep_runs=keep_runs, dry_run=dry_run)

    verb = "would be deleted" if dry_run else "deleted"
    typer.echo(f"{counts['runs']} run(s) {verb} for '{client_name}':")
    for table in MetadataRepository.HISTORY_TABLES:
        typer.echo(f"  {table}: {counts[table]} row(s)")
    if dry_run:
        typer.echo("Dry run — nothing was deleted.")
