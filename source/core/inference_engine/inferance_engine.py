from typing import Union
import polars as pl
from source.helpers.errors import errors, ErrorSeverity
from source.core.profiling_engine import ProfilingEngine

errors.register("E031", "Failed to infer schema", ErrorSeverity.ERROR)

class InferenceEngine:
    
    def __init__(self, data: pl.DataFrame):
        self.data = data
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
            profiler = ProfilingEngine()
            profile = profiler.profileData(data)
            if isinstance(profile, errors):
                return profile
            
            #todo : use profile to infer schema
            schema = {}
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
            profiler = ProfilingEngine()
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
            profiler = ProfilingEngine()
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
            profiler = ProfilingEngine()
            profile = profiler.profileData(data)
            if isinstance(profile, errors):
                return profile
            
            #todo : apply anomaly detection logic
            anomalies = {}
            return anomalies
        except Exception as e:
            return errors("E031", f"Failed to infer anomalies: {e}")