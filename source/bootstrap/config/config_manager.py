from yaml import SafeLoader, load

from source.helpers.metadata_repository import MetadataRepository
from source.cli.context import context
from source.core.validation_engine.rules import parseRules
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
        Loads the .yaml config file from the input location contained in the
        context object and returns the parsed Rule objects. Any problem with a
        rule (unknown name, missing/unexpected parameters, unimplemented rule)
        fails here — at load time — with a message naming the rule.
        @return: list of parsed Rule objects
        @raise ConfigLoadError : If the config file cannot be read or parsed,
                                 or any rule is invalid.
        """
        try:
            with open(self._ctx.rulesConfig, "r") as f:
                config = load(f, Loader=SafeLoader) or {}
                self._config = config

            return parseRules(config.get("rules", []), source=self._ctx.rulesConfig)

        except DQEngineError:
            raise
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
        try:
            rows = MetadataRepository().loadContexts(clientName)
            if not rows:
                raise ContextNotFoundError(f"No context found for client: {clientName}")

            ctxs = {}
            for id, row in enumerate(rows):
                ctxs[id] = context(
                    clientName=clientName,
                    projectName=row["project_name"],
                    workingDir=row["working_dir"],
                    inputDir=row["input_dir"],
                    outputDir=row["output_dir"],
                    rulesConfig=row["rules_config"],
                    loaded=True,
                    runId=row["run_id"],
                )

            return ctxs

        except DQEngineError:
            raise
        except Exception as e:
            raise ContextLoadError(str(e)) from e
