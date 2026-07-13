import json
import os
from dataclasses import asdict

from source.helpers.errors import DQEngineError, ReportGenerationError

# Versioning policy: ADDITIVE changes (new fields, new optional keys) keep
# the version — consumers must tolerate unknown fields. The version bumps on
# the first BREAKING change (renamed/removed/retyped fields), so downstream
# consumers (dashboards, CI gates) can detect incompatibilities.
SCHEMA_VERSION = 1


class jsonReportEngine:
    """
    Writes the machine-readable counterpart of the HTML data quality report:
    the full AuditResult (scores, per-rule outcomes, recommendations, profile,
    inferred schema, constraints) as one JSON document per run.
    """

    def saveResults(self, output_path: str, result) -> str:
        """
        Serializes an AuditResult to a JSON file.
        @param output_path : The path of the .json file to write.
        @param result : The AuditResult produced by AuditPipeline.run().
        @return : The absolute path of the written file.
        @raise ReportGenerationError : If serialization or writing fails.
        """
        try:
            payload = asdict(result)
            # self-referential and always None at write time
            payload.pop("json_report_path", None)
            payload["schema_version"] = SCHEMA_VERSION
            with open(output_path, "w", encoding="utf-8") as f:
                # default=str covers the non-JSON-native values profiling can
                # carry (dates/datetimes from min/max, Decimal from describe())
                json.dump(payload, f, ensure_ascii=False, indent=2, default=str)
            return os.path.abspath(output_path)
        except DQEngineError:
            raise
        except Exception as e:
            raise ReportGenerationError(f"Failed to save the JSON audit results: {e}") from e
