from dataclasses import dataclass, field

from source.helpers.errors import ConfigLoadError


@dataclass(frozen=True)
class RuleSpec:
    """
    Static description of a rule type. RULE_SPECS below is the single source
    of truth for the rule catalogue: the validator dispatch, the registry-style
    parameter validation, the scoring dimensions and the recommendation fix
    messages are all derived from it.
    """
    name: str
    dimension: str
    required_params: tuple[str, ...]
    method: str          # name of the validator method implementing the rule
    fix: str             # recommended fix shown when the rule fails
    implemented: bool = True


RULE_SPECS = {spec.name: spec for spec in (
    # completeness
    RuleSpec("not_null", "completeness", ("column_id", "threshold"), "notNull",
             "Investigate why values are missing at the source and impute defaults or enforce NOT NULL at ingestion."),
    # validity
    RuleSpec("regex", "validity", ("column_id", "regex_pattern", "threshold"), "regex",
             "Standardize the column format at the source or add a cleaning step before ingestion."),
    RuleSpec("allowed_values", "validity", ("column_id", "allowed_values", "threshold"), "allowedValues",
             "Map unexpected values to the allowed domain or review the allowed values list."),
    RuleSpec("range", "validity", ("column_id", "min_value", "max_value", "threshold"), "range",
             "Clip or filter out-of-range values, or review the expected min/max bounds."),
    RuleSpec("min_length", "validity", ("column_id", "min_length", "threshold"), "minLength",
             "Validate field lengths at the source; pad or reject values that are too short."),
    RuleSpec("max_length", "validity", ("column_id", "max_length", "threshold"), "maxLength",
             "Validate field lengths at the source; truncate or reject values that are too long."),
    RuleSpec("parseable_date", "validity", ("column_id", "date_format", "threshold"), "parseableDate",
             "Normalize all date values to a single format before ingestion."),
    RuleSpec("type_castable", "validity", ("column_id", "data_type", "threshold"), "typeCastable",
             "Clean the values that cannot be cast or store the column with the correct data type."),
    # uniqueness
    RuleSpec("unique", "uniqueness", ("column_id", "threshold"), "unique",
             "Deduplicate the data or review the ingestion pipeline for repeated loads."),
    RuleSpec("unique_combination", "uniqueness", ("column_ids", "threshold"), "uniqueCombination",
             "Deduplicate the combination of columns or review the ingestion pipeline for repeated loads."),
    RuleSpec("duplicate_rate_below", "uniqueness", ("column_id", "threshold"), "duplicateRateBelow",
             "Deduplicate the data to bring the duplicate rate under the threshold."),
    # schema
    RuleSpec("schema_required_cols", "schema", ("column_ids",), "schemaRequiredCols",
             "Add the missing required columns to the dataset or update the expected schema."),
    RuleSpec("type_check", "schema", ("column_id", "expected_type"), "typeCheck",
             "Cast the column to the expected type at ingestion."),
    RuleSpec("column_not_in_schema", "schema", ("column_id",), "columnNotInSchema",
             "Remove or rename the unexpected column, or update the expected schema."),
    RuleSpec("column_order_check", "schema", ("column_id", "expected_order"), "columnOrderCheck",
             "Reorder the columns to match the expected schema."),
    # consistency
    RuleSpec("cross_column_consistency", "consistency", ("column_ids", "threshold", "consistency_rule"),
             "crossColumnConsistency",
             "Review the business rule linking the columns and fix the inconsistent records."),
    # cross_table_consistency is deferred: it presupposes a second data
    # source, which the single-input config.json cannot express yet — a
    # multi-source config design comes first (see CHANGELOG).
    RuleSpec("cross_table_consistency", "consistency", ("table_name", "column_id", "threshold", "consistency_rule"),
             "crossTableConsistency",
             "Review the reference table and fix the records that break the consistency rule.",
             implemented=False),
    # timeliness
    RuleSpec("data_freshness", "timeliness", ("column_id", "threshold"), "dataFreshness",
             "Check the pipeline schedule; the data is not refreshed often enough."),
    RuleSpec("data_latency", "timeliness", ("column_id", "max_age_days", "threshold"), "dataLatency",
             "Reduce the ingestion delay; the data arrives too late."),
    # custom (programmatic only: rule_function is a callable, so it cannot
    # come from a YAML rules file — parseRules rejects it)
    RuleSpec("custom_rule", "custom", ("rule_function", "params"), "customRule",
             "Review the custom rule failure and fix the offending records."),
)}


# optional per-rule keys accepted in rules.yaml on every rule, kept out of
# params so validator dispatch signatures stay untouched
OPTIONAL_PARAMS = ("severity", "weight")
SEVERITIES = ("critical", "high", "medium", "low")
DEFAULT_SEVERITY = "medium"
DEFAULT_WEIGHT = 1.0


