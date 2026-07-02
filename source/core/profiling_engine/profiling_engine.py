import polars as pl
from source.helpers.errors import errors, ErrorSeverity
from typing import Union

errors.register("E030", "Failed to profile data", ErrorSeverity.ERROR)

class profilingEngine:
    """
    Class to represent the profiling engine.
    """
    def __init__(self):
        self.z_scores = {}
    
    def profileData(self, data: pl.DataFrame) -> Union[dict, errors]:
        """
        Profiles the provided data.
        @param data : The data to profile.
        @return : A dictionary containing profiling results.
        """
        try:
            if data.height == 0:
                return errors("E030", "Cannot profile an empty DataFrame.")

            result = data.describe().to_dict(as_series=False)

            null_counts = data.null_count()
            result["statistic"].append("null_percentage")
            for col in data.columns:
                result[col].append(null_counts[col][0] / data.height * 100)

            result["statistic"].append("distinct_count")
            for col in data.columns:
                result[col].append(float(data[col].n_unique()))

            unique_count = float(data.is_unique().sum())
            result["statistic"].append("unique_count")
            for col in data.columns:
                result[col].append(unique_count)

            for col in data.columns:
                if data[col].dtype in [pl.Int64, pl.Float64]:
                    self.z_scores[col] = self.z_score(data, col)

            result["statistic"].append("outlier_count")
            for col in data.columns:
                if col in self.z_scores:
                    result[col].append(float((self.z_scores[col].abs() > 3).sum()))
                else:
                    result[col].append(None)

            return result
        except Exception as e:
            return errors("E030", f"Failed to profile data: {e}")
        
    def z_score(self, data: pl.DataFrame, columnName: str) -> Union[pl.Series, errors]:
        """
        Calculates the z-score for a specific column in the provided data.
        @param data : The data containing the column.
        @param columnName : The name of the column to calculate the z-score for.
        @return : A Series containing the z-scores of the specified column.
        """
        try:
            if columnName not in data.columns:
                return errors("E030", f"Column '{columnName}' does not exist in the data.")
            
            mean = data[columnName].mean()
            std_dev = data[columnName].std()
            z_scores = (data[columnName] - mean) / std_dev
            
            return z_scores
        except Exception as e:
            return errors("E030", f"Failed to calculate z-score: {e}")
        
    def outliersCount(self, data: pl.DataFrame, columnName: str, threshold: float = 3.0) -> Union[int, errors]:
        """
        Counts the number of outliers in a specific column based on z-score.
        @param data : The data containing the column.
        @param columnName : The name of the column to count outliers for.
        @param threshold : The z-score threshold to consider a value as an outlier (default is 3.0).
        @return : The count of outliers in the specified column.
        """
        try:
            if columnName not in data.columns:
                return errors("E030", f"Column '{columnName}' does not exist in the data.")
            
            if columnName not in self.z_scores:
                return errors("E030", f"No z-scores available for '{columnName}'. Call profileData first.")

            outliers_count = int((self.z_scores[columnName].abs() > threshold).sum())
            return outliers_count
        except Exception as e:
            return errors("E030", f"Failed to count outliers: {e}")