import datetime
import unittest
from dataclasses import FrozenInstanceError

import polars as pl

from source.core.validation_engine.backends.polars_validator import RuleResult, polars_validator
from source.core.validation_engine.rules import Rule, parseRules


def eval_rule(data: pl.DataFrame, result: RuleResult) -> dict:
    return data.select(result.resultExpr).row(0, named=True)["rule_result"]


class TestInit(unittest.TestCase):
    def test_normalizes_input_to_a_lazyframe(self):
        df = pl.DataFrame({"a": [1, 2, 3]})
        validator = polars_validator(df)
        self.assertIsInstance(validator.lf, pl.LazyFrame)

    def test_accepts_a_lazyframe(self):
        lf = pl.DataFrame({"a": [1, 2, 3]}).lazy()
        validator = polars_validator(lf)
        self.assertIs(validator.lf, lf)

    def test_columns_list(self):
        df = pl.DataFrame({"a": [1], "b": [2]})
        validator = polars_validator(df)
        self.assertEqual(validator.columns, ["a", "b"])

    def test_data_schema_matches_dataframe_schema(self):
        df = pl.DataFrame({"a": [1], "b": ["x"]})
        validator = polars_validator(df)
        self.assertEqual(validator.dataSchema["a"], df.schema["a"])
        self.assertEqual(validator.dataSchema["b"], df.schema["b"])


class TestRuleResult(unittest.TestCase):
    def test_is_frozen(self):
        rr = RuleResult(rule_name="x", resultExpr=pl.lit(True))
        with self.assertRaises(FrozenInstanceError):
            rr.rule_name = "y"


class TestApplyRateRule(unittest.TestCase):
    def setUp(self):
        self.df = pl.DataFrame({"x": [1, 2, None, 4]})
        self.validator = polars_validator(self.df)

    def test_returns_rule_result(self):
        result = self.validator.applyRateRule("test_rule", pl.col("x").is_not_null(), 0.5)
        self.assertIsInstance(result, RuleResult)

    def test_rule_name_preserved(self):
        result = self.validator.applyRateRule("test_rule", pl.col("x").is_not_null(), 0.5)
        self.assertEqual(result.rule_name, "test_rule")

    def test_valid_and_invalid_counts(self):
        result = self.validator.applyRateRule("test_rule", pl.col("x").is_not_null(), 0.5)
        evaluated = eval_rule(self.df, result)
        self.assertEqual(evaluated["valid_count"], 3)
        self.assertEqual(evaluated["invalid_count"], 1)

    def test_valid_rate(self):
        result = self.validator.applyRateRule("test_rule", pl.col("x").is_not_null(), 0.5)
        evaluated = eval_rule(self.df, result)
        self.assertAlmostEqual(evaluated["valid_rate"], 0.75)

    def test_is_valid_true_when_rate_meets_threshold(self):
        result = self.validator.applyRateRule("test_rule", pl.col("x").is_not_null(), 0.5)
        evaluated = eval_rule(self.df, result)
        self.assertTrue(evaluated["is_valid"])

    def test_is_valid_false_when_rate_below_threshold(self):
        result = self.validator.applyRateRule("test_rule", pl.col("x").is_not_null(), 0.9)
        evaluated = eval_rule(self.df, result)
        self.assertFalse(evaluated["is_valid"])

    def test_null_expr_result_treated_as_invalid(self):
        df = pl.DataFrame({"x": [1, None]})
        validator = polars_validator(df)
        result = validator.applyRateRule("nullable_expr", pl.col("x") > 0, 0.5)
        evaluated = eval_rule(df, result)
        self.assertEqual(evaluated["invalid_count"], 1)


class TestNotNull(unittest.TestCase):
    def test_counts_nulls_as_invalid(self):
        df = pl.DataFrame({"a": [1, None, 3]})
        validator = polars_validator(df)
        evaluated = eval_rule(df, validator.notNull("a", 0.5))
        self.assertEqual(evaluated["valid_count"], 2)
        self.assertEqual(evaluated["invalid_count"], 1)


