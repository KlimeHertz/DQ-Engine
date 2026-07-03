from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Optional


class recommendationSeverity(Enum):
    """
    Enum-like class to represent the severity of a recommendation.
    """
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


@dataclass(frozen=True)
class recommendation:
    """
    Represents a single suggested fix for a data quality problem.
    """
    message: str
    severity: str
    dimension: str
    source: str
    column: Optional[str] = None
    suggested_rule: Optional[dict] = None


@dataclass
class recommendationReport:
    """
    Compiled recommendations, split by column with a global section grouping
    the recommendations not related to any specific column.
    """
    column_recommendations: dict[str, list[recommendation]]
    global_recommendations: list[recommendation]
    generated_at: str

    def toDict(self) -> dict:
        """
        Serializes the recommendation report into plain dictionaries.
        @return : A dictionary representation of the recommendation report.
        """
        return asdict(self)
