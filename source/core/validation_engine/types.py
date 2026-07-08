from dataclasses import dataclass, field
from typing import Optional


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
    column_id: Optional[str] = None


@dataclass(frozen=True)
class ScalarOutcome:
    """
    Evaluated result of one scalar (pass/fail) rule.
    """
    rule_name: str
    result: bool
    column_id: Optional[str] = None


@dataclass
class ValidationResults:
    """
    Everything a validation backend produced for one dataset.
    """
    expression_results: list = field(default_factory=list)   # list[RuleOutcome]
    scalar_results: list = field(default_factory=list)       # list[ScalarOutcome]