@dataclass(frozen=True)
class Rule:
    """
    One configured rule instance, parsed and validated at load time.

    severity is presentational (report ordering, JSON payloads, paging
    decisions in wrappers) and never changes the score; weight changes the
    rule's contribution to its dimension's score (weighted average).
    """
    rule_id: str                    # stable id, e.g. "not_null#0"
    name: str
    dimension: str
    params: dict[str, object] = field(compare=False)
    column_id: str | None = None
    severity: str = DEFAULT_SEVERITY
    weight: float = DEFAULT_WEIGHT


def columnIdOf(params: dict[str, object]) -> str | None:
    """
    Extracts the column attribution from rule params: 'column_id' as-is, or
    'column_ids' joined with commas for multi-column rules.
    @param params : The rule parameters (without rule_name).
    @return : The column attribution, or None for table-level rules.
    """
    if params.get("column_id") is not None:
        return str(params["column_id"])
    column_ids = params.get("column_ids")
    if isinstance(column_ids, (list, tuple)):
        return ",".join(str(c) for c in column_ids)
    return None


def parseRules(raw_rules: list[dict[str, object]], source: str = "") -> list[Rule]:
    """
    Parses raw rule dictionaries (from a rules.yaml file) into Rule objects,
    failing at load time — not mid-audit — on any problem: unknown rule name,
    missing or unexpected parameters, or a rule no backend implements.

    @param raw_rules : The list of rule dictionaries from the config.
    @param source : The rules file path, used in error messages.
    @return : The list of parsed Rule objects.
    @raise ConfigLoadError : If any rule is invalid.
    """
    origin = f" in '{source}'" if source else ""
    rules = []
    for index, raw in enumerate(raw_rules):
        if not isinstance(raw, dict) or "rule_name" not in raw:
            raise ConfigLoadError(f"Rule #{index}{origin} has no 'rule_name'.")

        name = str(raw["rule_name"])
        spec = RULE_SPECS.get(name)
        if spec is None:
            raise ConfigLoadError(
                f"Unknown rule '{name}' (rule #{index}{origin}). "
                f"Known rules: {sorted(RULE_SPECS)}"
            )
        if name == "custom_rule":
            raise ConfigLoadError(
                f"Rule '{name}' (rule #{index}{origin}) cannot be configured from a rules "
                f"file: it takes a Python callable. Construct it programmatically instead."
            )
        if not spec.implemented:
            raise ConfigLoadError(
                f"Rule '{name}' (rule #{index}{origin}) is not implemented yet and "
                f"cannot be evaluated. Remove it from the rules file."
            )

        provided = {param for param in raw if param != "rule_name"}
        unexpected = provided - set(spec.required_params) - set(OPTIONAL_PARAMS)
        if unexpected:
            raise ConfigLoadError(
                f"Invalid parameter(s) {sorted(unexpected)} for rule '{name}' "
                f"(rule #{index}{origin}). Expected parameters: {list(spec.required_params)}"
            )
        missing = set(spec.required_params) - provided
        if missing:
            raise ConfigLoadError(
                f"Missing required parameter(s) {sorted(missing)} for rule '{name}' "
                f"(rule #{index}{origin}). Expected parameters: {list(spec.required_params)}"
            )

        severity = raw.get("severity", DEFAULT_SEVERITY)
        if not isinstance(severity, str) or severity.lower() not in SEVERITIES:
            raise ConfigLoadError(
                f"Invalid severity {severity!r} for rule '{name}' (rule #{index}{origin}). "
                f"Must be one of: {', '.join(SEVERITIES)}."
            )
        weight = raw.get("weight", DEFAULT_WEIGHT)
        if isinstance(weight, bool) or not isinstance(weight, (int, float)) or weight <= 0:
            raise ConfigLoadError(
                f"Invalid weight {weight!r} for rule '{name}' (rule #{index}{origin}). "
                f"Must be a number greater than 0."
            )

        params = {k: v for k, v in raw.items() if k != "rule_name" and k not in OPTIONAL_PARAMS}

        if name == "cross_column_consistency":
            # the expression grammar is validated at load time, like every
            # other config problem — a typo'd rule never reaches the audit
            from source.core.validation_engine.expressions import parseConsistencyExpression
            try:
                parseConsistencyExpression(params.get("consistency_rule"),
                                           params.get("column_ids") or [])
            except ValueError as e:
                raise ConfigLoadError(
                    f"Invalid consistency_rule for rule '{name}' (rule #{index}{origin}): {e}"
                ) from e
        rules.append(Rule(
            rule_id=f"{name}#{index}",
            name=name,
            dimension=spec.dimension,
            params=params,
            column_id=columnIdOf(params),
            severity=severity.lower(),
            weight=float(weight),
        ))
    return rules
