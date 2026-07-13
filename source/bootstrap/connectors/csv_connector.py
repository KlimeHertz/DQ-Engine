import polars as pl

from source.bootstrap.connectors.aconnector import abstractConnector
from source.helpers.errors import CSVReadError


class CSVLoader(abstractConnector):
    def __init__(self, file_path: str):
        self.file_path = file_path

    def load(self, params: dict = None) -> pl.LazyFrame:
        """
        Opens a CSV file as a lazy scan, so downstream stages stream over it
        instead of materializing the whole file in memory.

        @param params : A dictionary containing parameters for loading the CSV file.
        @return       : A Polars LazyFrame backed by a CSV scan.
        @raise CSVReadError : If the file cannot be opened or its header parsed.
                              (Malformed rows deeper in the file surface at
                              collect time, in the consuming stage.)
        """
        hasheader = params.get("hasheader", True) if params else True
        separator = params.get("separator", ",") if params else ","

        try:
            lf = pl.scan_csv(self.file_path, has_header=hasheader, separator=separator)
            # probe the schema now: it forces the file open + header parse, so
            # an unreadable file fails here with connector attribution instead
            # of mid-pipeline at the first collect
            lf.collect_schema()
            return lf
        except Exception as e:
            raise CSVReadError(f"'{self.file_path}': {e}") from e

    def readCSV(self, hasheader: bool = True, separator: str = ",") -> pl.DataFrame:
        """
        Reads a CSV file and returns a Polars DataFrame.

        @param hasheader : When True the first row is treated as column names.
        @param separator  : The delimiter to use for separating values.
        @return           : A Polars DataFrame.
        @raise CSVReadError : If the file cannot be read.
        """
        try:
            return pl.read_csv(self.file_path, has_header=hasheader, separator=separator)

        except Exception as e:
            raise CSVReadError(f"'{self.file_path}': {e}") from e

    def readCSVMetaData(self, hasheader: bool = True, separator: str = ",") -> dict:
        """
        Reads a CSV file and returns metadata about the file.

        @param hasheader : When True the first row is treated as column names.
        @param separator  : The delimiter to use for separating values.
        @return           : A dictionary containing metadata.
        @raise CSVReadError : If the file cannot be read.
        """
        try:
            df = pl.read_csv(self.file_path, has_header=hasheader, separator=separator)
            metadata = {
                "num_rows": df.height,
                "num_columns": df.width,
                "columns": df.columns
            }
            return metadata

        except Exception as e:
            raise CSVReadError(f"'{self.file_path}': {e}") from e
