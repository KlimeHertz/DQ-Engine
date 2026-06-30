import polars as pl
from source.helpers.errors import errors, ErrorSeverity
from typing import Union

errors.register("E030", "Failed to profile data", ErrorSeverity.ERROR)

class profilingEngine:
    """
    Class to represent the profiling engine.
    """
    def __init__(self):
        pass
    
    def profileData(self, data: pl.DataFrame) -> Union[dict, errors]:
        """
        Profiles the provided data.
        @param data : The data to profile.
        @return : A dictionary containing profiling results.
        """
        try:
            profile = data.describe()
            return profile.to_dict()
        except Exception as e:
            return errors("E030", f"Failed to profile data: {e}")
        
    def getColumnStats(self, data: pl.DataFrame, columnName: str) -> Union[dict, errors]:
        """
        Gets the statistics of a specific column in the provided data.
        @param data : The data containing the column.
        @param columnName : The name of the column to get statistics for.
        @return : A dictionary containing the statistics of the specified column.
        """
        try:
            if columnName not in data.columns:
                return errors("E030", f"Column '{columnName}' does not exist in the data.")
            
            
            return columnStats.to_dict()
        except Exception as e:
            return errors("E030", f"Failed to get column stats: {e}")