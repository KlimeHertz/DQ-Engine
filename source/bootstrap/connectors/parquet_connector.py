import polars as pl

from source.bootstrap.connectors.aconnector import abstractConnector
from source.helpers.errors import ParquetReadError


class ParquetLoader(abstractConnector):
    def __init__(self, file_path: str):
        self.file_path = file_path

    def load(self, params: dict = None) -> pl.DataFrame:
        """
        Loads a Parquet file and returns a Polars DataFrame.

        @param params : Unused; Parquet files are self-describing.
        @return       : A Polars DataFrame.
        @raise ParquetReadError : If the file cannot be read.
        """
        return self.readParquet()

    def readParquet(self) -> pl.DataFrame:
        """
        Reads a Parquet file and returns a Polars DataFrame.

        @return : A Polars DataFrame.
        @raise ParquetReadError : If the file cannot be read.
        """
        try:
            return pl.read_parquet(self.file_path)

        except Exception as e:
            raise ParquetReadError(f"'{self.file_path}': {e}") from e
