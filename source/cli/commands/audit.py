from source.cli.app import app, cli_guard
from source.bootstrap.connectors.conn_factory import connectorFactory
from source.core.inference_engine import InferenceEngine
from source.core.validation_engine import ValidationEngine
from source.core.profiling_engine import profilingEngine
from source.core.scoring_engine import scoringEngine
from source.core.recommendation_engine import recommendationEngine
from source.reporting.report_engine import reportEngine
from source.bootstrap.config.config_manager import contextLoader
import typer
import os

@app.command("audit", help="Audit the data to generate a data quality report inside the output folder.")
@cli_guard
def audit(clientName: str = typer.Argument(..., help="The name of the project owner."),
          fileType: str = typer.Option("csv", "--file-type", "-ft", help="The type of the input file. Default is 'csv'"),
          fileName: str = typer.Option("data", "--file-name", "-fn", help="The name of the input file without extension. Default is 'data'")):
    """
    Audit the data to generate a data quality report inside the output folder.
    the process is as follows:
    1. Load the data from the input folder, database or API.
    2. Perform a data profiling.
    3. If needed, perform data schema inference to detect the data types and data constraints.
    4. Perform validation using the data and rules loaded from the input file.
    5. Perform data scoring using previous results from the validation and profiling steps.
    6. Generate a data quality report and save it inside the output folder.
    """
    if fileType not in ["csv", "json", "parquet", "excel"]:
        typer.echo("Invalid file type. Please choose from 'csv', 'json', 'parquet', or 'excel'.")
        raise typer.Exit(code=1)

    ctxs = contextLoader.loadContext(clientName)

    for id, ctx in ctxs.items():
        typer.echo(f"ID: {id} - Project: {ctx.projectName} - Working Dir: {ctx.workingDir}")

    id = typer.prompt("Enter the id to proceed with the audit")
    try:
        id = int(id)
    except ValueError:
        typer.echo("Invalid id. Please enter a valid integer.")
        raise typer.Exit(code=1)

    if id not in ctxs.keys():
        typer.echo("Invalid id. Please enter a valid id from the list.")
        raise typer.Exit(code=1)

    ctx = ctxs[id]



    #todo : need to add options for each type like range for excel and delimiter for csv and json etc.
