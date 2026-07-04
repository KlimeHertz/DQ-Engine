import os

from source.helpers.errors import (
    DirectoryCreateError,
    DirectoryDeleteError,
    DirectoryListError,
    FileCreateError,
    FileDeleteError,
    FileMoveError,
)


class fileManager:
    def __init__(self):
        pass

    @classmethod
    def moveFile(cls, sourcePath: str, destinationPath: str) -> bool:
        """
        Moves a file from sourcePath to destinationPath.
        @param sourcePath : The path to the source file.
        @param destinationPath : The path to the destination file.
        @return : True if the file was moved successfully.
        @raise FileMoveError : If the move fails.
        """
        try:
            os.rename(sourcePath, destinationPath)
            return True
        except OSError as e:
            raise FileMoveError(f"'{sourcePath}' -> '{destinationPath}': {e}") from e

    def deleteFile(cls, filePath: str) -> bool:
        """
        Deletes a file at the specified filePath.
        @param filePath : The path to the file to be deleted.
        @return : True if the file was deleted successfully.
        @raise FileDeleteError : If the deletion fails.
        """
        try:
            os.remove(filePath)
            return True
        except OSError as e:
            raise FileDeleteError(f"'{filePath}': {e}") from e

    def createFile(cls, filePath: str) -> bool:
        """
        Creates a new file at the specified filePath.
        @param filePath : The path where the new file will be created.
        @return : True if the file was created successfully.
        @raise FileCreateError : If the creation fails.
        """
        try:
            with open(filePath, 'w'):
                pass
            return True
        except OSError as e:
            raise FileCreateError(f"'{filePath}': {e}") from e

    def createDirectory(cls, dirPath: str) -> bool:
        """
        Creates a new directory at the specified dirPath.
        @param dirPath : The path where the new directory will be created.
        @return : True if the directory was created successfully.
        @raise DirectoryCreateError : If the creation fails.
        """
        try:
            os.makedirs(dirPath, exist_ok=True)
            return True
        except OSError as e:
            raise DirectoryCreateError(f"'{dirPath}': {e}") from e

    def deleteDirectory(cls, dirPath: str) -> bool:
        """
        Deletes a directory at the specified dirPath.
        @param dirPath : The path to the directory to be deleted.
        @return : True if the directory was deleted successfully.
        @raise DirectoryDeleteError : If the deletion fails.
        """
        try:
            os.rmdir(dirPath)
            return True
        except OSError as e:
            raise DirectoryDeleteError(f"'{dirPath}': {e}") from e

    def listFiles(cls, dirPath: str) -> list:
        """
        Lists all files in the specified directory.
        @param dirPath : The path to the directory whose files will be listed.
        @return : A list of file names.
        @raise DirectoryListError : If the listing fails.
        """
        try:
            return os.listdir(dirPath)
        except OSError as e:
            raise DirectoryListError(f"'{dirPath}': {e}") from e
