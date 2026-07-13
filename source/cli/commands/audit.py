import typer

from source.bootstrap.config.config_manager import contextLoader
from source.cli.app import app, cli_guard
from source.cli.selection import resolveContext
from source.core.pipeline import AuditPipeline
from source.helpers.errors import QualityGateError
from source.logger import configure_run


@app.command("audit", help="Audit the data to generate a data quality report inside the output folder.")
@cli_guard
def audit(client_name: str = typer.Argument(..., help="The name of the project owner."),
          config_file: str = typer.Option("config.json", "--config-file", "-cf",
                                          help="Path to the configuration file, absolute or relative to the "
                                               "context input folder"),
          project: str = typer.Option(None, "--project", "-p",
                                      help="Select the context by project name (no prompt)."),
          run_id: str = typer.Option(None, "--run-id", help="Select the context by run id (no prompt)."),
          fail_under: float = typer.Option(None, "--fail-under", min=0.0, max=100.0,
                                           help="Exit with code 3 when the overall score is below "
                                                "this gate (0-100). Reports are still written."),
          sample_size: int = typer.Option(None, "--sample-size", min=1,
                                          help="Compute profiling statistics on a sample of ~N rows "
                                               "(validation always runs on the full data)."),
          backend: str = typer.Option("polars", "--backend",
                                      help="Validation backend: polars (default) or duckdb "
                                           "(rate rules only; requires the duckdb extra)."),
          redact: bool = typer.Option(False, "--redact",
                                      help="Suppress raw data values (min/quartiles/max) in the "
                                           "report and JSON outputs.")):
    """
    the configuration for the input data is provided in the config.json file. The
    configuration file should be placed inside the input folder.
    The configuration file should contain the following information:
        1. The type of the input data ('csv', 'excel' or 'sqlite').
        2. if the input is a csv or excel file, the path to the input data file ('file_path').
        3. if the input file is an excel file, optionally the sheet name ('sheet_name'), whether it
           has a header row ('hasheader'), and the cell range to read the data from ('cell_range').
        4. if the input file is a csv file, optionally the separator ('separator') and whether it
           has a header row ('hasheader').
        5. if the input is a sqlite database, the database uri ('connection_uri') and the query to
           read the data from ('query').
    Audit the data to generate a data quality report inside the output folder.
    The whole flow (load, profile, infer, validate, score, recommend, report)
    is owned by the core AuditPipeline; this command only selects the context
    and echoes the result.
    """
    ctxs = contextLoader.loadContext(client_name)
    ctx = resolveContext(ctxs, project=project, run_id=run_id, action="audit")

    # This invocation is a distinct run: fresh id, own report/results/log
    # files. Then attach the run-log file handlers so this audit's records
    # land in dq_engine.log and per-run log_<run-id>.json, not just the console.
    ctx.newRun()
    configure_run(ctx.outputDir, ctx.runId)

    pipeline = AuditPipeline()
    input_config = pipeline.loadInputConfig(ctx, config_file)
    result = pipeline.run(ctx, input_config, sample_size=sample_size, backend=backend, redact=redact)

    typer.echo(f"Data quality report written to '{result.report_path}'.")
    typer.echo(f"JSON results written to '{result.json_report_path}'.")

    # The gate is checked after the run completed and was recorded: a gated
    # run is still a successful audit in history — the gate is a CLI-boundary
    # concern so pipelines can react to the score without a human.
    if fail_under is not None and result.score.overall_score < fail_under:
        raise QualityGateError(
            f"overall score {result.score.overall_score:.1f} is below the gate {fail_under:g} "
            f"(grade {result.score.grade}, {len(result.score.failed_rules)} failed rules)"
        )
