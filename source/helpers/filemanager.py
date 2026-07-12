import json
import os

from source.helpers.errors import (
    ConfigLoadError,
    DirectoryCreateError,
    DirectoryDeleteError,
    DirectoryListError,
    FileCreateError,
    FileDeleteError,
    FileMoveError,
)

SUPPORTED_INPUT_TYPES = ("csv", "excel", "parquet", "ndjson", "jsonl", "sqlite")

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

    @classmethod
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

    @classmethod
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

    @classmethod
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

    @classmethod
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

    @classmethod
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

    @staticmethod
    def resolveConfigPath(configPath: str, inputDir: str) -> str:
        """
        Resolves the configuration file path: used as provided when it points to an
        existing file, otherwise looked up inside the context input folder.

        @param configPath : Path to the configuration file as given on the command line.
        @param inputDir   : The input folder of the selected context.
        @return           : The path of an existing configuration file.
        @raise ConfigLoadError : If the file cannot be found in either location.
        """
        if os.path.isfile(configPath):
            return configPath

        candidate = os.path.join(inputDir, configPath)
        if os.path.isfile(candidate):
            return candidate

        raise ConfigLoadError(f"Configuration file '{configPath}' not found (also looked inside '{inputDir}').")

    @staticmethod
    def validateJsonFile(jsonFilePath: str) -> dict:
        """
        Validates the provided input configuration json file and returns its content.

        @param jsonFilePath : Path to the input configuration JSON file.
        @return             : The configuration dictionary.
        @raise ConfigLoadError : If the file cannot be read or the configuration is invalid.
        """
        try:
            with open(jsonFilePath) as f:
                config = json.load(f)
        except OSError as e:
            raise ConfigLoadError(f"'{jsonFilePath}': {e}") from e
        except ValueError as e:
            raise ConfigLoadError(f"'{jsonFilePath}': {e}") from e

        if not isinstance(config, dict):
            raise ConfigLoadError(f"'{jsonFilePath}': the configuration must be a JSON object.")

        input_type = config.get("type", "").lower()
        if input_type not in SUPPORTED_INPUT_TYPES:
            raise ConfigLoadError(
                f"Invalid type '{input_type}' in '{jsonFilePath}'. "
                f"Must be one of: {', '.join(repr(t) for t in SUPPORTED_INPUT_TYPES)}."
            )
        config["type"] = input_type
        # "jsonl" is an alias: both spell newline-delimited JSON
        if input_type == "jsonl":
            config["type"] = input_type = "ndjson"

        # older configs used 'delimiter' / 'has_header'; the loaders read 'separator' / 'hasheader'
        if "delimiter" in config and "separator" not in config:
            config["separator"] = config["delimiter"]
        if "has_header" in config and "hasheader" not in config:
            config["hasheader"] = config["has_header"]

        if input_type in ("csv", "excel", "parquet", "ndjson") and not config.get("file_path"):
            raise ConfigLoadError(f"Missing 'file_path' for {input_type} configuration in '{jsonFilePath}'.")

        if input_type == "excel" and config.get("cell_range") in ("", "None"):
            config["cell_range"] = None

        if input_type == "sqlite":
            missing = [key for key in ("connection_uri", "query") if not config.get(key)]
            if missing:
                raise ConfigLoadError(
                    f"Missing {', '.join(repr(k) for k in missing)} for sqlite configuration in '{jsonFilePath}'."
                )

        return config
