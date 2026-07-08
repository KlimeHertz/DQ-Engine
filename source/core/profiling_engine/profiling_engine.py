import polars as pl

from source.helpers.errors import DQEngineError, ProfilingError


class profilingEngine:
    """
    Class to represent the profiling engine.
    """
    def __init__(self):
        self.z_scores = {}

    def profileData(self, data: pl.DataFrame) -> dict:
        """
        Profiles the provided data.
        @param data : The data to profile.
        @return : A dictionary containing profiling results.
        @raise ProfilingError : If the DataFrame is empty or the profiling fails.
        """
        try:
            if data.height == 0:
                raise ProfilingError("Cannot profile an empty DataFrame.")

            result = data.describe().to_dict(as_series=False)

            null_counts = data.null_count()
            result["statistic"].append("null_percentage")
            for col in data.columns:
                result[col].append(null_counts[col][0] / data.height * 100)

            result["statistic"].append("distinct_count")
            for col in data.columns:
                result[col].append(float(data[col].n_unique()))

            # Dataset-level statistic: the number of fully-unique rows. It is
            # repeated for every column (the profile is column-oriented); the
            # per-column notion of uniqueness is "distinct_count" above.
            unique_row_count = float(data.is_unique().sum())
            result["statistic"].append("unique_row_count")
            for col in data.columns:
                result[col].append(unique_row_count)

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
        except DQEngineError:
            raise
        except Exception as e:
            raise ProfilingError(f"Failed to profile data: {e}") from e

    def z_score(self, data: pl.DataFrame, columnName: str) -> pl.Series:
        """
        Calculates the z-score for a specific column in the provided data.
        @param data : The data containing the column.
        @param columnName : The name of the column to calculate the z-score for.
        @return : A Series containing the z-scores of the specified column.
        @raise ProfilingError : If the column does not exist or the calculation fails.
        """
        try:
            if columnName not in data.columns:
                raise ProfilingError(f"Column '{columnName}' does not exist in the data.")

            mean = data[columnName].mean()
            std_dev = data[columnName].std()

            # A constant (or all-null) column has no spread: std is 0 or None, so
            # every z-score is 0 and there are no outliers. Guard against the
            # division producing NaN/inf.
            if not std_dev:
                return pl.Series(columnName, [0.0] * data.height)

            z_scores = (data[columnName] - mean) / std_dev

            return z_scores
        except DQEngineError:
            raise
        except Exception as e:
            raise ProfilingError(f"Failed to calculate z-score: {e}") from e

    def outliersCount(self, data: pl.DataFrame, columnName: str, threshold: float = 3.0) -> int:
        """
        Counts the number of outliers in a specific column based on z-score.
        @param data : The data containing the column.
        @param columnName : The name of the column to count outliers for.
        @param threshold : The z-score threshold to consider a value as an outlier (default is 3.0).
        @return : The count of outliers in the specified column.
        @raise ProfilingError : If the column does not exist, has no z-scores or the count fails.
        """
        try:
            if columnName not in data.columns:
                raise ProfilingError(f"Column '{columnName}' does not exist in the data.")

            if columnName not in self.z_scores:
                raise ProfilingError(f"No z-scores available for '{columnName}'. Call profileData first.")

            outliers_count = int((self.z_scores[columnName].abs() > threshold).sum())
            return outliers_count
        except DQEngineError:
            raise
        except Exception as e:
            raise ProfilingError(f"Failed to count outliers: {e}") from e
