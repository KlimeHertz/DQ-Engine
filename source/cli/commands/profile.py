from source.bootstrap.config.config_manager import contextLoader
from source.bootstrap.connectors.conn_factory import connectorFactory
from source.cli.app import app, cli_guard
import typer
import os
from source.helpers.filemanager import fileManager
from source.core.profiling_engine import profilingEngine
from source.reporting.profiling_report_engine import profilingReportEngine
from source.logger import configure_run
from source.cli.selection import pickContext

@app.command("profile", help="Profile the data to generate a data profiling report inside the output folder.")
@cli_guard
def profile(client_name: str = typer.Argument(..., help="The name of the project owner."),
            config_file: str = typer.Option("config.json", "--config-file", "-cf", help="Path to the configuration file, absolute or relative to the context input folder"),
            project: str = typer.Option(None, "--project", "-p", help="Select the context by project name (no prompt)."),
            run_id: str = typer.Option(None, "--run-id", help="Select the context by run id (no prompt).")):
    """
    Profile the data to generate a profiling report inside the output folder.
    """
    ctxs = contextLoader.loadContext(client_name)

    # Non-interactive selection first (--project / --run-id), so the command
    # can run in scripts and CI; prompt only as a fallback.
    ctx = pickContext(ctxs, project=project, run_id=run_id)
    if ctx is None:
        for ctx_id, candidate in ctxs.items():
            typer.echo(f"ID: {ctx_id} - Project: {candidate.projectName} - Working Dir: {candidate.workingDir}")

        ctx_id = typer.prompt("Enter the id to proceed with the profiling", type=int)
        if ctx_id not in ctxs:
            typer.echo("Invalid id. Please enter a valid id from the list.")
            raise typer.Exit(code=1)

        ctx = ctxs[ctx_id]

    # Attach the rotating run-log file handler so this run's records land in the
    # context's dq_engine.log, not just the console.
    configure_run(ctx.outputDir, ctx.runId)

    config_path = fileManager.resolveConfigPath(config_file, ctx.inputDir)
    input_config = fileManager.validateJsonFile(config_path)

    # Load the data using the connector factory
    connector = connectorFactory.get_connector(input_config["type"], input_config)
    data = connector.load(input_config)

    # Perform data profiling
    profile_results = profilingEngine().profileData(data)

    # Generate the report inside the output folder
    dataset_name = os.path.basename(input_config.get("file_path") or "") or ctx.projectName
    report_path = profilingReportEngine().saveReport(
        os.path.join(ctx.outputDir, f"data_profiling_report_{ctx.runId}.html"),
        profile_results,
        dataset_name=dataset_name,
    )
    typer.echo(f"Profiling report saved to: {report_path}")
