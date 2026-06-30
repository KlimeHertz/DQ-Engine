from typing import Union, NamedTuple
import polars as pl
from source.helpers.errors import errors, ErrorSeverity
from source.core.profiling_engine import profilingEngine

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
        
        
    def inferSemanticTypes(self, data: pl.DataFrame) -> Union[dict, errors]:
        """
        Infers the semantic types of the provided data.
        @param data : The data to infer the semantic types from.
        @return : A dictionary containing the inferred semantic types.
        """
        try:
            profiler = profilingEngine()
            profile = profiler.profileData(data)
            if isinstance(profile, errors):
                return profile
            
            #todo : apply semantic type inference logic using the regex patterns
            semantic_types = {}
            return semantic_types
        except Exception as e:
            return errors("E031", f"Failed to infer semantic types: {e}")
        
    def inferConstraints(self, data: pl.DataFrame) -> Union[dict, errors]:
        """
        Infers the constraints of the provided data.
        @param data : The data to infer the constraints from.
        @return : A dictionary containing the inferred constraints.
        """
        try:
            profiler = profilingEngine()
            profile = profiler.profileData(data)
            if isinstance(profile, errors):
                return profile
            
            #todo : apply constraint inference logic
            constraints = {}
            return constraints
        except Exception as e:
            return errors("E031", f"Failed to infer constraints: {e}")
        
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