class TestRegex(unittest.TestCase):
    def test_counts_matches(self):
        df = pl.DataFrame({"a": ["abc123", "xyz", "a1b2"]})
        validator = polars_validator(df)
        evaluated = eval_rule(df, validator.regex("a", r"\d", 0.5))
        self.assertEqual(evaluated["valid_count"], 2)


class TestAllowedValues(unittest.TestCase):
    def test_counts_allowed(self):
        df = pl.DataFrame({"a": ["x", "y", "z"]})
        validator = polars_validator(df)
        evaluated = eval_rule(df, validator.allowedValues("a", ["x", "y"], 0.5))
        self.assertEqual(evaluated["valid_count"], 2)


class TestRange(unittest.TestCase):
    def test_counts_in_range_inclusive(self):
        df = pl.DataFrame({"a": [1, 5, 10, 15]})
        validator = polars_validator(df)
        evaluated = eval_rule(df, validator.range("a", 1, 10, 0.5))
        self.assertEqual(evaluated["valid_count"], 3)


class TestMinLength(unittest.TestCase):
    def test_counts_min_length(self):
        df = pl.DataFrame({"a": ["ab", "abcd", "a"]})
        validator = polars_validator(df)
        evaluated = eval_rule(df, validator.minLength("a", 2, 0.5))
        self.assertEqual(evaluated["valid_count"], 2)


class TestMaxLength(unittest.TestCase):
    def test_counts_max_length(self):
        df = pl.DataFrame({"a": ["ab", "abcd", "a"]})
        validator = polars_validator(df)
        evaluated = eval_rule(df, validator.maxLength("a", 2, 0.5))
        self.assertEqual(evaluated["valid_count"], 2)


class TestParseableDate(unittest.TestCase):
    def test_counts_parseable(self):
        df = pl.DataFrame({"a": ["2024-01-01", "not-a-date", "2024-02-02"]})
        validator = polars_validator(df)
        evaluated = eval_rule(df, validator.parseableDate("a", "%Y-%m-%d", 0.5))
        self.assertEqual(evaluated["valid_count"], 2)


class TestTypeCastable(unittest.TestCase):
    def test_counts_castable(self):
        df = pl.DataFrame({"a": ["1", "2", "abc"]})
        validator = polars_validator(df)
        evaluated = eval_rule(df, validator.typeCastable("a", pl.Int64, 0.5))
        self.assertEqual(evaluated["valid_count"], 2)


class TestUnique(unittest.TestCase):
    def test_counts_unique(self):
        df = pl.DataFrame({"a": [1, 1, 2, 3]})
        validator = polars_validator(df)
        evaluated = eval_rule(df, validator.unique("a", 0.5))
        self.assertEqual(evaluated["valid_count"], 2)


class TestUniqueCombination(unittest.TestCase):
    def test_all_combinations_unique(self):
        df = pl.DataFrame({"a": [1, 1, 2], "b": [1, 2, 2]})
        validator = polars_validator(df)
        evaluated = eval_rule(df, validator.uniqueCombination(["a", "b"], 0.5))
        self.assertEqual(evaluated["valid_count"], 3)

    def test_duplicate_combinations_excluded(self):
        df = pl.DataFrame({"a": [1, 1, 2], "b": [1, 1, 2]})
        validator = polars_validator(df)
        evaluated = eval_rule(df, validator.uniqueCombination(["a", "b"], 0.5))
        self.assertEqual(evaluated["valid_count"], 1)


class TestDuplicateRateBelow(unittest.TestCase):
    def test_passes_when_duplicate_rate_at_threshold(self):
        # is_unique(): [True, True, False, False] -> valid_rate=0.5; passes since threshold=0.5
        df = pl.DataFrame({"a": [1, 2, 3, 3]})
        validator = polars_validator(df)
        evaluated = eval_rule(df, validator.duplicateRateBelow("a", 0.5))
        self.assertTrue(evaluated["is_valid"])

    def test_fails_when_duplicate_rate_exceeds_threshold(self):
        # is_unique(): [False, False, False, True] -> duplicate_rate=0.75 > threshold=0.5
        df = pl.DataFrame({"a": [1, 1, 1, 4]})
        validator = polars_validator(df)
        evaluated = eval_rule(df, validator.duplicateRateBelow("a", 0.5))
        self.assertFalse(evaluated["is_valid"])


