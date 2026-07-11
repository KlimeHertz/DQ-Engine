from dataclasses import dataclass, field

from source.core.recommendation_engine.types import recommendationReport
from source.core.scoring_engine.types import dataQualityScore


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
    profile: dict
    inferred_schema: dict
    validation_results: dict
    row_count: int
    column_count: int
    duration_s: float
    # inferred column constraints; populated once constraint inference is wired
    constraints: dict = field(default_factory=dict)
    # path of the machine-readable JSON results file, set after serialization
    json_report_path: str = None


@dataclass
class ProfileResult:
    """
    Everything a profiling-only run produced.
    """
    run_id: str
    dataset_name: str
    report_path: str
    profile: dict
    row_count: int
    column_count: int
    duration_s: float
