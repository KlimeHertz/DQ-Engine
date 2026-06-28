import json
import os
from yaml import SafeLoader, load
from source.helpers.errors import errors, ErrorSeverity
from source.logger import configure_run
from typing import Union
import uuid
from source.bootstrap.connectors import SQLiteConnector

errors.register("E001", "Invalid rules file",                     ErrorSeverity.ERROR)
errors.register("E002", "Failed to create working directory",      ErrorSeverity.ERROR)
errors.register("E003", "Failed to create input directory",       ErrorSeverity.ERROR)
errors.register("E004", "Failed to create output directory",      ErrorSeverity.ERROR)
errors.register("E016", "Failed to register context in database", ErrorSeverity.ERROR)
errors.register("E018", "No record found with the specified criteria", ErrorSeverity.ERROR)

_DB_COLUMNS = ("id", "clientName", "workingDir", "inputDir", "outputDir", "rulesConfig", "runId")

class context:    
    """
    This class is responsible for creating and writing context object.
    The context object contains all the parameters required for the execution of the project.
    @param clientName : the name of project owner
    @param workingDir : Working Directory
    @param inputDir : Input Directory
    @param outputDir : Results Directory
    @param rulesConfig : Rules Configuration path
    """
    
    def __init__(self, clientName, workingDir, inputDir, outputDir, rulesConfig, loaded=False) -> None:
        self.clientName = clientName
        self.workingDir = workingDir
        self.inputDir = inputDir or os.path.join(workingDir, "input")
        self.outputDir = outputDir or os.path.join(workingDir, "output")
        self.rulesConfig = rulesConfig
        self.error = None
        
        if not loaded:
            self.runId = str(uuid.uuid4())
            self.result = self.__createContext()
        
    def __createContext(self) -> Union[list[Union[errors, bool]], bool]:
        """
        private
        Creates the context json object and writes it on the root of output directory.
        """        
        contextObj = {
            "clientName": self.clientName,
            "workingDir": self.workingDir,
            "inputDir": self.inputDir,
            "outputDir": self.outputDir,
            "rulesConfig": self.rulesConfig,
            "runId": self.runId
        }
        
        self.error = [self.__createWorkingDir(), self.__createInputDir(), self.__createOutputDir(), self.__verifyRules()]
        
            
        if self.error == [True, True, True, True]:
            self.__registerContextInDb()
            
            with open(f"{self.outputDir}/context.json", "w") as f:
                json.dump(contextObj, f, indent=4)
            return True
        else:
            return self.error
        
    def __setRunId(self, runId: str) -> None:
        """
        private
        Sets the runId for the context object.
        @param runId : The runId to set.
        """
        self.runId = runId
        
    def getResult(self) -> Union[list[Union[errors, bool]], bool]:
        """
        public
        Returns the result of the context creation process.
        @return : True if the context was created successfully, or a list of error objects if any step fails.
        """
        return self.result
    
    def __registerContextInDb(self) -> Union[errors, bool]:
        try:
            db = SQLiteConnector("DQEngine.db")
            db.connect()
            db.execute_query(
                "CREATE TABLE IF NOT EXISTS context "
                "(id TEXT PRIMARY KEY, clientName TEXT, workingDir TEXT, "
                "inputDir TEXT, outputDir TEXT, rulesConfig TEXT, runId TEXT)"
            )
            db.execute_query(
                "INSERT INTO context (id, clientName, workingDir, inputDir, outputDir, rulesConfig, runId) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (self.runId, self.clientName, self.workingDir, self.inputDir, self.outputDir, self.rulesConfig, self.runId)
            )
            
            db.close()
            return True
        except Exception as e:
            return errors("E016", str(e))
        
    @classmethod
    def getContextByClientName(cls, clientName: str) -> Union[errors, list[dict]]:
        """
        class method
        Retrieves all stored contexts for a given client from the database.
        @param clientName : The client name to look up.
        @return : List of context dicts (keys: id, clientName, workingDir, inputDir,
                  outputDir, rulesConfig, runId), or an errors object on failure.
        """
        try:
            db = SQLiteConnector("DQEngine.db")
            db.connect()
            rows = db.execute_query(
                "SELECT * FROM context WHERE clientName = ?",
                (clientName,)
            )
            db.close()
            if not rows:
                return errors("E018", f"No context found for client: {clientName}")
            return [dict(zip(_DB_COLUMNS, row)) for row in rows]
        except Exception as e:
            return errors("E015", str(e))

    @classmethod
    def load(cls, ctx_dict: dict) -> Union[errors, "context"]:
        """
        class method
        Configures the run logger from a context dict returned by getContextByClientName.
        Call this after the user has selected the desired context by index.

        @param ctx_dict : A context dict as returned by getContextByClientName.
        @return         : A context object on success, or an errors object on failure.
        """
        try:
            configure_run(ctx_dict["outputDir"], ctx_dict["runId"])
            
            ctx = context(
                clientName=ctx_dict["clientName"],
                workingDir=ctx_dict["workingDir"],
                inputDir=ctx_dict["inputDir"],
                outputDir=ctx_dict["outputDir"],
                rulesConfig=ctx_dict["rulesConfig"]
            )
            
            ctx.__setRunId(ctx_dict["runId"])            
            return ctx
        
        except Exception as e:
            return errors("E018", str(e))

    def __verifyRules(self) -> Union[errors, bool]:
        """
        private
        Verifies the .yaml file containing rules if it is valid and with no errors.
        """
        try:
            with open(self.rulesConfig, "r") as f:
                rules = load(f, Loader=SafeLoader)
            return True
        except Exception as e:
            return errors("E001", str(e))
        
    def __createWorkingDir(self) -> Union[errors,bool]:
        """
        private
        Creates the working directory if it does not exist.
        @return : True if the directory was created successfully, or an errors object if the creation fails.
        """
        try:
            os.makedirs(self.workingDir, exist_ok=True)
            return True
        except Exception as e:
            return errors("E002", str(e))
        
    def __createInputDir(self) -> Union[errors,bool]:
        """
        private
        Creates the input directory if it does not exist.
        @return : True if the directory was created successfully, or an errors object if the creation fails.
        """
        try:
            os.makedirs(self.inputDir, exist_ok=True)
            return True
        except Exception as e:
            return errors("E003", str(e))
        
    def __createOutputDir(self) -> Union[errors,bool]:
        """
        private
        Creates the output directory if it does not exist.
        @return : True if the directory was created successfully, or an errors object if the creation fails.
        """
        try:
            os.makedirs(self.outputDir, exist_ok=True)
            return True
        except Exception as e:
            return errors("E004", str(e))