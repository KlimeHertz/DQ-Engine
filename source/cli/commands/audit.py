from source.cli.app import app, cli_guard
from source.bootstrap.connectors.conn_factory import connectorFactory
from source.core.inference_engine import InferenceEngine
from source.core.validation_engine.backends.polars_validator import polars_validator
from source.core.validation_engine.registry import registry
from source.core.profiling_engine import profilingEngine
from source.core.scoring_engine import scoringEngine
from source.core.recommendation_engine import recommendationEngine
from source.reporting.report_engine import reportEngine
from source.bootstrap.config.config_manager import config_manager, contextLoader
import typer
import os
from source.helpers.filemanager import fileManager
from source.logger import configure_run
from source.cli.selection import pickContext



@app.command("audit", help="Audit the data to generate a data quality report inside the output folder.")
@cli_guard
def audit(client_name: str = typer.Argument(..., help="The name of the project owner."),
          config_file: str = typer.Option("config.json", "--config-file", "-cf", help="Path to the configuration file, absolute or relative to the context input folder"),
          project: str = typer.Option(None, "--project", "-p", help="Select the context by project name (no prompt)."),
          run_id: str = typer.Option(None, "--run-id", help="Select the context by run id (no prompt).")):
    """
    the configuration for the input data is provided in the config.json file. The configuration file should be placed inside the input folder.
    The configuration file should contain the following information:
        1. The type of the input data ('csv', 'excel' or 'sqlite').
        2. if the input is a csv or excel file, the path to the input data file ('file_path').
        3. if the input file is an excel file, optionally the sheet name ('sheet_name'), whether it has a header row ('hasheader'), and the cell range to read the data from ('cell_range').
        4. if the input file is a csv file, optionally the separator ('separator') and whether it has a header row ('hasheader').
        5. if the input is a sqlite database, the database uri ('connection_uri') and the query to read the data from ('query').
    Audit the data to generate a data quality report inside the output folder.
    the process is as follows:
    1. Load the data from the input folder or database.
    2. Perform a data profiling.
    3. Perform data schema inference to detect the data types and data constraints.
    4. Perform validation using the data and the rules of the selected context.
    5. Perform data scoring using previous results from the validation, profiling and inference steps.
    6. Generate a data quality report and save it inside the output folder.
    """
    ctxs = contextLoader.loadContext(client_name)

    # Non-interactive selection first (--project / --run-id), so the command
    # can run in scripts and CI; prompt only as a fallback.
    ctx = pickContext(ctxs, project=project, run_id=run_id)
    if ctx is None:
        for ctx_id, candidate in ctxs.items():
            typer.echo(f"ID: {ctx_id} - Project: {candidate.projectName} - Working Dir: {candidate.workingDir}")

        ctx_id = typer.prompt("Enter the id to proceed with the audit", type=int)
        if ctx_id not in ctxs:
            typer.echo("Invalid id. Please enter a valid id from the list.")
            raise typer.Exit(code=1)

        ctx = ctxs[ctx_id]

    # Attach the rotating run-log file handler so this audit's records land in
    # the context's dq_engine.log, not just the console.
    configure_run(ctx.outputDir, ctx.runId)

    config_path = fileManager.resolveConfigPath(config_file, ctx.inputDir)
    input_config = fileManager.validateJsonFile(config_path)

    # Load the data using the connector factory
    connector = connectorFactory.get_connector(input_config["type"], input_config)
    data = connector.load(input_config)

    # Perform data profiling
    profile = profilingEngine().profileData(data)

    # Perform schema inference
    inferred_schema = InferenceEngine(data).inferSchema(data)

    # Perform validation using the rules of the selected context
    rules = config_manager(ctx).loadRulesConfig()
    validator = polars_validator(data)
    registry(validator).registerRules(rules)
    validation_results = validator.validate(rules)

    # Perform scoring
    score = scoringEngine().compileScore(
        validation_results=validation_results,
        profile=profile,
        inferred_schema=inferred_schema,
    )

    # Generate recommendations
    recommendations = recommendationEngine().compileRecommendations(
        score=score,
        validation_results=validation_results,
        profile=profile,
        inferred_schema=inferred_schema,
    )

    # Generate the report inside the output folder
    dataset_name = os.path.basename(input_config.get("file_path") or "") or ctx.projectName
    report_path = reportEngine().saveReport(
        os.path.join(ctx.outputDir, f"data_quality_report_{ctx.runId}.html"),
        score=score,
        recommendations=recommendations,
        profile=profile,
        inferred_schema=inferred_schema,
        dataset_name=dataset_name,
    )
    typer.echo(f"Data quality report written to '{report_path}'.")





