from yaml import SafeLoader, load

from source.bootstrap.connectors.sqlite_connector import SQLiteConnector
from source.helpers.db_path import getDatabasePath
from source.cli.context import context
from source.helpers.errors import (
    ConfigLoadError,
    ContextLoadError,
    ContextNotFoundError,
    DQEngineError,
)


class config_manager:
    def __init__(self, ctx: context):
        self._config = {}
        self._ctx = ctx

    def loadRulesConfig(self) -> list:
        """
        Loads the .yaml config file from the input location contained in the context object and returns the rules object.
        @return: list of rules
        @raise ConfigLoadError : If the config file cannot be read or parsed.
        """
        try:
            with open(self._ctx.rulesConfig, "r") as f:
                config = load(f, Loader=SafeLoader) or {}
                self._config = config

            rules = config.get("rules", [])
            return rules

        except Exception as e:
            raise ConfigLoadError(f"'{self._ctx.rulesConfig}': {e}") from e


class contextLoader:
    """
    This class is responsible for loading the context of the application, including configurations and settings.
    """
    def __init__(self, clientName: str):
        self._clientName = clientName

    @classmethod
    def loadContext(cls, clientName: str) -> dict[int, context]:
        """
        Loads the context for the application.
        @param clientName: The name of the project owner.
        @return: A dictionary mapping an index to each stored context object.
        @raise ContextNotFoundError : If no context exists for the client.
        @raise ContextLoadError : If the contexts cannot be loaded.
        """
        db_connector = SQLiteConnector(getDatabasePath())
        db_connector.connect()

        db_query = """
        SELECT project_name, working_dir, input_dir, output_dir, rules_config, run_id from context WHERE client_name = :client_name
        """

        try:
            rows = db_connector.execute_query(db_query, {"client_name": clientName})
            if not rows:
                raise ContextNotFoundError(f"No context found for client: {clientName}")

            ctxs  = {}
            id = 0
            for row in rows:
                ctx = context(
                    clientName=clientName,
                    projectName=row[0],
                    workingDir=row[1],
                    inputDir=row[2],
                    outputDir=row[3],
                    rulesConfig=row[4],
                    loaded=True,
                    runId=row[5],
                )
                ctxs[id] = ctx
                id += 1

            return ctxs

        except DQEngineError:
            raise
        except Exception as e:
            raise ContextLoadError(str(e)) from e

        finally:
            db_connector.close()
