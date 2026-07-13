import polars as pl

from source.bootstrap.connectors.aconnector import abstractConnector
from source.helpers.errors import ParquetReadError


class ParquetLoader(abstractConnector):
    def __init__(self, file_path: str):
        self.file_path = file_path

    def load(self, params: dict = None) -> pl.LazyFrame:
        """
        Opens a Parquet file as a lazy scan, so downstream stages stream over
        it instead of materializing the whole file in memory.

        @param params : Unused; Parquet files are self-describing.
        @return       : A Polars LazyFrame backed by a Parquet scan.
        @raise ParquetReadError : If the file cannot be opened or its metadata read.
        """
        try:
            lf = pl.scan_parquet(self.file_path)
            # probe the schema now so an unreadable file fails here with
            # connector attribution instead of mid-pipeline
            lf.collect_schema()
            return lf
        except Exception as e:
            raise ParquetReadError(f"'{self.file_path}': {e}") from e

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
