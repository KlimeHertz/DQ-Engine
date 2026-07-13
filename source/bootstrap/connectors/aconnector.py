
from abc import ABC, abstractmethod


class abstractConnector(ABC):
    """
    Contract of every data-source connector.

    load(params) returns a polars LazyFrame: scan-capable sources (CSV,
    Parquet, NDJSON) return true scans so downstream stages stream over the
    data, while sources with no scan path (Excel, database queries) return an
    eagerly-loaded frame wrapped with .lazy() — those must fit in memory,
    which each connector documents.
    """

    @abstractmethod
    def load(self, params : dict):
        pass
