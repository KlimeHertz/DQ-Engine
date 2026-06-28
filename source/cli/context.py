import json
import os
from yaml import Loader, load, dump
from source.helpers.errors import errors
from typing import Union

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
    
    def __init__(self, clientName, workingDir, inputDir, outputDir, rulesConfig) -> Union[list[Union[errors, bool]], bool]:
        self.clientName = clientName
        self.workingDir = workingDir
        self.inputDir = inputDir
        self.outputDir = outputDir
        self.rulesConfig = rulesConfig
        
        if outputDir is None:
            self.outputDir = os.path.join(workingDir, "output")
            
        if inputDir is None:
            self.inputDir = os.path.join(workingDir, "input")
            
        return self.__createContext()
        
    def __createContext(self) -> Union[list[Union[errors, bool]], bool]:
        """
        Creates the context json object and writes it on the root of output directory.
        """
        self.error = None
        contextObj = {
            "clientName": self.clientName,
            "workingDir": self.workingDir,
            "inputDir": self.inputDir,
            "outputDir": self.outputDir,
            "rulesConfig": self.rulesConfig
        }
        
        self.error = [self.__createWorkingDir(), self.__createInputDir(), self.__createOutputDir(), self.__verifyRules()]

        
        with open(f"{self.outputDir}/context.json", "w") as f:
            json.dump(contextObj, f, indent=4)
            
        if self.error == [True, True, True, True]:
            return True
        else:
            return self.error
            
    def __verifyRules(self) -> Union[errors, bool]:
        """
        Verifies the .yaml file containing rules if it is valid and with no errors.
        """
        try:
            with open(self.rulesConfig, "r") as f:
                rules = load(f, Loader=Loader)
            return True
        except Exception as e:
            return errors("E001")
        
    def __createWorkingDir(self) -> Union[errors,bool]:
        try:
            os.makedirs(self.workingDir, exist_ok=True)
            return True
        except Exception as e:
            return errors("E002")
        
    def __createInputDir(self) -> Union[errors,bool]:
        try:
            os.makedirs(self.inputDir, exist_ok=True)
            return True
        except Exception as e:
            return errors("E003")
        
    def __createOutputDir(self) -> Union[errors,bool]:
        try:
            os.makedirs(self.outputDir, exist_ok=True)
            return True
        except Exception as e:
            return errors("E004")