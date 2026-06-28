import json
import os
from yaml import SafeLoader, load
from source.helpers.errors import errors
from typing import Union
import uuid
from source.bootstrap.connectors import SQLiteConnector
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
    
    def __init__(self, clientName, workingDir, inputDir, outputDir, rulesConfig) -> None:
        self.clientName = clientName
        self.workingDir = workingDir
        self.inputDir = inputDir or os.path.join(workingDir, "input")
        self.outputDir = outputDir or os.path.join(workingDir, "output")
        self.rulesConfig = rulesConfig
        self.runId = str(uuid.uuid4())
        self.error = None

        self.result = self.__createContext()
        
    def __createContext(self) -> Union[list[Union[errors, bool]], bool]:
        """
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
        
    def getResult(self) -> Union[list[Union[errors, bool]], bool]:
        """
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

    def __verifyRules(self) -> Union[errors, bool]:
        """
        Verifies the .yaml file containing rules if it is valid and with no errors.
        """
        try:
            with open(self.rulesConfig, "r") as f:
                rules = load(f, Loader=SafeLoader)
            return True
        except Exception as e:
            return errors("E001", str(e))
        
    def __createWorkingDir(self) -> Union[errors,bool]:
        try:
            os.makedirs(self.workingDir, exist_ok=True)
            return True
        except Exception as e:
            return errors("E002", str(e))
        
    def __createInputDir(self) -> Union[errors,bool]:
        try:
            os.makedirs(self.inputDir, exist_ok=True)
            return True
        except Exception as e:
            return errors("E003", str(e))
        
    def __createOutputDir(self) -> Union[errors,bool]:
        try:
            os.makedirs(self.outputDir, exist_ok=True)
            return True
        except Exception as e:
            return errors("E004", str(e))