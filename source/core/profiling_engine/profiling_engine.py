import polars as pl

from source.core.profiling_engine.types import ColumnProfile, DatasetProfile
from source.helpers.errors import DQEngineError, ProfilingError


class profilingEngine:
    """
    Class to represent the profiling engine.
    """
    def __init__(self):
        self.z_scores = {}

    def profileData(self, data: pl.DataFrame) -> DatasetProfile:
        """
        Profiles the provided data. describe() stays internal to this engine —
        consumers get a DatasetProfile with one ColumnProfile per column.
        @param data : The data to profile.
        @return : The DatasetProfile of the data.
        @raise ProfilingError : If the DataFrame is empty or the profiling fails.
        """
        try:
            if data.height == 0:
                raise ProfilingError("Cannot profile an empty DataFrame.")

            described = data.describe().to_dict(as_series=False)
            index = {name: i for i, name in enumerate(described["statistic"])}
            null_counts = data.null_count()

            for col in data.columns:
                if data[col].dtype in [pl.Int64, pl.Float64]:
                    self.z_scores[col] = self.z_score(data, col)

            columns = {}
            for col in data.columns:
                values = described[col]

                def stat(name, values=values):
                    return values[index[name]] if name in index else None

                outlier_count = None
                if col in self.z_scores:
                    outlier_count = float((self.z_scores[col].abs() > 3).sum())

                columns[col] = ColumnProfile(
                    name=col,
                    dtype=str(data[col].dtype),
                    count=stat("count"),
                    null_count=stat("null_count"),
                    null_percentage=null_counts[col][0] / data.height * 100,
                    distinct_count=float(data[col].n_unique()),
                    mean=stat("mean"),
                    std=stat("std"),
                    min=stat("min"),
                    q25=stat("25%"),
                    median=stat("50%"),
                    q75=stat("75%"),
                    max=stat("max"),
                    outlier_count=outlier_count,
                )

            return DatasetProfile(
                row_count=data.height,
                # rows that are fully unique across all columns; the per-column
                # notion of uniqueness is each column's distinct_count
                unique_row_count=float(data.is_unique().sum()),
                columns=columns,
            )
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