class TestSchemaRequiredCols(unittest.TestCase):
    def test_all_present_returns_true(self):
        df = pl.DataFrame({"a": [1], "b": [2]})
        validator = polars_validator(df)
        self.assertTrue(validator.schemaRequiredCols(["a", "b"]))

    def test_missing_column_returns_false(self):
        df = pl.DataFrame({"a": [1]})
        validator = polars_validator(df)
        self.assertFalse(validator.schemaRequiredCols(["a", "b"]))


class TestTypeCheck(unittest.TestCase):
    def test_matching_type_returns_true(self):
        df = pl.DataFrame({"a": [1, 2, 3]})
        validator = polars_validator(df)
        self.assertTrue(validator.typeCheck("a", pl.Int64))

    def test_mismatched_type_returns_false(self):
        df = pl.DataFrame({"a": [1, 2, 3]})
        validator = polars_validator(df)
        self.assertFalse(validator.typeCheck("a", pl.String))


class TestColumnNotInSchema(unittest.TestCase):
    def test_missing_column_returns_true(self):
        df = pl.DataFrame({"a": [1]})
        validator = polars_validator(df)
        self.assertTrue(validator.columnNotInSchema("z"))

    def test_present_column_returns_false(self):
        df = pl.DataFrame({"a": [1]})
        validator = polars_validator(df)
        self.assertFalse(validator.columnNotInSchema("a"))


class TestColumnOrderCheck(unittest.TestCase):
    def test_correct_position_returns_true(self):
        df = pl.DataFrame({"a": [1], "b": [2], "c": [3]})
        validator = polars_validator(df)
        self.assertTrue(validator.columnOrderCheck("b", 1))

    def test_incorrect_position_returns_false(self):
        df = pl.DataFrame({"a": [1], "b": [2], "c": [3]})
        validator = polars_validator(df)
        self.assertFalse(validator.columnOrderCheck("b", 0))

    def test_missing_column_raises_value_error(self):
        df = pl.DataFrame({"a": [1]})
        validator = polars_validator(df)
        with self.assertRaises(ValueError):
            validator.columnOrderCheck("z", 0)


class TestCrossColumnConsistency(unittest.TestCase):
    def test_counts_rows_satisfying_the_rule(self):
        df = pl.DataFrame({"start": [1, 5, 9], "end": [2, 4, 9]})
        validator = polars_validator(df)
        evaluated = eval_rule(df, validator.crossColumnConsistency(
            ["end", "start"], 0.5, "end >= start"))
        self.assertEqual(evaluated["valid_count"], 2)   # 2>=1, 4>=5 no, 9>=9
        self.assertEqual(evaluated["invalid_count"], 1)

    def test_null_rows_count_as_failures(self):
        df = pl.DataFrame({"a": [1, None, 3], "b": [1, 1, None]})
        validator = polars_validator(df)
        evaluated = eval_rule(df, validator.crossColumnConsistency(["a", "b"], 0.5, "a >= b"))
        self.assertEqual(evaluated["valid_count"], 1)
        self.assertEqual(evaluated["invalid_count"], 2)

    def test_offset_and_literal_forms(self):
        df = pl.DataFrame({"ship": [10, 40], "order": [5, 5]})
        validator = polars_validator(df)
        evaluated = eval_rule(df, validator.crossColumnConsistency(
            ["ship", "order"], 0.5, "ship <= order + 30"))
        self.assertEqual(evaluated["valid_count"], 1)

    def test_column_attribution_joins_the_columns(self):
        df = pl.DataFrame({"a": [1], "b": [1]})
        validator = polars_validator(df)
        result = validator.crossColumnConsistency(["a", "b"], 0.5, "a >= b")
        self.assertEqual(result.column_id, "a,b")

    def test_load_time_rejection_of_bad_grammar(self):
        from source.helpers.errors import ConfigLoadError
        with self.assertRaises(ConfigLoadError) as cm:
            parseRules([{"rule_name": "cross_column_consistency",
                         "column_ids": ["a", "b"], "threshold": 0.5,
                         "consistency_rule": "a >= b or 1 == 1"}], source="rules.yaml")
        self.assertIn("rules.yaml", str(cm.exception))

    def test_end_to_end_through_validate(self):
        df = pl.DataFrame({"start": [1, 5], "end": [2, 4]})
        rules = parseRules([{"rule_name": "cross_column_consistency",
                             "column_ids": ["end", "start"], "threshold": 0.4,
                             "consistency_rule": "end >= start"}])
        results = polars_validator(df).validate(rules)
        outcome = results.expression_results[0]
        self.assertEqual(outcome.valid_count, 1)
        self.assertTrue(outcome.is_valid)


