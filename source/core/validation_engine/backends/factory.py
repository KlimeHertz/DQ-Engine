from source.core.validation_engine.backends.avalidator import AValidator
from source.core.validation_engine.backends.polars_validator import polars_validator
from source.helpers.errors import ValidatorBackendError

BACKENDS = ("polars", "duckdb")


class validatorFactory:
    """
    Factory returning a validation backend by name, mirroring the connector
    factory. "polars" is the default and always available; "duckdb" requires
    the optional dependency (pip install "dq-engine[duckdb]").
    """

    @staticmethod
    def get(backend: str, data) -> AValidator:
        """
        Returns a validation backend instance over the given dataset.

        @param backend : Backend name ("polars" or "duckdb").
        @param data    : The dataset (DataFrame or LazyFrame).
        @return        : The validator instance.
        @raise ValidatorBackendError : If the name is unknown or the backend's
                                       dependency is not installed.
        """
        name = (backend or "polars").lower()
        if name == "polars":
            return polars_validator(data)
        if name == "duckdb":
            try:
                from source.core.validation_engine.backends.duckdb_validator import duckdb_validator
            except ImportError as e:
                raise ValidatorBackendError(
                    "the duckdb backend requires the optional dependency: "
                    "pip install \"dq-engine[duckdb]\""
                ) from e
            return duckdb_validator(data)
        raise ValidatorBackendError(
            f"Unknown validation backend '{backend}'. Available: {', '.join(BACKENDS)}."
        )
