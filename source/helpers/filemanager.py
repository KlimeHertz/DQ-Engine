import os
from typing import Union
from source.helpers.errors import errors

class fileManager:
    def __init__(self):
        pass
    
    @classmethod
    def moveFile(cls, sourcePath: str, destinationPath: str) -> Union[errors, bool]:
        """
        Moves a file from sourcePath to destinationPath.
        @param sourcePath : The path to the source file.
        @param destinationPath : The path to the destination file.
        @return : True if the file was moved successfully, or an error object if the move fails.
        """
        try:
            os.rename(sourcePath, destinationPath)
            return True
        except Exception as e:
            return errors("E007", details=str(e))