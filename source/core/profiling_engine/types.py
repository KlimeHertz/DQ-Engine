from dataclasses import dataclass, field
from typing import Optional

# describe()-style statistic names mapped to ColumnProfile attributes, so the
# report engines can keep their (statistic, label) tables.
_STAT_ATTRS = {
    "count": "count",
    "null_count": "null_count",
    "null_percentage": "null_percentage",
    "distinct_count": "distinct_count",
    "mean": "mean",
    "std": "std",
    "min": "min",
    "25%": "q25",
    "50%": "median",
    "75%": "q75",
    "max": "max",
    "outlier_count": "outlier_count",
}


@dataclass
class ColumnProfile:
    """
    Profiling statistics of one column. Values coming from polars describe()
    are kept as-is (describe reports the statistics of String columns as
    strings, and mean/std as None where they do not apply), hence the loose
    field types. Not frozen: constraint inference extends the optional fields.
    """
    name: str
    dtype: str
    count: object = None              # non-null count (describe "count")
    null_count: object = None
    null_percentage: float = 0.0
    distinct_count: float = 0.0
    mean: object = None
    std: object = None
    min: object = None
    q25: object = None                # describe "25%"
    median: object = None             # describe "50%"
    q75: object = None                # describe "75%"
    max: object = None
    outlier_count: Optional[float] = None   # |z-score| > 3; None for non-numeric
    # extended statistics, set by the inference engine's constraint inference
    min_length: Optional[int] = None
    max_length: Optional[int] = None
    empty_count: Optional[int] = None
    min_value: object = None
    max_value: object = None

    def statistic(self, name):
        """
        Reads a statistic by its describe()-style name (e.g. "25%").
        @param name : The statistic name.
        @return : The value, or None when the statistic is unknown.
        """
        attr = _STAT_ATTRS.get(name)
        return getattr(self, attr) if attr else None


@dataclass
class DatasetProfile:
    """
    Profiling result of a whole dataset: the dataset-level figures plus one
    ColumnProfile per column (insertion-ordered).
    """
    row_count: int
    unique_row_count: float           # rows that are fully unique across all columns
    columns: dict = field(default_factory=dict)   # name -> ColumnProfile
