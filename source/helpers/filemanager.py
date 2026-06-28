import os
from typing import Union
from source.helpers.errors import errors, ErrorSeverity

errors.register("E007", "Failed to move file",               ErrorSeverity.ERROR)
errors.register("E008", "Failed to delete file",             ErrorSeverity.ERROR)
errors.register("E009", "Failed to create file",             ErrorSeverity.ERROR)
errors.register("E010", "Failed to create directory",        ErrorSeverity.ERROR)
errors.register("E011", "Failed to delete directory",        ErrorSeverity.ERROR)
errors.register("E012", "Failed to list files in directory", ErrorSeverity.ERROR)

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
        
    def deleteFile(cls, filePath: str) -> Union[errors, bool]:
        """
        Deletes a file at the specified filePath.
        @param filePath : The path to the file to be deleted.
        @return : True if the file was deleted successfully, or an error object if the deletion fails.
        """
        try:
            os.remove(filePath)
            return True
        except Exception as e:
            return errors("E008", details=str(e))
        
    def createFile(cls, filePath: str) -> Union[errors, bool]:
        """
        Creates a new file at the specified filePath.
        @param filePath : The path where the new file will be created.
        @return : True if the file was created successfully, or an error object if the creation fails.
        """
        try:
            with open(filePath, 'w') as f:
                pass
            return True
        except Exception as e:
            return errors("E009", details=str(e))
        
    def createDirectory(cls, dirPath: str) -> Union[errors, bool]:
        """
        Creates a new directory at the specified dirPath.
        @param dirPath : The path where the new directory will be created.
        @return : True if the directory was created successfully, or an error object if the creation fails.
        """
        try:
            os.makedirs(dirPath, exist_ok=True)
            return True
        except Exception as e:
            return errors("E010", details=str(e))
        
    def deleteDirectory(cls, dirPath: str) -> Union[errors, bool]:
        """
        Deletes a directory at the specified dirPath.
        @param dirPath : The path to the directory to be deleted.
        @return : True if the directory was deleted successfully, or an error object if the deletion fails.
        """
        try:
            os.rmdir(dirPath)
            return True
        except Exception as e:
            return errors("E011", details=str(e))
        
    def listFiles(cls, dirPath: str) -> Union[errors, list]:
        """
        Lists all files in the specified directory.
        @param dirPath : The path to the directory whose files will be listed.
        @return : A list of file names if successful, or an error object if the listing fails.
        """
        try:
            return os.listdir(dirPath)
        except Exception as e:
            return errors("E012", details=str(e))