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
from source.helpers.errors import ConfigLoadError
import typer
import os
import json

SUPPORTED_INPUT_TYPES = ("csv", "excel", "sqlite")


@app.command("audit", help="Audit the data to generate a data quality report inside the output folder.")
@cli_guard
def audit(client_name: str = typer.Argument(..., help="The name of the project owner."),
          config_file: str = typer.Option("config.json", "--config-file", "-cf", help="Path to the configuration file, absolute or relative to the context input folder. Default is 'config.json'.")):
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

    for ctx_id, ctx in ctxs.items():
        typer.echo(f"ID: {ctx_id} - Project: {ctx.projectName} - Working Dir: {ctx.workingDir}")

    ctx_id = typer.prompt("Enter the id to proceed with the audit", type=int)
    if ctx_id not in ctxs:
        typer.echo("Invalid id. Please enter a valid id from the list.")
        raise typer.Exit(code=1)

    ctx = ctxs[ctx_id]

    config_path = resolveConfigPath(config_file, ctx.inputDir)
    input_config = validateJsonFile(config_path)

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


def resolveConfigPath(configPath: str, inputDir: str) -> str:
    """
    Resolves the configuration file path: used as provided when it points to an
    existing file, otherwise looked up inside the context input folder.

    @param configPath : Path to the configuration file as given on the command line.
    @param inputDir   : The input folder of the selected context.
    @return           : The path of an existing configuration file.
    @raise ConfigLoadError : If the file cannot be found in either location.
    """
    if os.path.isfile(configPath):
        return configPath

    candidate = os.path.join(inputDir, configPath)
    if os.path.isfile(candidate):
        return candidate

    raise ConfigLoadError(f"Configuration file '{configPath}' not found (also looked inside '{inputDir}').")


def validateJsonFile(jsonFilePath: str) -> dict:
    """
    Validates the provided input configuration json file and returns its content.

    @param jsonFilePath : Path to the input configuration JSON file.
    @return             : The configuration dictionary.
    @raise ConfigLoadError : If the file cannot be read or the configuration is invalid.
    """
    try:
        with open(jsonFilePath, "r") as f:
            config = json.load(f)
    except OSError as e:
        raise ConfigLoadError(f"'{jsonFilePath}': {e}") from e
    except ValueError as e:
        raise ConfigLoadError(f"'{jsonFilePath}': {e}") from e

    if not isinstance(config, dict):
        raise ConfigLoadError(f"'{jsonFilePath}': the configuration must be a JSON object.")

    input_type = config.get("type", "").lower()
    if input_type not in SUPPORTED_INPUT_TYPES:
        raise ConfigLoadError(
            f"Invalid type '{input_type}' in '{jsonFilePath}'. "
            f"Must be one of: {', '.join(repr(t) for t in SUPPORTED_INPUT_TYPES)}."
        )
    config["type"] = input_type

    # older configs used 'delimiter' / 'has_header'; the loaders read 'separator' / 'hasheader'
    if "delimiter" in config and "separator" not in config:
        config["separator"] = config["delimiter"]
    if "has_header" in config and "hasheader" not in config:
        config["hasheader"] = config["has_header"]

    if input_type in ("csv", "excel") and not config.get("file_path"):
        raise ConfigLoadError(f"Missing 'file_path' for {input_type} configuration in '{jsonFilePath}'.")

    if input_type == "excel" and config.get("cell_range") in ("", "None"):
        config["cell_range"] = None

    if input_type == "sqlite":
        missing = [key for key in ("connection_uri", "query") if not config.get(key)]
        if missing:
            raise ConfigLoadError(
                f"Missing {', '.join(repr(k) for k in missing)} for sqlite configuration in '{jsonFilePath}'."
            )

    return config
