from dataclasses import dataclass, field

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
    outlier_count: float | None = None   # |z-score| > 3; None for non-numeric
    # extended statistics, set by the inference engine's constraint inference
    min_length: int | None = None
    max_length: int | None = None
    empty_count: int | None = None
    min_value: object = None
    max_value: object = None

    def statistic(self, name: str) -> object:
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

    When the profile was computed on a sample (--sample-size), `sampled` is
    True, `row_count` counts the sampled rows the statistics describe,
    `sample_size` echoes it, and `total_row_count` carries the full dataset
    size. Rates (null percentage, outlier rate) transfer to the full dataset;
    distinct_count and unique_row_count are sample-level and approximate.
    """
    row_count: int
    unique_row_count: float           # rows that are fully unique across all columns
    columns: dict[str, ColumnProfile] = field(default_factory=dict)
    sampled: bool = False
    sample_size: "int | None" = None
    total_row_count: "int | None" = None
