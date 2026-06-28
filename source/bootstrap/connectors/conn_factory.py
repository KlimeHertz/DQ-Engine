from source.bootstrap.connectors.excel import ExcelLoader
from source.bootstrap.connectors.csv import CSVLoader
from source.bootstrap.connectors.sqllite import SQLiteConnector
from source.helpers.errors import errors, ErrorSeverity
from typing import Union

errors.register("E020", "Unsupported connector type", ErrorSeverity.ERROR)

class connectorFactory:
    """
    Factory class to create connector instances based on the provided type.
    """

    @staticmethod
    def get_connector(connector_type: str, params: dict) -> Union[ExcelLoader, CSVLoader, SQLiteConnector, errors]:
        """
        Returns an instance of the requested connector type.

        @param connector_type : Type of connector (e.g., 'excel').
        @param params         : Parameters required for the connector.
        @return               : An instance of the requested connector.
        """
        if connector_type.lower() == "excel":
            return ExcelLoader(params.get("file_path"))
        elif connector_type.lower() == "csv":
            return CSVLoader(params.get("file_path"))
        elif connector_type.lower() == "sqlite":
            return SQLiteConnector(params.get("file_path"))
        else:
            return errors("E020", f"Unsupported connector type: {connector_type}")