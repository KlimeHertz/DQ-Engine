import typer

from source.bootstrap.config.config_manager import contextLoader
from source.cli.app import app, cli_guard
from source.cli.selection import resolveContext
from source.core.pipeline import AuditPipeline
from source.logger import configure_run


@app.command("profile", help="Profile the data to generate a data profiling report inside the output folder.")
@cli_guard
def profile(client_name: str = typer.Argument(..., help="The name of the project owner."),
            config_file: str = typer.Option("config.json", "--config-file", "-cf",
                                             help="Path to the configuration file, absolute or relative "
                                                  "to the context input folder"),
            project: str = typer.Option(None, "--project", "-p",
                                         help="Select the context by project name (no prompt)."),
            run_id: str = typer.Option(None, "--run-id", help="Select the context by run id (no prompt)."),
            sample_size: int = typer.Option(None, "--sample-size", min=1,
                                            help="Compute profiling statistics on a sample of ~N rows."),
            redact: bool = typer.Option(False, "--redact",
                                        help="Suppress raw data values (min/quartiles/max) in the report.")):
    """
    Profile the data to generate a profiling report inside the output folder.
    The profiling flow is owned by the core AuditPipeline; this command only
    selects the context and echoes the result.
    """
    ctxs = contextLoader.loadContext(client_name)
    ctx = resolveContext(ctxs, project=project, run_id=run_id, action="profiling")

    # This invocation is a distinct run: fresh id, own report/log files. Then
    # attach the run-log file handlers so this run's records land in
    # dq_engine.log and per-run log_<run-id>.json, not just the console.
    ctx.newRun()
    configure_run(ctx.outputDir, ctx.runId)

    pipeline = AuditPipeline()
    input_config = pipeline.loadInputConfig(ctx, config_file)
    result = pipeline.profile(ctx, input_config, sample_size=sample_size, redact=redact)

    typer.echo(f"Profiling report saved to: {result.report_path}")
