from source.helpers.errors import errors, ErrorSeverity
from typing import Union
import polars as pl

errors.register("E019", "Failed to read CSV file", ErrorSeverity.ERROR)


class CSVLoader:
    def __init__(self, file_path: str):
        self.file_path = file_path

    def readCSV(self, hasheader: bool = True, separator: str = ",") -> Union[errors, pl.DataFrame]:
        """
        Reads a CSV file and returns a Polars DataFrame.

        @param hasheader : When True the first row is treated as column names.
        @param separator  : The delimiter to use for separating values.
        @return           : A Polars DataFrame, or an errors object on failure.
        """
        try:
            return pl.read_csv(self.file_path, has_header=hasheader, sep=separator)

        except Exception as e:
            return errors("E019", str(e))
        
    def readCSVMetaData(self, hasheader: bool = True, separator: str = ",") -> Union[errors, dict]:
        """
        Reads a CSV file and returns metadata about the file.

        @param hasheader : When True the first row is treated as column names.
        @param separator  : The delimiter to use for separating values.
        @return           : A dictionary containing metadata, or an errors object on failure.
        """
        try:
            df = pl.read_csv(self.file_path, has_header=hasheader, sep=separator)
            metadata = {
                "num_rows": df.height,
                "num_columns": df.width,
                "columns": df.columns
            }
            return metadata

        except Exception as e:
            return errors("E019", str(e))