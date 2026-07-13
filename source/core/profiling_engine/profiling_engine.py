import polars as pl

from source.core.polars_compat import collectStreaming, toLazy
from source.core.profiling_engine.types import ColumnProfile, DatasetProfile
from source.helpers.errors import DQEngineError, ProfilingError


class profilingEngine:
    """
    Class to represent the data profiling engine.
    """
    # z-scores beyond this threshold count as outliers in the profile
    OUTLIER_Z = 3.0

    def __init__(self):
        self.z_scores = {}

    def profileData(self, data) -> DatasetProfile:
        """
        Profiles the provided data in a single lazy aggregation pass, collected
        with the streaming engine — the dataset never has to fit in memory.

        Statistics per column: non-null count, null count/percentage, distinct
        count, and for numeric columns mean/std/min/quantiles/max plus the
        |z| > 3 outlier count (0 for constant columns). Boolean columns report
        their mean (share of True) and 0/1 min/max; temporal and string
        columns report min/max only.

        @param data : The data to profile — a DataFrame or LazyFrame.
        @return : The DatasetProfile.
        @raise ProfilingError : If the data is empty or the profiling fails.
        """
        try:
            lf = toLazy(data)
            schema = lf.collect_schema()
            names = schema.names()
            if not names:
                raise ProfilingError("Cannot profile an empty DataFrame.")

            expressions = [
                pl.len().alias("__row_count"),
                # rows that are fully unique across all columns; the per-column
                # notion of uniqueness is each column's distinct_count.
                # Computed over a 64-bit row hash so the working set stays
                # fixed-width and streams (direct struct is_unique materializes
                # whole rows: measured 3.6 GB vs 0.86 GB on a 10M-row CSV); the
                # 64-bit collision probability (~n²/2⁶⁵) is negligible for a
                # profile statistic.
                pl.struct(pl.all()).hash().is_unique().sum().alias("__unique_row_count"),
            ]
            for name in names:
                expressions.extend(self.__columnExpressions(name, schema[name]))

            stats = collectStreaming(lf.select(expressions)).row(0, named=True)

            row_count = stats["__row_count"]
            if row_count == 0:
                raise ProfilingError("Cannot profile an empty DataFrame.")

            columns = {}
            for name in names:
                def stat(suffix, name=name):
                    return stats.get(f"{name}::{suffix}")

                null_count = stat("null_count")
                outlier_count = stat("outlier_count")
                columns[name] = ColumnProfile(
                    name=name,
                    dtype=str(schema[name]),
                    count=stat("count"),
                    null_count=null_count,
                    null_percentage=null_count / row_count * 100,
                    distinct_count=stat("distinct_count"),
                    mean=stat("mean"),
                    std=stat("std"),
                    min=stat("min"),
                    q25=stat("q25"),
                    median=stat("median"),
                    q75=stat("q75"),
                    max=stat("max"),
                    outlier_count=float(outlier_count) if outlier_count is not None else None,
                )

            return DatasetProfile(
                row_count=row_count,
                unique_row_count=float(stats["__unique_row_count"]),
                columns=columns,
            )
        except DQEngineError:
            raise
        except Exception as e:
            raise ProfilingError(f"Failed to profile data: {e}") from e

    def __columnExpressions(self, name: str, dtype: pl.DataType) -> list:
        """
        private
        Builds the aggregation expressions of one column, aliased "name::stat".
        """
        c = pl.col(name)
        expressions = [
            c.count().cast(pl.Float64).alias(f"{name}::count"),
            c.null_count().cast(pl.Float64).alias(f"{name}::null_count"),
            c.n_unique().cast(pl.Float64).alias(f"{name}::distinct_count"),
        ]
        if dtype.is_numeric():
            expressions.extend([
                c.mean().cast(pl.Float64).alias(f"{name}::mean"),
                c.std().cast(pl.Float64).alias(f"{name}::std"),
                c.min().alias(f"{name}::min"),
                c.quantile(0.25).alias(f"{name}::q25"),
                c.quantile(0.5).alias(f"{name}::median"),
                c.quantile(0.75).alias(f"{name}::q75"),
                c.max().alias(f"{name}::max"),
            ])
            # the profile's outlier notion matches z_score(): |z| > 3, and a
            # constant column (std 0 or undefined) has zero outliers
            if dtype in (pl.Int64, pl.Float64):
                expressions.append(
                    pl.when((c.std() == 0) | c.std().is_null())
                      .then(0)
                      .otherwise((((c - c.mean()) / c.std()).abs() > self.OUTLIER_Z).sum())
                      .alias(f"{name}::outlier_count")
                )
        elif dtype == pl.Boolean:
            # mean = share of True; 0/1 bounds, matching describe()'s output
            expressions.extend([
                c.mean().cast(pl.Float64).alias(f"{name}::mean"),
                c.cast(pl.Float64).min().alias(f"{name}::min"),
                c.cast(pl.Float64).max().alias(f"{name}::max"),
            ])
        else:
            # strings, temporals, everything orderable: bounds only
            expressions.extend([
                c.min().alias(f"{name}::min"),
                c.max().alias(f"{name}::max"),
            ])
        return expressions

    def z_score(self, data: pl.DataFrame, columnName: str) -> pl.Series:
        """
        Calculates the z-score of a specific column in the data.
        @param data : The data containing the column.
        @param columnName : The name of the column to calculate the z-score for.
        @return : A Polars Series containing the z-scores; all zeros when the
                  standard deviation is 0 or undefined (constant column).
        @raise ProfilingError : If the column does not exist or the calculation fails.
        """
        try:
            if columnName not in data.columns:
                raise ProfilingError(f"Column '{columnName}' does not exist in the data.")

            mean = data[columnName].mean()
            std_dev = data[columnName].std()

            # a constant column has no spread: define every z-score as 0 so
            # downstream outlier counts are 0 instead of NaN/inf
            if std_dev is None or std_dev == 0:
                return pl.zeros(len(data[columnName]), eager=True)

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
                raise ProfilingError(f"No z-scores available for '{columnName}'. Call z_score first.")

            outliers_count = int((self.z_scores[columnName].abs() > threshold).sum())
            return outliers_count
        except DQEngineError:
            raise
        except Exception as e:
            raise ProfilingError(f"Failed to count outliers: {e}") from e
