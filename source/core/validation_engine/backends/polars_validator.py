from source.core.validation_engine.backends.avalidator import AValidator
import polars as pl
from dataclasses import dataclass
import datetime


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


@dataclass(frozen=True)
class RuleResult:
    rule_name: str
    resultExpr: pl.Expr
    column_id: str = None


class polars_validator(AValidator):
    """
    This class is responsible for validating data using the Polars library. It provides methods to apply various validation rules on a Polars DataFrame and returns the results of these validations.
    the class is initialized with a Polars DataFrame and collects its schema and column names for validation purposes.
    the results of the validation rules are returned as a dictionary containing both expression-based results and scalar results.
    """
    def __init__(self, data: pl.DataFrame):
        self.data = data
        ldf = data.lazy()
        self.dataSchema = ldf.collect_schema()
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

    def validate(self, rules):
        dispatch = {
            "not_null": self.notNull,
            "regex": self.regex,
            "allowed_values": self.allowedValues,
            "range": self.range,
            "min_length": self.minLength,
            "max_length": self.maxLength,
            "parseable_date": self.parseableDate,
            "type_castable": self.typeCastable,
            "unique": self.unique,
            "unique_combination": self.uniqueCombination,
            "duplicate_rate_below": self.duplicateRateBelow,
            "schema_required_cols": self.schemaRequiredCols,
            "type_check": self.typeCheck,
            "column_not_in_schema": self.columnNotInSchema,
            "column_order_check": self.columnOrderCheck,
            "cross_column_consistency": self.crossColumnConsistency,
            "cross_table_consistency": self.crossTableConsistency,
            "data_freshness": self.dataFreshness,
            "data_latency": self.dataLatency,
            "custom_rule": self.customRule,
        }

        expr_results = []
        scalar_results = []

        for rule in rules:
            rule_name = rule["rule_name"]
            if rule_name not in dispatch:
                raise ValueError(f"Unknown rule '{rule_name}'.")
            params = {k: v for k, v in rule.items() if k != "rule_name"}
            result = dispatch[rule_name](**params)
            if isinstance(result, RuleResult):
                expr_results.append(result)
            else:
                scalar_results.append({
                    "rule_name": rule_name,
                    "result": result,
                    "column_id": self.__columnIdOf(params),
                })

        evaluated = []
        if expr_results:
            exprs = [r.resultExpr.alias(f"rule_{i}") for i, r in enumerate(expr_results)]
            row = self.data.select(exprs).row(0, named=True)
            evaluated = [row[f"rule_{i}"] for i in range(len(expr_results))]

        return {"expression_results": evaluated, "scalar_results": scalar_results}

    @staticmethod
    def __columnIdOf(params: dict) -> str:
        """
        Extracts the column attribution from rule params: 'column_id' as-is, or
        'column_ids' joined with commas for multi-column rules.
        @param params : The rule parameters (without rule_name).
        @return       : The column attribution, or None for table-level rules.
        """
        if params.get("column_id") is not None:
            return str(params["column_id"])
        column_ids = params.get("column_ids")
        if isinstance(column_ids, (list, tuple)):
            return ",".join(str(c) for c in column_ids)
        return None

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
            self.__columnIdOf({"column_ids": column_ids})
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

    def crossColumnConsistency(self, column_ids, threshold, consistency_rule: pl.Expr):
        raise NotImplementedError("Rule 'cross_column_consistency' is not implemented yet.")

    def crossTableConsistency(self, table_name, column_id, threshold, consistency_rule: pl.Expr):
        raise NotImplementedError("Rule 'cross_table_consistency' is not implemented yet.")

    def dataFreshness(self, column_id, threshold):
        latest_timestamp = self.data[column_id].cast(pl.Datetime, strict=False).max()
        if latest_timestamp is None:
            return False
        current_timestamp = datetime.datetime.now()
        freshness = current_timestamp - latest_timestamp.replace(tzinfo=None)
        return freshness.days <= threshold

    def dataLatency(self, column_id, threshold):
        raise NotImplementedError("Rule 'data_latency' is not implemented yet.")

    def customRule(self, rule_function, params):
        return rule_function(self.data, **params)
