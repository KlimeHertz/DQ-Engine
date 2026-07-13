"""
Report redaction: --redact suppresses raw data values in every output
artifact (HTML reports, JSON results) while scoring still sees real
statistics. A minimum on an email column IS a customer email — for regulated
data, order statistics are data.

Redacted uniformly across all dtypes: min, q25, median, q75, max, and the
constraint-inferred min_value/max_value. Aggregates stay: counts, null %,
mean, std, distinct counts, outlier counts, lengths.
"""
import dataclasses

from source.core.profiling_engine.types import DatasetProfile

REDACTED = "[redacted]"

# ColumnProfile attributes whose values are literal data values
_VALUE_ATTRS = ("min", "q25", "median", "q75", "max", "min_value", "max_value")

# constraint keys whose values are literal data values (lengths are not)
_VALUE_CONSTRAINTS = ("min_value", "max_value")


def redactProfile(profile: DatasetProfile) -> DatasetProfile:
    """
    Returns a copy of the profile with every literal data value replaced by
    the redaction marker. The original (used for scoring) is untouched.
    @param profile : The DatasetProfile to redact.
    @return : The redacted copy.
    """
    columns = {}
    for name, column in profile.columns.items():
        replacements = {
            attr: REDACTED for attr in _VALUE_ATTRS if getattr(column, attr) is not None
        }
        columns[name] = dataclasses.replace(column, **replacements)
    return dataclasses.replace(profile, columns=columns)


def redactConstraints(constraints: dict) -> dict:
    """
    Returns a copy of the inferred constraints with min_value/max_value
    entries replaced by the redaction marker.
    @param constraints : The {column: [constraint, ...]} dictionary.
    @return : The redacted copy.
    """
    redacted = {}
    for column, entries in (constraints or {}).items():
        new_entries = []
        for entry in entries:
            if isinstance(entry, dict):
                entry = {key: (REDACTED if key in _VALUE_CONSTRAINTS else value)
                         for key, value in entry.items()}
            new_entries.append(entry)
        redacted[column] = new_entries
    return redacted