class TestDataLatency(unittest.TestCase):
    def frozen(self, validator_module, when):
        from unittest.mock import patch
        return patch(f"{validator_module}._now", return_value=when)

    def test_rows_within_max_age_are_valid(self):
        import source.core.validation_engine.backends.polars_validator as module
        now = datetime.datetime(2026, 7, 13, 12, 0, 0)
        df = pl.DataFrame({"ts": [
            datetime.datetime(2026, 7, 12),   # 1.5 days old — within 2
            datetime.datetime(2026, 7, 1),    # 12 days old — too old
            None,                             # unparseable/null — invalid
        ]})
        with self.frozen(module.__name__, now):
            validator = polars_validator(df)
            evaluated = eval_rule(df, validator.dataLatency("ts", 2, 0.5))
        self.assertEqual(evaluated["valid_count"], 1)
        self.assertEqual(evaluated["invalid_count"], 2)

    def test_end_to_end_through_parse_and_validate(self):
        import source.core.validation_engine.backends.polars_validator as module
        now = datetime.datetime(2026, 7, 13, 12, 0, 0)
        df = pl.DataFrame({"ts": [datetime.datetime(2026, 7, 13, 6, 0, 0)]})
        rules = parseRules([{"rule_name": "data_latency", "column_id": "ts",
                             "max_age_days": 1, "threshold": 1.0}])
        with self.frozen(module.__name__, now):
            results = polars_validator(df).validate(rules)
        self.assertTrue(results.expression_results[0].is_valid)


class TestUnimplementedStubs(unittest.TestCase):
    def setUp(self):
        self.df = pl.DataFrame({"a": [1], "b": [2]})
        self.validator = polars_validator(self.df)

    def test_cross_table_consistency_raises(self):
        with self.assertRaises(NotImplementedError):
            self.validator.crossTableConsistency("other_table", "a", 0.5, pl.col("a"))


class TestDataFreshness(unittest.TestCase):
    def test_fresh_timestamp_within_threshold(self):
        recent = datetime.datetime.now() - datetime.timedelta(hours=1)
        df = pl.DataFrame({"ts": [recent]})
        validator = polars_validator(df)
        self.assertTrue(validator.dataFreshness("ts", 1))

    def test_stale_timestamp_exceeds_threshold(self):
        old = datetime.datetime.now() - datetime.timedelta(days=10)
        df = pl.DataFrame({"ts": [old]})
        validator = polars_validator(df)
        self.assertFalse(validator.dataFreshness("ts", 1))

    def test_all_null_column_returns_false(self):
        df = pl.DataFrame({"ts": pl.Series([None], dtype=pl.Datetime)})
        validator = polars_validator(df)
        self.assertFalse(validator.dataFreshness("ts", 1))


class TestCustomRule(unittest.TestCase):
    def test_calls_function_with_data_and_params(self):
        df = pl.DataFrame({"a": [1, 2, 3]})
        validator = polars_validator(df)

        def rule_fn(data, multiplier):
            return data["a"].sum() * multiplier

        result = validator.customRule(rule_fn, {"multiplier": 2})
        self.assertEqual(result, 12)


