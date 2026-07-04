import json
import os
import uuid

from yaml import SafeLoader, load

from source.bootstrap.connectors import SQLiteConnector
from source.helpers.errors import (
    ContextLoadError,
    ContextRegistrationError,
    DQEngineError,
    InputDirCreationError,
    InvalidRulesFileError,
    OutputDirCreationError,
    QueryExecutionError,
    RecordNotFoundError,
    WorkingDirCreationError,
)
from source.logger import configure_run, get_logger

_logger = get_logger("context")

_DB_COLUMNS = ("id", "clientName", "projectName", "workingDir", "inputDir", "outputDir", "rulesConfig", "runId")

class context:
    """
    This class is responsible for creating and writing context object.
    The context object contains all the parameters required for the execution of the project.
    @param clientName : the name of project owner
    @param workingDir : Working Directory
    @param inputDir : Input Directory
    @param outputDir : Results Directory
    @param rulesConfig : Rules Configuration path
    @param loaded : When True the context is being rebuilt from the database and
                    no directory creation or registration is performed.
    @param runId : The run id to reuse when loading an existing context.
    @raise DQEngineError : If any step of the context creation fails.
    """

    def __init__(self, clientName, projectName, workingDir, inputDir, outputDir, rulesConfig, loaded=False, runId=None) -> None:
        self.clientName = clientName
        self.projectName = projectName
        self.workingDir = workingDir
        self.inputDir = inputDir or os.path.join(workingDir, "input")
        self.outputDir = outputDir or os.path.join(workingDir, "output")
        self.rulesConfig = rulesConfig

        if loaded:
            self.runId = runId
            self.result = True
        else:
            self.runId = str(uuid.uuid4())
            self.result = self.__createContext()

    def __createContext(self) -> bool:
        """
        private
        Creates the context json object and writes it on the root of output directory.
        @return : True when every creation step succeeded.
        @raise DQEngineError : If any creation step fails.
        """
        contextObj = {
            "clientName": self.clientName,
            "projectName": self.projectName,
            "workingDir": self.workingDir,
            "inputDir": self.inputDir,
            "outputDir": self.outputDir,
            "rulesConfig": self.rulesConfig,
            "runId": self.runId
        }

        self.__createWorkingDir()
        self.__createInputDir()
        self.__createOutputDir()
        self.__verifyRules()
        self.__registerContextInDb()

        with open(f"{self.outputDir}/context.json", "w") as f:
            json.dump(contextObj, f, indent=4)

        _logger.info(f"Context created for client '{self.clientName}' (run {self.runId})")
        return True

    def __setRunId(self, runId: str) -> None:
        """
        private
        Sets the runId for the context object.
        @param runId : The runId to set.
        """
        self.runId = runId

    def getResult(self) -> bool:
        """
        public
        Returns the result of the context creation process.
        @return : True if the context was created successfully.
        """
        return self.result

    def __registerContextInDb(self) -> bool:
        """
        private
        Registers the context in the database.
        @return : True if the registration succeeded.
        @raise ContextRegistrationError : If the registration fails.
        """
        db = SQLiteConnector("DQEngine.db")
        try:
            db.connect()
            db.execute_query(
                "CREATE TABLE IF NOT EXISTS context "
                "(id TEXT PRIMARY KEY, client_name TEXT, project_name TEXT, working_dir TEXT, "
                "input_dir TEXT, output_dir TEXT, rules_config TEXT, run_id TEXT)"
            )
            db.execute_query(
                "INSERT INTO context (id,client_name, project_name, working_dir, input_dir, output_dir, rules_config, run_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (self.runId, self.clientName, self.projectName, self.workingDir, self.inputDir, self.outputDir, self.rulesConfig, self.runId)
            )
            return True
        except DQEngineError:
            raise
        except Exception as e:
            raise ContextRegistrationError(str(e)) from e
        finally:
            db.close()

    @classmethod
    def getContextByClientName(cls, clientName: str) -> list[dict]:
        """
        class method
        Retrieves all stored contexts for a given client from the database.
        @param clientName : The client name to look up.
        @return : List of context dicts (keys: id, clientName, projectName, workingDir, inputDir,
                  outputDir, rulesConfig, runId).
        @raise RecordNotFoundError : If no context exists for the client.
        @raise QueryExecutionError : If the lookup fails.
        """
        db = SQLiteConnector("DQEngine.db")
        try:
            db.connect()
            rows = db.execute_query(
                "SELECT * FROM context WHERE client_name = ?",
                (clientName,)
            )
            if not rows:
                raise RecordNotFoundError(f"No context found for client: {clientName}")
            return [dict(zip(_DB_COLUMNS, row)) for row in rows]
        except DQEngineError:
            raise
        except Exception as e:
            raise QueryExecutionError(str(e)) from e
        finally:
            db.close()

    @classmethod
    def load(cls, ctx_dict: dict) -> "context":
        """
        class method
        Configures the run logger from a context dict returned by getContextByClientName.
        Call this after the user has selected the desired context by index.

        @param ctx_dict : A context dict as returned by getContextByClientName.
        @return         : A context object.
        @raise ContextLoadError : If the context cannot be rebuilt from the dict.
        """
        try:
            configure_run(ctx_dict["outputDir"], ctx_dict["runId"])

            return context(
                clientName=ctx_dict["clientName"],
                projectName=ctx_dict["projectName"],
                workingDir=ctx_dict["workingDir"],
                inputDir=ctx_dict["inputDir"],
                outputDir=ctx_dict["outputDir"],
                rulesConfig=ctx_dict["rulesConfig"],
                loaded=True,
                runId=ctx_dict["runId"],
            )

        except DQEngineError:
            raise
        except Exception as e:
            raise ContextLoadError(str(e)) from e

    def __verifyRules(self) -> bool:
        """
        private
        Verifies the .yaml file containing rules if it is valid and with no errors.
        @return : True if the rules file is valid.
        @raise InvalidRulesFileError : If the rules file cannot be read or parsed.
        """
        try:
            with open(self.rulesConfig, "r") as f:
                load(f, Loader=SafeLoader)
            return True
        except Exception as e:
            raise InvalidRulesFileError(f"'{self.rulesConfig}': {e}") from e

    def __createWorkingDir(self) -> bool:
        """
        private
        Creates the working directory if it does not exist.
        @return : True if the directory was created successfully.
        @raise WorkingDirCreationError : If the creation fails.
        """
        try:
            os.makedirs(self.workingDir, exist_ok=True)
            return True
        except OSError as e:
            raise WorkingDirCreationError(f"'{self.workingDir}': {e}") from e

    def __createInputDir(self) -> bool:
        """
        private
        Creates the input directory if it does not exist.
        @return : True if the directory was created successfully.
        @raise InputDirCreationError : If the creation fails.
        """
        try:
            os.makedirs(self.inputDir, exist_ok=True)
            return True
        except OSError as e:
            raise InputDirCreationError(f"'{self.inputDir}': {e}") from e

    def __createOutputDir(self) -> bool:
        """
        private
        Creates the output directory if it does not exist.
        @return : True if the directory was created successfully.
        @raise OutputDirCreationError : If the creation fails.
        """
        try:
            os.makedirs(self.outputDir, exist_ok=True)
            return True
        except OSError as e:
            raise OutputDirCreationError(f"'{self.outputDir}': {e}") from e
