
from source.bootstrap.connectors.aconnector import abstractConnector
from source.bootstrap.connectors.csv_connector import CSVLoader
from source.bootstrap.connectors.excel import ExcelLoader
from source.bootstrap.connectors.ndjson_connector import NDJSONLoader
from source.bootstrap.connectors.parquet_connector import ParquetLoader
from source.bootstrap.connectors.sqlite_connector import SQLiteConnector
from source.helpers.errors import UnsupportedConnectorError


class connectorFactory:
    """
    Factory class to create connector instances based on the provided type.
    """

    @staticmethod
    def get_connector(connector_type: str, params: dict) -> abstractConnector:
        """
        Returns an instance of the requested connector type.

        @param connector_type : Type of connector (e.g., 'excel').
        @param params         : Parameters required for the connector.
        @return               : An instance of the requested connector.
        @raise UnsupportedConnectorError : If the connector type is unknown.
        """
        if connector_type.lower() == "excel":
            return ExcelLoader(params.get("file_path"))
        elif connector_type.lower() == "csv":
            return CSVLoader(params.get("file_path"))
        elif connector_type.lower() == "parquet":
            return ParquetLoader(params.get("file_path"))
        elif connector_type.lower() in ("ndjson", "jsonl"):
            return NDJSONLoader(params.get("file_path"))
        elif connector_type.lower() == "sqlite":
            # sqlite sources are fully described by the "connection_uri"/"query"
            # params handed to load(); the connector needs no constructor state.
            return SQLiteConnector()
        else:
            raise UnsupportedConnectorError(f"Unsupported connector type: {connector_type}")