class TestValidate(unittest.TestCase):
    def setUp(self):
        self.df = pl.DataFrame({"a": [1, 2, None, 4]})
        self.validator = polars_validator(self.df)

    def test_unknown_rule_raises_value_error(self):
        # programmatically-built rules bypass parseRules, so validate() keeps
        # its own guard against names missing from the catalogue
        rogue = Rule(rule_id="x#0", name="not_a_real_rule", dimension="?", params={})
        with self.assertRaises(ValueError):
            self.validator.validate([rogue])

    def test_single_rate_rule_in_expression_results(self):
        rules = [{"rule_name": "not_null", "column_id": "a", "threshold": 0.5}]
        result = self.validator.validate(parseRules(rules))
        self.assertEqual(len(result.expression_results), 1)
        self.assertEqual(result.expression_results[0].rule_name, "not_null")

    def test_scalar_rule_in_scalar_results(self):
        rules = [{"rule_name": "column_not_in_schema", "column_id": "z"}]
        result = self.validator.validate(parseRules(rules))
        self.assertEqual(len(result.scalar_results), 1)
        self.assertEqual(result.scalar_results[0].rule_name, "column_not_in_schema")
        self.assertTrue(result.scalar_results[0].result)

    def test_multiple_rate_rules_do_not_collide(self):
        # Regression test: applyRateRule previously aliased every expression
        # to the literal string "rule_result". Selecting more than one such
        # expression in a single validate() call raised a Polars duplicate
        # column error. validate() now aliases each expression uniquely
        # before evaluating them together.
        rules = [
            {"rule_name": "not_null", "column_id": "a", "threshold": 0.5},
            {"rule_name": "unique", "column_id": "a", "threshold": 0.5},
        ]
        result = self.validator.validate(parseRules(rules))
        self.assertEqual(len(result.expression_results), 2)
        rule_names = [r.rule_name for r in result.expression_results]
        self.assertEqual(rule_names, ["not_null", "unique"])

    def test_mixed_rate_and_scalar_rules(self):
        rules = [
            {"rule_name": "not_null", "column_id": "a", "threshold": 0.5},
            {"rule_name": "column_not_in_schema", "column_id": "z"},
        ]
        result = self.validator.validate(parseRules(rules))
        self.assertEqual(len(result.expression_results), 1)
        self.assertEqual(len(result.scalar_results), 1)

    def test_no_rules_returns_empty_results(self):
        result = self.validator.validate([])
        self.assertEqual(result.expression_results, [])
        self.assertEqual(result.scalar_results, [])

    def test_repeated_rule_type_on_different_columns_both_present(self):
        # Regression test: results must not be keyed/collapsed by rule_name,
        # since the same rule type can be applied to multiple columns.
        df = pl.DataFrame({"a": [1, None], "b": [1, 2]})
        validator = polars_validator(df)
        rules = [
            {"rule_name": "not_null", "column_id": "a", "threshold": 0.5},
            {"rule_name": "not_null", "column_id": "b", "threshold": 0.5},
        ]
        result = validator.validate(parseRules(rules))
        self.assertEqual(len(result.expression_results), 2)
        valid_counts = [r.valid_count for r in result.expression_results]
        self.assertEqual(valid_counts, [1, 2])


