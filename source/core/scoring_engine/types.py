from dataclasses import dataclass, field, asdict
from typing import Optional


@dataclass(frozen=True)
class ruleScore:
    """
    Represents the score of a single validation rule.
    """
    rule_name: str
    dimension: str
    score: float
    passed: bool
    valid_count: Optional[int] = None
    invalid_count: Optional[int] = None
    valid_rate: Optional[float] = None
    threshold: Optional[float] = None
    column_id: Optional[str] = None


@dataclass
class dimensionScore:
    """
    Represents the aggregated score of a data quality dimension.
    """
    dimension: str
    score: float
    weight: float
    rule_count: int
    passed_count: int
    failed_count: int
    rules: list[ruleScore] = field(default_factory=list)


@dataclass
class dataQualityScore:
    """
    Compiled data quality score combining validation, profiling and inference results.
    This is the single scoring object used to produce a data quality report.
    """
    overall_score: float
    grade: str
    validation_score: Optional[float]
    profiling_score: Optional[float]
    inference_score: Optional[float]
    dimension_scores: dict[str, dimensionScore]
    rule_scores: list[ruleScore]
    column_scores: dict[str, float]
    failed_rules: list[str]
    low_confidence_columns: list[str]
    source_weights: dict[str, float]
    scored_at: str

    def toDict(self) -> dict:
        """
        Serializes the scoring object into plain dictionaries.
        @return : A dictionary representation of the data quality score.
        """
        return asdict(self)
