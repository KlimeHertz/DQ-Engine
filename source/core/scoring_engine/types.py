from dataclasses import asdict, dataclass, field


@dataclass(frozen=True)
class ruleScore:
    """
    Represents the score of a single validation rule.
    """
    rule_name: str
    dimension: str
    score: float
    passed: bool
    valid_count: int | None = None
    invalid_count: int | None = None
    valid_rate: float | None = None
    threshold: float | None = None
    column_id: str | None = None
    rule_id: str | None = None
    severity: str = "medium"
    weight: float = 1.0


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
    validation_score: float | None
    profiling_score: float | None
    inference_score: float | None
    dimension_scores: dict[str, dimensionScore]
    rule_scores: list[ruleScore]
    column_scores: dict[str, float]
    failed_rules: list[str]
    low_confidence_columns: list[str]
    source_weights: dict[str, float]
    scored_at: str

    def toDict(self) -> dict[str, object]:
        """
        Serializes the scoring object into plain dictionaries.
        @return : A dictionary representation of the data quality score.
        """
        return asdict(self)
