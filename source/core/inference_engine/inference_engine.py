from typing import NamedTuple

import polars as pl

from source.core.inference_engine.types import InferredColumn, schemaConstraint, schemaFormats
from source.core.polars_compat import collectStreaming, toLazy
from source.core.profiling_engine import profilingEngine
from source.helpers.errors import DQEngineError, InferenceError


class inferedColumnType(NamedTuple):
    """
    TypedTuple to represent the results of the inference engine for a single column.
    """
    type: pl.DataType
    confidence: float
    comment: str
    total_count: int
    valid_count: int

class InferenceEngine:

    def __init__(self, data: pl.DataFrame, threshold: float = 0.9):
        self.data = data
        self.threshold = threshold
        self.nullString = ["", "null", "none", "nan", "na", "n/a", "-"]
        # Candidates are tried in this fixed order and the first one whose score
        # meets the threshold wins. Narrower types come first, so e.g. a column
        # of "1"/"0" values is typed Int64 (Boolean, listed later, would also
        # match); String is last as it matches everything.
        self.inferanceCandidates = [
            pl.Int64,
            pl.Float64,
            pl.Boolean,
            pl.Date,
            pl.Datetime,
            pl.String,
        ]
        self.samples = self.__sampleData(data)

    def __sampleData(self, data: pl.DataFrame, sampleSize: int = 1000) -> pl.DataFrame:
        """
        Samples the data to reduce the amount of data to process.
        @param data : The data to sample.
        @param sampleSize : The number of rows to sample from the data.
        @return : A sampled DataFrame.
        """
        if data.height > sampleSize:
            return data.sample(n=sampleSize)
        return data

    def inferSchema(self, data: pl.DataFrame) -> dict:
        """
        Infers the schema of the provided data. Large datasets are sampled
        (1000 rows) before inference, so total_count/valid_count refer to the
        sampled rows.
        @param data : The data to infer the schema from.
        @return : A dictionary mapping each column to its InferredColumn.
        @raise InferenceError : If the data is empty or the schema inference fails.
        """

        try:
            if data.height == 0:
                raise InferenceError("Cannot infer the schema of an empty DataFrame.")

            sample = self.__sampleData(data)

            schema = {}
            for column in sample.columns:
                column_inference = self.__inferColumn(sample, column)

                schema[column] = InferredColumn(
                    type=str(column_inference.type),
                    confidence=column_inference.confidence,
                    comment=column_inference.comment,
                    total_count=column_inference.total_count,
                    valid_count=column_inference.valid_count,
                )

            return schema
        except DQEngineError:
            raise
        except Exception as e:
            raise InferenceError(f"Failed to infer schema: {e}") from e


    def inferSemanticTypes(self, data: pl.DataFrame, inferedSchema: dict) -> dict:
        """
        Infers the semantic types of the provided data. Large datasets are
        sampled (1000 rows) before the per-format regex scans, consistent with
        inferSchema's sampling.
        @param data : The data to infer the semantic types from.
        @return : A dictionary containing the inferred semantic types.
        @raise InferenceError : If the semantic type inference fails.
        """
        try:
            data = self.__sampleData(data)
            for column in data.columns:
                # Semantic types only make sense for text columns.
                if inferedSchema[column].type not in ["String"]:
                    continue

                col_series = data[column].cast(pl.String, strict=False).str.strip_chars()
                valid_mask = col_series.is_not_null() & ~col_series.is_in(self.nullString)
                valid_values = col_series.filter(valid_mask)
                total_valid = valid_values.len()
                if total_valid == 0:
                    continue

                accuracies = {}
                for schema_type, regex in schemaFormats.items():
                    match_count = int(valid_values.str.contains(regex).sum())
                    accuracies[schema_type] = match_count / total_valid

                best_type = max(accuracies, key=accuracies.get)
                if accuracies[best_type] >= self.threshold:
                    inferedSchema[column].semantic_type = best_type

            return inferedSchema
        except DQEngineError:
            raise
        except Exception as e:
            raise InferenceError(f"Failed to infer semantic types: {e}") from e

    def inferConstraints(self, data, inferedSchema: dict, threshold: float = 0.9,
                         profile: dict = None, row_count: int = None) -> tuple[dict, dict]:
        """
        Infers the constraints of the provided data in one aggregation pass,
        streamed over the full dataset (DataFrame or LazyFrame input).
        @param data : The data to infer the constraints from.
        @param inferedSchema : The inferred schema of the data.
        @param threshold : The confidence threshold for inferring constraints.
        @param profile : An already-computed profile of the data; when given,
                         the internal re-profiling is skipped (the audit
                         pipeline profiles once and passes it in).
        @param row_count : The dataset's row count; when omitted it is
                           computed with one extra streaming pass.
        @return : A tuple containing the profile and a dictionary of inferred constraints.
        @raise InferenceError : If the constraint inference fails.
        """
        try:
            if profile is None:
                profile = profilingEngine().profileData(data)
            lf = toLazy(data)
            names = lf.collect_schema().names()
            rowCount = row_count if row_count is not None \
                else collectStreaming(lf.select(pl.len())).item()
            expressions = []

            for column in names:
                expressions.extend([
                    pl.col(column).null_count().alias(f"{column}_null_count"),
                    pl.col(column).n_unique().alias(f"{column}_unique_count"),
                ])
                if inferedSchema[column].type in ["String"]:
                    c = pl.col(column).cast(pl.String, strict=False).str.strip_chars()
                    expressions.extend([
                        c.str.len_bytes().min().alias(f"{column}_min_length"),
                        c.str.len_bytes().max().alias(f"{column}_max_length"),
                        (c == "").sum().alias(f"{column}_empty_count")
                    ])
                if inferedSchema[column].type in ["Date", "Datetime"]:
                    c = pl.col(column).cast(pl.String, strict=False).str.strip_chars().str.to_datetime(strict=False)
                    expressions.extend([
                        c.min().alias(f"{column}_min_value"),
                        c.max().alias(f"{column}_max_value"),
                        c.is_null().sum().alias(f"{column}_empty_count")
                    ])
                if inferedSchema[column].type in ["Int64", "Float64"]:
                    expressions.extend([
                        pl.col(column).min().alias(f"{column}_min_value"),
                        pl.col(column).max().alias(f"{column}_max_value"),
                    ])

            statistics = collectStreaming(lf.select(expressions)).row(0, named=True)

            profile = self.__extendProfileWithStats(profile, statistics, inferedSchema)

            constraints = {col: [] for col in names}

            for col in names:
                col_type = inferedSchema[col].type
                if col_type in ["String"]:
                    if (rowCount - statistics[f"{col}_empty_count"]) / rowCount > threshold:
                        constraints[col].append(schemaConstraint.NOT_NULL.value)
                    if statistics[f"{col}_unique_count"] / rowCount > threshold:
                        constraints[col].append(schemaConstraint.UNIQUE.value)
                        constraints[col].append(schemaConstraint.PRIMARY_KEY.value)
                    constraints[col].append({schemaConstraint.MIN_LENGTH.value: statistics[f"{col}_min_length"]})
                    constraints[col].append({schemaConstraint.MAX_LENGTH.value: statistics[f"{col}_max_length"]})
                if col_type in ["Date", "Datetime"]:
                    if (rowCount - statistics[f"{col}_empty_count"]) / rowCount > threshold:
                        constraints[col].append(schemaConstraint.NOT_NULL.value)
                    constraints[col].append({schemaConstraint.MIN_VALUE.value: statistics[f"{col}_min_value"]})
                    constraints[col].append({schemaConstraint.MAX_VALUE.value: statistics[f"{col}_max_value"]})
                if col_type in ["Int64", "Float64"]:
                    if statistics[f"{col}_unique_count"] / rowCount > threshold:
                        constraints[col].append(schemaConstraint.UNIQUE.value)
                        constraints[col].append(schemaConstraint.PRIMARY_KEY.value)
                    constraints[col].append({schemaConstraint.MIN_VALUE.value: statistics[f"{col}_min_value"]})
                    constraints[col].append({schemaConstraint.MAX_VALUE.value: statistics[f"{col}_max_value"]})
                if col_type in ["Boolean"] and (rowCount - statistics[f"{col}_null_count"]) / rowCount > threshold:
                    constraints[col].append(schemaConstraint.NOT_NULL.value)


            return (profile, constraints)
        except DQEngineError:
            raise
        except Exception as e:
            raise InferenceError(f"Failed to infer constraints: {e}") from e

    def __extendProfileWithStats(self, profile, statistics: dict, inferedSchema: dict):
        """
        Extends the profile's ColumnProfile objects with the extra per-column
        statistics computed by the constraint inference (lengths, value bounds,
        empty counts).
        @param profile : The DatasetProfile to extend.
        @param statistics : The statistics to add to the profile.
        @param inferedSchema : The inferred schema, used to know which extra statistics apply to each column.
        @return : The extended profile.
        """
        try:
            for column, column_schema in inferedSchema.items():
                column_profile = profile.columns.get(column)
                if column_profile is None:
                    continue
                if column_schema.type in ["String"]:
                    column_profile.min_length = statistics.get(f"{column}_min_length")
                    column_profile.max_length = statistics.get(f"{column}_max_length")
                    column_profile.empty_count = statistics.get(f"{column}_empty_count")
                if column_schema.type in ["Date", "Datetime", "Int64", "Float64"]:
                    column_profile.min_value = statistics.get(f"{column}_min_value")
                    column_profile.max_value = statistics.get(f"{column}_max_value")
            return profile
        except Exception as e:
            raise InferenceError(f"Failed to extend profile with statistics: {e}") from e

    def inferAnomalies(self, data: pl.DataFrame) -> dict:
        """
        Infers the anomalies of the provided data.
        @param data : The data to infer the anomalies from.
        @return : A dictionary containing the inferred anomalies.
        @raise InferenceError : If the anomaly inference fails.
        """
        try:
            #todo : apply anomaly detection logic
            anomalies = {}
            return anomalies
        except DQEngineError:
            raise
        except Exception as e:
            raise InferenceError(f"Failed to infer anomalies: {e}") from e


    def __inferColumn(self,data: pl.DataFrame, columnName: str) -> inferedColumnType:
        """
        Infers the type, semantic type, and constraints of a specific column in the provided data.
        @param columnName : The name of the column to infer.
        @return : An inferedColumnType containing the inferred information for the specified column.
        @raise InferenceError : If the column does not exist or the inference fails.
        """
        try:
            if columnName not in data.columns:
                raise InferenceError(f"Column '{columnName}' does not exist in the data.")

            col_series = data[columnName].cast(pl.String, strict=False).str.strip_chars()

            valid_mask = col_series.is_not_null() & ~col_series.is_in(self.nullString)
            total_valid = int(valid_mask.sum())
            total_count = data.height

            if total_count == 0:
                return inferedColumnType(
                    type=pl.String,
                    confidence=0.0,
                    comment="Empty column",
                    total_count=total_count,
                    valid_count=total_valid
                )

            scores = {}

            _bool_values = ["true", "false", "1", "0"]

            for candidate_type in self.inferanceCandidates:
                try:
                    if candidate_type == pl.Date:
                        success = col_series.str.to_date(strict=False).is_not_null() & valid_mask
                    elif candidate_type == pl.Datetime:
                        success = col_series.str.to_datetime(strict=False).is_not_null() & valid_mask
                    elif candidate_type == pl.Boolean:
                        success = col_series.str.to_lowercase().is_in(_bool_values) & valid_mask
                    else:
                        success = col_series.cast(candidate_type, strict=False).is_not_null() & valid_mask

                    scores[candidate_type] = int(success.sum()) / total_valid if total_valid > 0 else 0.0
                except Exception:
                    scores[candidate_type] = 0.0

            for candidate_type, score in scores.items():
                if score >= self.threshold:
                    return inferedColumnType(
                        type=candidate_type,
                        confidence=score,
                        comment="Inferred successfully",
                        total_count=total_count,
                        valid_count=total_valid
                    )

            best_type = max(scores, key=scores.get)
            return inferedColumnType(
                type=best_type,
                confidence=scores[best_type],
                comment="Inferred with highest confidence",
                total_count=total_count,
                valid_count=total_valid
            )

        except DQEngineError:
            raise
        except Exception as e:
            raise InferenceError(f"Failed to infer column '{columnName}': {e}") from e
