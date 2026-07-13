from dataclasses import dataclass, field


@dataclass(frozen=True)
class RuleOutcome:
    """
    Evaluated result of one rate-based rule.
    """
    rule_name: str
    valid_count: int
    invalid_count: int
    valid_rate: float
    threshold: float
    is_valid: bool
    column_id: str | None = None
    rule_id: str | None = None
    severity: str = "medium"
    weight: float = 1.0


@dataclass(frozen=True)
class ScalarOutcome:
    """
    Evaluated result of one scalar (pass/fail) rule.
    """
    rule_name: str
    result: bool
    column_id: str | None = None
    rule_id: str | None = None
    severity: str = "medium"
    weight: float = 1.0


@dataclass
class ValidationResults:
    """
    Everything a validation backend produced for one dataset.
    """
    expression_results: list[RuleOutcome] = field(default_factory=list)
    scalar_results: list[ScalarOutcome] = field(default_factory=list)
