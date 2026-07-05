from source.cli.app import app, cli_guard
import typer


@app.command("profile", help="Profile the data to generate a data quality report inside the output folder.")
@cli_guard
def profile(clientName: str = typer.Argument(..., help="The name of the project owner.")):
    """
    Profile the data to generate a profiling report inside the output folder.
    """
    
    