import polars as pl

from source.bootstrap.connectors.aconnector import abstractConnector
from source.helpers.errors import NDJSONReadError


class NDJSONLoader(abstractConnector):
    """
    Loader for newline-delimited JSON (NDJSON, also known as JSON Lines /
    .jsonl): one JSON object per line. Both the "ndjson" and "jsonl" config
    types resolve to this loader.
    """

    def __init__(self, file_path: str):
        self.file_path = file_path

    def load(self, params: dict = None) -> pl.LazyFrame:
        """
        Opens an NDJSON file as a lazy scan, so downstream stages stream over
        it instead of materializing the whole file in memory.

        @param params : Unused; NDJSON needs no format options.
        @return       : A Polars LazyFrame backed by an NDJSON scan.
        @raise NDJSONReadError : If the file cannot be opened or its schema inferred.
        """
        try:
            lf = pl.scan_ndjson(self.file_path)
            # probe the schema now so an unreadable file fails here with
            # connector attribution instead of mid-pipeline
            lf.collect_schema()
            return lf
        except Exception as e:
            raise NDJSONReadError(f"'{self.file_path}': {e}") from e

    def readNDJSON(self) -> pl.DataFrame:
        """
        Reads an NDJSON file and returns a Polars DataFrame.

        @return : A Polars DataFrame.
        @raise NDJSONReadError : If the file cannot be read.
        """
        try:
            return pl.read_ndjson(self.file_path)

        except Exception as e:
            raise NDJSONReadError(f"'{self.file_path}': {e}") from e