class TestColumnAttribution(unittest.TestCase):
    """
    Guards §2.1: validation results carry the column they were evaluated on,
    so the same rule type on different columns is distinguishable downstream.
    """

    def setUp(self):
        self.df = pl.DataFrame({"a": [1, None], "b": [1, 2]})
        self.validator = polars_validator(self.df)

    def test_rule_result_carries_column_id(self):
        result = self.validator.notNull("a", 0.5)
        self.assertEqual(result.column_id, "a")

    def test_expression_result_carries_column_id(self):
        rules = [{"rule_name": "not_null", "column_id": "a", "threshold": 0.5}]
        result = self.validator.validate(parseRules(rules))
        self.assertEqual(result.expression_results[0].column_id, "a")

    def test_same_rule_on_two_columns_is_distinguishable(self):
        rules = [
            {"rule_name": "not_null", "column_id": "a", "threshold": 0.5},
            {"rule_name": "not_null", "column_id": "b", "threshold": 0.5},
        ]
        result = self.validator.validate(parseRules(rules))
        columns = [r.column_id for r in result.expression_results]
        self.assertEqual(columns, ["a", "b"])

    def test_unique_combination_joins_column_ids(self):
        rules = [{"rule_name": "unique_combination", "column_ids": ["a", "b"], "threshold": 0.5}]
        result = self.validator.validate(parseRules(rules))
        self.assertEqual(result.expression_results[0].column_id, "a,b")

    def test_scalar_result_carries_column_id(self):
        rules = [{"rule_name": "column_not_in_schema", "column_id": "z"}]
        result = self.validator.validate(parseRules(rules))
        self.assertEqual(result.scalar_results[0].column_id, "z")

    def test_scalar_multi_column_rule_joins_column_ids(self):
        rules = [{"rule_name": "schema_required_cols", "column_ids": ["a", "b"]}]
        result = self.validator.validate(parseRules(rules))
        self.assertEqual(result.scalar_results[0].column_id, "a,b")


class TestLazyEagerParity(unittest.TestCase):
    """
    The lazy/streaming migration must not change a single outcome: validating
    a DataFrame and validating its LazyFrame produce identical results across
    every rate-rule type and the scalar rules.
    """

    RULES = [
        {"rule_name": "not_null", "column_id": "age", "threshold": 0.5},
        {"rule_name": "regex", "column_id": "email",
         "regex_pattern": r"^[^@]+@[^@]+$", "threshold": 0.5},
        {"rule_name": "allowed_values", "column_id": "status",
         "allowed_values": ["a", "b"], "threshold": 0.5},
        {"rule_name": "range", "column_id": "age", "min_value": 0, "max_value": 99,
         "threshold": 0.5},
        {"rule_name": "min_length", "column_id": "email", "min_length": 3, "threshold": 0.5},
        {"rule_name": "max_length", "column_id": "email", "max_length": 50, "threshold": 0.5},
        {"rule_name": "unique", "column_id": "age", "threshold": 0.5},
        {"rule_name": "unique_combination", "column_ids": ["age", "status"], "threshold": 0.5},
        {"rule_name": "duplicate_rate_below", "column_id": "status", "threshold": 0.5},
        {"rule_name": "type_castable", "column_id": "age_str", "data_type": "int64",
         "threshold": 0.5},
        {"rule_name": "parseable_date", "column_id": "when", "date_format": "%Y-%m-%d",
         "threshold": 0.5},
        {"rule_name": "schema_required_cols", "column_ids": ["age", "email"]},
        {"rule_name": "type_check", "column_id": "age", "expected_type": "int64"},
        {"rule_name": "column_not_in_schema", "column_id": "ghost"},
        {"rule_name": "column_order_check", "column_id": "age", "expected_order": 0},
    ]

    def make_data(self):
        return pl.DataFrame({
            "age": [25, 30, None, 30, 45],
            "email": ["a@x.io", "bad", None, "c@y.io", "d@z.io"],
            "status": ["a", "b", "zz", "a", "b"],
            "age_str": ["25", "x", "31", "7", "9"],
            "when": ["2025-01-01", "nope", "2025-03-05", None, "2025-12-31"],
        })

    def test_identical_outcomes_for_dataframe_and_lazyframe(self):
        rules = parseRules(self.RULES)
        eager = polars_validator(self.make_data()).validate(rules)
        lazy = polars_validator(self.make_data().lazy()).validate(rules)
        self.assertEqual(eager.expression_results, lazy.expression_results)
        self.assertEqual(eager.scalar_results, lazy.scalar_results)


if __name__ == "__main__":
    unittest.main()
