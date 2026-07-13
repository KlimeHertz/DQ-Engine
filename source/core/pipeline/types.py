from dataclasses import dataclass, field
from typing import Any

from source.core.inference_engine.types import InferredColumn
from source.core.profiling_engine.types import DatasetProfile
from source.core.recommendation_engine.types import recommendationReport
from source.core.scoring_engine.types import dataQualityScore
from source.core.validation_engine.types import ValidationResults


@dataclass
class AuditResult:
    """
    Everything a full audit run produced, for CLI echoing, headless consumers
    and tests. The report on disk is the user-facing artifact; this object is
    the programmatic one.
    """
    run_id: str
    dataset_name: str
    report_path: str
    score: dataQualityScore
    recommendations: recommendationReport
    profile: DatasetProfile
    inferred_schema: dict[str, InferredColumn]
    validation_results: ValidationResults
    row_count: int
    column_count: int
    duration_s: float
    # inferred column constraints; populated once constraint inference is wired
    constraints: dict[str, list[Any]] = field(default_factory=dict)
    # path of the machine-readable JSON results file, set after serialization
    json_report_path: str | None = None
    # "vs previous run" comparison, present when the project has an earlier
    # successfully scored run
    previous_run_id: str | None = None
    previous_overall_score: float | None = None
    score_delta: float | None = None
    # True when raw data values were suppressed in this result (--redact)
    redacted: bool = False
    # wall seconds per pipeline stage (load/profile/infer/validate/score/
    # recommend/report/serialize) — diagnose a slow run without a profiler
    stage_timings: dict[str, float] = field(default_factory=dict)


@dataclass
class ProfileResult:
    """
    Everything a profiling-only run produced.
    """
    run_id: str
    dataset_name: str
    report_path: str
    profile: DatasetProfile
    row_count: int
    column_count: int
    duration_s: float
