import datetime
from dataclasses import dataclass

import polars as pl

from source.core.polars_compat import collectStreaming, toLazy
from source.core.validation_engine.backends.avalidator import AValidator
from source.core.validation_engine.expressions import parseConsistencyExpression
from source.core.validation_engine.rules import RULE_SPECS, Rule, columnIdOf
from source.core.validation_engine.types import RuleOutcome, ScalarOutcome, ValidationResults

# Maps the type names used in YAML/JSON rule files to Polars data types, so that
# rules loaded from config (where the type arrives as a string) resolve to a real
# Polars dtype. Actual Polars dtypes are also accepted and passed through.
_DTYPE_ALIASES = {
    "int": pl.Int64, "int64": pl.Int64, "integer": pl.Int64, "bigint": pl.Int64,
    "int32": pl.Int32, "int16": pl.Int16, "int8": pl.Int8,
    "float": pl.Float64, "float64": pl.Float64, "double": pl.Float64, "decimal": pl.Float64,
    "float32": pl.Float32,
    "bool": pl.Boolean, "boolean": pl.Boolean,
    "str": pl.String, "string": pl.String, "utf8": pl.String, "text": pl.String,
    "date": pl.Date,
    "datetime": pl.Datetime, "timestamp": pl.Datetime,
}


def _resolve_dtype(data_type):
    """
    Resolves a data type specifier to a Polars data type.
    Accepts an actual Polars dtype (class or instance) unchanged, or a string
    name from a config file (e.g. "Int64", "string").
    @param data_type : A Polars dtype or a string type name.
    @return          : The corresponding Polars data type.
    @raise ValueError : If the string name is not a supported type.
    """
    if isinstance(data_type, pl.DataType):
        return data_type
    if isinstance(data_type, type) and issubclass(data_type, pl.DataType):
        return data_type
    if isinstance(data_type, str):
        key = data_type.strip().lower()
        if key in _DTYPE_ALIASES:
            return _DTYPE_ALIASES[key]
        raise ValueError(
            f"Unknown data type '{data_type}'. Supported names: {sorted(set(_DTYPE_ALIASES))}."
        )
    raise ValueError(f"Unsupported data type specifier: {data_type!r}.")


def _now() -> datetime.datetime:
    """Current wall-clock time; module-level so tests can freeze it."""
    return datetime.datetime.now()


@dataclass(frozen=True)
class RuleResult:
    rule_name: str
    resultExpr: pl.Expr
    column_id: str = None


