import json
import os
import uuid

from yaml import SafeLoader, load

from source.helpers.errors import (
    ContextRegistrationError,
    DQEngineError,
    InputDirCreationError,
    InvalidRulesFileError,
    OutputDirCreationError,
    WorkingDirCreationError,
)
from source.helpers.metadata_repository import MetadataRepository
from source.logger import get_logger

_logger = get_logger("context")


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

    def __init__(self, clientName, projectName, workingDir, inputDir, outputDir, rulesConfig,
                 loaded=False, runId=None) -> None:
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

    def newRun(self) -> str:
        """
        Starts a new run on this context. Every audit/profile invocation must
        call this so it gets its own run id — and therefore its own report,
        JSON results and log files — instead of overwriting the previous
        run's. The context's identity in the database (its original run_id
        column) is not touched.
        @return : The new run id.
        """
        self.runId = str(uuid.uuid4())
        return self.runId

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
        try:
            MetadataRepository().registerContext(
                id=self.runId,
                client_name=self.clientName,
                project_name=self.projectName,
                working_dir=self.workingDir,
                input_dir=self.inputDir,
                output_dir=self.outputDir,
                rules_config=self.rulesConfig,
                run_id=self.runId,
            )
            return True
        except DQEngineError:
            raise
        except Exception as e:
            raise ContextRegistrationError(str(e)) from e

    def __verifyRules(self) -> bool:
        """
        private
        Verifies the .yaml file containing rules if it is valid and with no errors.
        @return : True if the rules file is valid.
        @raise InvalidRulesFileError : If the rules file cannot be read or parsed.
        """
        try:
            with open(self.rulesConfig) as f:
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
