from typing import Union, NamedTuple, Tuple
import polars as pl
from source.helpers.errors import errors, ErrorSeverity
from source.core.profiling_engine import profilingEngine
from source.core.inference_engine.types import  schemaConstraint, schemaFormats

errors.register("E031", "Failed to infer schema", ErrorSeverity.ERROR)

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
        self.inferanceCandidates = [
            pl.Int64,
            pl.Float64,
            pl.Boolean,
            pl.Date,
            pl.Datetime,
            pl.String,
        ]
        self.samples = self.__sampleData()
    
    def __sampleData(self, sampleSize: int = 1000) -> pl.DataFrame:
        """
        Samples the data to reduce the amount of data to process.
        @param sampleSize : The number of rows to sample from the data.
        @return : A sampled DataFrame.
        """
        if self.data.height > sampleSize:
            return self.data.sample(n=sampleSize)
        return self.data
    
    def inferSchema(self, data: pl.DataFrame) -> Union[dict, errors]:
        """
        Infers the schema of the provided data.
        @param data : The data to infer the schema from.
        @return : A dictionary containing the inferred schema.
        """
        
        try:
            schema = {}
            profiler = profilingEngine()
            profile = profiler.profileData(data)
            if isinstance(profile, errors):
                return profile
            
            for column in data.columns:
                column_inference = self.__inferColumn(data, column)
                if isinstance(column_inference, errors):
                    return column_inference
                
                schema[column] = {
                    "type": str(column_inference.type),
                    "confidence": column_inference.confidence,
                    "comment": column_inference.comment,
                    "total_count": column_inference.total_count,
                    "valid_count": column_inference.valid_count
                }
                
            return schema
        except Exception as e:
            return errors("E031", f"Failed to infer schema: {e}")
        
        
    def inferSemanticTypes(self, data: pl.DataFrame, inferedSchema: dict) -> Union[dict, errors]:
        """
        Infers the semantic types of the provided data.
        @param data : The data to infer the semantic types from.
        @return : A dictionary containing the inferred semantic types.
        """
        inferedTypeAccuracy = {}
        try:
            for column in data.columns:
                if inferedSchema[column]["type"] in ["String"]:
                    col_series = data[column].cast(pl.String, strict=False).str.strip_chars()
                    valid_mask = col_series.is_not_null() & ~col_series.is_in(self.nullString)
                    total_valid = int(valid_mask.sum())
                    if total_valid == 0:
                        continue

                    for schema_type, regex in schemaFormats.items():
                        match_count = col_series[valid_mask].str.contains(regex).sum()
                        match_percentage = match_count / total_valid
                        inferedTypeAccuracy[column] = {schema_type: match_percentage}                       
                        
                for schema_type, accuracy in inferedTypeAccuracy[column].items():
                    if accuracy >= self.threshold:
                        inferedSchema[column]["semantic_type"] = schema_type
                    else:
                        inferedSchema[column]["semantic_type"] = max(inferedTypeAccuracy[column], key=inferedTypeAccuracy[column].get)
            
            return inferedSchema
        except Exception as e:
            return errors("E031", f"Failed to infer semantic types: {e}")
        
    def inferConstraints(self, data: pl.DataFrame, inferedSchema: dict, threshold: float = 0.9) -> Union[Tuple[dict, dict], errors]:
        """
        Infers the constraints of the provided data.
        @param data : The data to infer the constraints from.
        @param inferedSchema : The inferred schema of the data.
        @param threshold : The confidence threshold for inferring constraints.
        @return : A tuple containing the profile and a dictionary of inferred constraints.
        """
        try:
            profiler = profilingEngine()
            profile = profiler.profileData(data)
            lf = data.lazy()
            rowCount = data.height
            expressions = []
            if isinstance(profile, errors):
                return profile

            for column in data.columns:
                expressions.extend([
                    pl.col(column).null_count().alias(f"{column}_null_count"),
                    pl.col(column).n_unique().alias(f"{column}_unique_count"),
                ])
                if inferedSchema[column]["type"] in ["String"]:
                    c = pl.col(column).cast(pl.String, strict=False).str.strip_chars()
                    expressions.extend([
                        c.str.len_bytes().min().alias(f"{column}_min_length"),
                        c.str.len_bytes().max().alias(f"{column}_max_length"),
                        (c == "").sum().alias(f"{column}_empty_count")
                    ])
                if inferedSchema[column]["type"] in ["Date", "Datetime"]:
                    c = pl.col(column).cast(pl.String, strict=False).str.strip_chars().str.to_datetime(strict=False)
                    expressions.extend([
                        c.min().alias(f"{column}_min_value"),
                        c.max().alias(f"{column}_max_value"),
                        c.is_null().sum().alias(f"{column}_empty_count")
                    ])
                if inferedSchema[column]["type"] in ["Int64", "Float64"]:
                    expressions.extend([
                        pl.col(column).min().alias(f"{column}_min_value"),
                        pl.col(column).max().alias(f"{column}_max_value"),
                    ])

            statistics = lf.select(expressions).collect().row(0, named=True)

            profile = self.__extendProfileWithStats(profile, statistics, inferedSchema)
            if isinstance(profile, errors):
                return profile

            constraints = {col: [] for col in data.columns}

            for col in data.columns:
                col_type = inferedSchema[col]["type"]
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
                if col_type in ["Boolean"]:
                    if (rowCount - statistics[f"{col}_null_count"]) / rowCount > threshold:
                        constraints[col].append(schemaConstraint.NOT_NULL.value)


            return (profile, constraints)
        except Exception as e:
            return errors("E031", f"Failed to infer constraints: {e}")
        
    def __extendProfileWithStats(self, profile: dict, statistics: dict, inferedSchema: dict) -> dict:
        """
        Extends the provided profile with per-column statistics.
        @param profile : The profile to extend.
        @param statistics : The statistics to add to the profile.
        @param inferedSchema : The inferred schema, used to know which extra statistics apply to each column.
        @return : The extended profile.
        """
        try:
            profile["column_statistics"] = {}
            for column, column_schema in inferedSchema.items():
                column_stats = {
                    "null_count": statistics.get(f"{column}_null_count"),
                    "unique_count": statistics.get(f"{column}_unique_count"),
                }
                if column_schema["type"] in ["String"]:
                    column_stats.update({
                        "min_length": statistics.get(f"{column}_min_length"),
                        "max_length": statistics.get(f"{column}_max_length"),
                        "empty_count": statistics.get(f"{column}_empty_count")
                    })
                if column_schema["type"] in ["Date", "Datetime", "Int64", "Float64"]:
                    column_stats.update({
                        "min_value": statistics.get(f"{column}_min_value"),
                        "max_value": statistics.get(f"{column}_max_value")
                    })
                profile["column_statistics"][column] = column_stats
            return profile
        except Exception as e:
            return errors("E031", f"Failed to extend profile with statistics: {e}")
        
    def inferAnomalies(self, data: pl.DataFrame) -> Union[dict, errors]:
        """
        Infers the anomalies of the provided data.
        @param data : The data to infer the anomalies from.
        @return : A dictionary containing the inferred anomalies.
        """
        try:
            profiler = profilingEngine()
            profile = profiler.profileData(data)
            if isinstance(profile, errors):
                return profile
            
            #todo : apply anomaly detection logic
            anomalies = {}
            return anomalies
        except Exception as e:
            return errors("E031", f"Failed to infer anomalies: {e}")
        
        
    def __inferColumn(self,data: pl.DataFrame, columnName: str) -> Union[inferedColumnType, errors]:
        """
        Infers the type, semantic type, and constraints of a specific column in the provided data.
        @param columnName : The name of the column to infer.
        @return : An inferedColumnType containing the inferred information for the specified column.
        """
        try:
            if columnName not in data.columns:
                return errors("E031", f"Column '{columnName}' does not exist in the data.")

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

        except Exception as e:
            return errors("E031", f"Failed to infer column '{columnName}': {e}")