class polars_validator(AValidator):
    """
    This class is responsible for validating data using the Polars library. It provides
    methods to apply various validation rules on a Polars DataFrame and returns the results
    of these validations.
    the class is initialized with a Polars DataFrame and collects its schema and column names for validation purposes.
    the results of the validation rules are returned as a dictionary containing both
    expression-based results and scalar results.
    """
    def __init__(self, data):
        """
        @param data : The dataset to validate — a DataFrame or a LazyFrame
                      (connectors return LazyFrames; rate rules evaluate in
                      one streaming pass so the data never has to fit in
                      memory).
        """
        self.lf = toLazy(data)
        self.dataSchema = self.lf.collect_schema()
        self.columns = self.dataSchema.names()

    def applyRateRule(self, rule_name: str, valid_expr: pl.Expr, threshold: float, column_id: str = None):
        valid = valid_expr.fill_null(False)
        total = pl.len()
        validCount = valid.cast(pl.Int64).sum()
        invalidCount = total - validCount
        validRate = validCount / total

        result_expr = pl.struct([
            pl.lit(rule_name).alias("rule_name"),
            pl.lit(column_id, dtype=pl.String).alias("column_id"),
            validCount.alias("valid_count"),
            invalidCount.alias("invalid_count"),
            validRate.alias("valid_rate"),
            pl.lit(threshold).alias("threshold"),
            (validRate >= threshold).alias("is_valid")
        ]).alias("rule_result")

        return RuleResult(rule_name=rule_name, resultExpr=result_expr, column_id=column_id)

    def supports(self, rule: Rule) -> bool:
        """
        @param rule : A parsed Rule object.
        @return : True when this backend can evaluate the rule.
        """
        spec = RULE_SPECS.get(rule.name)
        return spec is not None and spec.implemented and hasattr(self, spec.method)

    def validate(self, rules):
        expr_results = []   # (rule, RuleResult) pairs, so outcome metadata survives
        scalar_results = []

        for rule in rules:
            spec = RULE_SPECS.get(rule.name)
            if spec is None or not hasattr(self, spec.method):
                raise ValueError(f"Unknown rule '{rule.name}'.")
            result = getattr(self, spec.method)(**rule.params)
            if isinstance(result, RuleResult):
                expr_results.append((rule, result))
            else:
                scalar_results.append(ScalarOutcome(
                    rule_name=rule.name,
                    result=result,
                    column_id=rule.column_id,
                    rule_id=getattr(rule, "rule_id", None),
                    severity=getattr(rule, "severity", "medium"),
                    weight=getattr(rule, "weight", 1.0),
                ))

        evaluated = []
        if expr_results:
            exprs = [r.resultExpr.alias(f"rule_{i}") for i, (_, r) in enumerate(expr_results)]
            # every rate rule is a pure aggregation, so all of them evaluate
            # in one streaming pass over the data
            row = collectStreaming(self.lf.select(exprs)).row(0, named=True)
            for i, (rule, _) in enumerate(expr_results):
                outcome = row[f"rule_{i}"]
                evaluated.append(RuleOutcome(
                    rule_name=outcome["rule_name"],
                    valid_count=outcome["valid_count"],
                    invalid_count=outcome["invalid_count"],
                    valid_rate=outcome["valid_rate"],
                    threshold=outcome["threshold"],
                    is_valid=outcome["is_valid"],
                    column_id=outcome["column_id"],
                    rule_id=getattr(rule, "rule_id", None),
                    severity=getattr(rule, "severity", "medium"),
                    weight=getattr(rule, "weight", 1.0),
                ))

        return ValidationResults(expression_results=evaluated, scalar_results=scalar_results)

    def notNull(self, column_id, threshold):
        return self.applyRateRule("not_null", pl.col(column_id).is_not_null(), threshold, column_id)

    def regex(self, column_id, regex_pattern, threshold):
        return self.applyRateRule("regex", pl.col(column_id).str.contains(regex_pattern), threshold, column_id)

    def allowedValues(self, column_id, allowed_values, threshold):
        return self.applyRateRule("allowed_values", pl.col(column_id).is_in(allowed_values), threshold, column_id)

    def range(self, column_id, min_value, max_value, threshold):
        return self.applyRateRule("range", pl.col(column_id).is_between(min_value, max_value), threshold, column_id)

    def minLength(self, column_id, min_length, threshold):
        return self.applyRateRule("min_length", pl.col(column_id).str.len_chars() >= min_length, threshold, column_id)

    def maxLength(self, column_id, max_length, threshold):
        return self.applyRateRule("max_length", pl.col(column_id).str.len_chars() <= max_length, threshold, column_id)

    def parseableDate(self, column_id, date_format, threshold):
        return self.applyRateRule(
            "parseable_date",
            pl.col(column_id).str.strptime(pl.Date, date_format, strict=False).is_not_null(),
            threshold,
            column_id
        )

    def typeCastable(self, column_id, data_type, threshold):
        return self.applyRateRule(
            "type_castable",
            pl.col(column_id).cast(_resolve_dtype(data_type), strict=False).is_not_null(),
            threshold,
            column_id
        )

    def unique(self, column_id, threshold):
        return self.applyRateRule("unique", pl.col(column_id).is_unique(), threshold, column_id)

    def uniqueCombination(self, column_ids, threshold):
        return self.applyRateRule(
            "unique_combination",
            pl.struct(column_ids).is_unique(),
            threshold,
            columnIdOf({"column_ids": column_ids})
        )

    def duplicateRateBelow(self, column_id, threshold):
        # valid_rate = unique_rate = 1 - duplicate_rate; passes when duplicate_rate <= threshold
        return self.applyRateRule("duplicate_rate_below", pl.col(column_id).is_unique(), 1.0 - threshold, column_id)

    def schemaRequiredCols(self, column_ids):
        return all(col in self.columns for col in column_ids)

    def typeCheck(self, column_id, expected_type):
        return self.dataSchema[column_id] == _resolve_dtype(expected_type)

    def columnNotInSchema(self, column_id):
        return column_id not in self.columns

    def columnOrderCheck(self, column_id, expected_order):
        return self.columns.index(column_id) == expected_order

    def crossColumnConsistency(self, column_ids, threshold, consistency_rule):
        # the safe grammar ("end_date >= start_date") compiles to a polars
        # comparison; a null on either side is not valid (applyRateRule's
        # fill_null(False) counts those rows as failures)
        expression = parseConsistencyExpression(consistency_rule, column_ids)
        return self.applyRateRule(
            "cross_column_consistency",
            expression.toPolars(),
            threshold,
            columnIdOf({"column_ids": column_ids}),
        )

    def crossTableConsistency(self, table_name, column_id, threshold, consistency_rule: pl.Expr):
        raise NotImplementedError("Rule 'cross_table_consistency' is not implemented yet.")

    def dataFreshness(self, column_id, threshold):
        latest_timestamp = collectStreaming(
            self.lf.select(pl.col(column_id).cast(pl.Datetime, strict=False).max())
        ).item()
        if latest_timestamp is None:
            return False
        current_timestamp = _now()
        freshness = current_timestamp - latest_timestamp.replace(tzinfo=None)
        return freshness.days <= threshold



    def dataLatency(self, column_id, max_age_days, threshold):
        # a row is valid when its timestamp is at most max_age_days old;
        # threshold keeps its universal meaning (minimum share of valid rows).
        # Unparseable/null timestamps are not valid.
        cutoff = _now() - datetime.timedelta(days=max_age_days)
        return self.applyRateRule(
            "data_latency",
            pl.col(column_id).cast(pl.Datetime, strict=False) >= pl.lit(cutoff),
            threshold,
            column_id,
        )

    def customRule(self, rule_function, params):
        # custom rules are programmatic-only and receive an eager DataFrame,
        # the contract they were written against
        return rule_function(collectStreaming(self.lf), **params)
