from source.core.validation_engine.backends.avalidator import AValidator
import polars as pl
from dataclasses import dataclass
import datetime


@dataclass(frozen=True)
class RuleResult:
    rule_name: str
    resultExpr: pl.Expr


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

    def applyRateRule(self, rule_name: str, valid_expr: pl.Expr, threshold: float):
        valid = valid_expr.fill_null(False)
        total = pl.len()
        validCount = valid.cast(pl.Int64).sum()
        invalidCount = total - validCount
        validRate = validCount / total

        result_expr = pl.struct([
            pl.lit(rule_name).alias("rule_name"),
            validCount.alias("valid_count"),
            invalidCount.alias("invalid_count"),
            validRate.alias("valid_rate"),
            pl.lit(threshold).alias("threshold"),
            (validRate >= threshold).alias("is_valid")
        ]).alias("rule_result")

        return RuleResult(rule_name=rule_name, resultExpr=result_expr)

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
                scalar_results.append({"rule_name": rule_name, "result": result})

        evaluated = []
        if expr_results:
            exprs = [r.resultExpr.alias(f"rule_{i}") for i, r in enumerate(expr_results)]
            row = self.data.select(exprs).row(0, named=True)
            evaluated = [row[f"rule_{i}"] for i in range(len(expr_results))]

        return {"expression_results": evaluated, "scalar_results": scalar_results}

    def notNull(self, column_id, threshold):
        return self.applyRateRule("not_null", pl.col(column_id).is_not_null(), threshold)

    def regex(self, column_id, regex_pattern, threshold):
        return self.applyRateRule("regex", pl.col(column_id).str.contains(regex_pattern), threshold)

    def allowedValues(self, column_id, allowed_values, threshold):
        return self.applyRateRule("allowed_values", pl.col(column_id).is_in(allowed_values), threshold)

    def range(self, column_id, min_value, max_value, threshold):
        return self.applyRateRule("range", pl.col(column_id).is_between(min_value, max_value), threshold)

    def minLength(self, column_id, min_length, threshold):
        return self.applyRateRule("min_length", pl.col(column_id).str.len_chars() >= min_length, threshold)

    def maxLength(self, column_id, max_length, threshold):
        return self.applyRateRule("max_length", pl.col(column_id).str.len_chars() <= max_length, threshold)

    def parseableDate(self, column_id, date_format, threshold):
        return self.applyRateRule(
            "parseable_date",
            pl.col(column_id).str.strptime(pl.Date, date_format, strict=False).is_not_null(),
            threshold
        )

    def typeCastable(self, column_id, data_type, threshold):
        return self.applyRateRule(
            "type_castable",
            pl.col(column_id).cast(data_type, strict=False).is_not_null(),
            threshold
        )

    def unique(self, column_id, threshold):
        return self.applyRateRule("unique", pl.col(column_id).is_unique(), threshold)

    def uniqueCombination(self, column_ids, threshold):
        return self.applyRateRule("unique_combination", pl.struct(column_ids).is_unique(), threshold)

    def duplicateRateBelow(self, column_id, threshold):
        # valid_rate = unique_rate = 1 - duplicate_rate; passes when duplicate_rate <= threshold
        return self.applyRateRule("duplicate_rate_below", pl.col(column_id).is_unique(), 1.0 - threshold)

    def schemaRequiredCols(self, column_ids):
        return all(col in self.columns for col in column_ids)

    def typeCheck(self, column_id, expected_type):
        return self.dataSchema[column_id] == expected_type

    def columnNotInSchema(self, column_id):
        return column_id not in self.columns

    def columnOrderCheck(self, column_id, expected_order):
        return self.columns.index(column_id) == expected_order

    def crossColumnConsistency(self, column_ids, threshold, consistency_rule: pl.Expr):
        pass

    def crossTableConsistency(self, table_name, column_id, threshold, consistency_rule: pl.Expr):
        pass

    def dataFreshness(self, column_id, threshold):
        latest_timestamp = self.data[column_id].cast(pl.Datetime, strict=False).max()
        if latest_timestamp is None:
            return False
        current_timestamp = datetime.datetime.now()
        freshness = current_timestamp - latest_timestamp.replace(tzinfo=None)
        return freshness.days <= threshold

    def dataLatency(self, column_id, threshold):
        pass

    def customRule(self, rule_function, params):
        return rule_function(self.data, **params)
