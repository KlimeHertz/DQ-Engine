from dataclasses import asdict, dataclass
from enum import Enum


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
    column: str | None = None
    suggested_rule: dict[str, object] | None = None


@dataclass
class recommendationReport:
    """
    Compiled recommendations, split by column with a global section grouping
    the recommendations not related to any specific column.
    """
    column_recommendations: dict[str, list[recommendation]]
    global_recommendations: list[recommendation]
    generated_at: str

    def toDict(self) -> dict[str, object]:
        """
        Serializes the recommendation report into plain dictionaries.
        @return : A dictionary representation of the recommendation report.
        """
        return asdict(self)
