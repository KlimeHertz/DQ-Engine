import unittest

import polars as pl
import pytest

from source.core.validation_engine.backends.factory import validatorFactory
from source.core.validation_engine.backends.polars_validator import polars_validator
from source.core.validation_engine.rules import parseRules
from source.helpers.errors import ValidatorBackendError

duckdb = pytest.importorskip("duckdb", reason="duckdb extra not installed")

from source.core.validation_engine.backends.duckdb_validator import (  # noqa: E402
    SUPPORTED_RULES,
    duckdb_validator,
)

# every rate rule the duckdb backend claims to support, with fixtures that
# exercise nulls, duplicates and boundary values
RATE_RULES = [
    {"rule_name": "not_null", "column_id": "age", "threshold": 0.5},
    {"rule_name": "regex", "column_id": "email",
     "regex_pattern": r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+$", "threshold": 0.5},
    {"rule_name": "allowed_values", "column_id": "status",
     "allowed_values": ["a", "b"], "threshold": 0.5},
    {"rule_name": "range", "column_id": "age", "min_value": 0, "max_value": 99,
     "threshold": 0.5},
    {"rule_name": "min_length", "column_id": "email", "min_length": 3, "threshold": 0.5},
    {"rule_name": "max_length", "column_id": "email", "max_length": 50, "threshold": 0.5},
    {"rule_name": "unique", "column_id": "age", "threshold": 0.5},
    {"rule_name": "unique_combination", "column_ids": ["age", "status"], "threshold": 0.5},
    {"rule_name": "duplicate_rate_below", "column_id": "status", "threshold": 0.5},
]


def make_data():
    return pl.DataFrame({
        "age": [25, 30, None, 30, 45],
        "email": ["a@x.io", "bad", None, "c@y.io", "d@z.io"],
        "status": ["a", "b", "zz", "a", "b"],
    })


class TestBackendParity(unittest.TestCase):
    """
    The multi-backend contract: for every supported rate rule, the duckdb
    backend returns exactly the RuleOutcome the polars backend returns.
    """

    def test_identical_outcomes_across_backends(self):
        rules = parseRules(RATE_RULES)
        expected = polars_validator(make_data()).validate(rules)
        actual = duckdb_validator(make_data()).validate(rules)
        self.assertEqual(expected.expression_results, actual.expression_results)

    def test_parity_holds_for_lazyframe_input(self):
        rules = parseRules(RATE_RULES)
        expected = polars_validator(make_data().lazy()).validate(rules)
        actual = duckdb_validator(make_data().lazy()).validate(rules)
        self.assertEqual(expected.expression_results, actual.expression_results)

    def test_every_claimed_rule_is_exercised(self):
        self.assertEqual({r["rule_name"] for r in RATE_RULES}, set(SUPPORTED_RULES))


class TestSupports(unittest.TestCase):
    def test_supports_rate_rules_only(self):
        validator = duckdb_validator(make_data())
        supported = parseRules(RATE_RULES)
        for rule in supported:
            self.assertTrue(validator.supports(rule), rule.name)
        unsupported = parseRules([
            {"rule_name": "type_check", "column_id": "age", "expected_type": "int64"},
            {"rule_name": "parseable_date", "column_id": "email",
             "date_format": "%Y-%m-%d", "threshold": 0.5},
        ])
        for rule in unsupported:
            self.assertFalse(validator.supports(rule), rule.name)

    def test_validate_rejects_unsupported_rule(self):
        validator = duckdb_validator(make_data())
        rules = parseRules([{"rule_name": "type_check", "column_id": "age",
                             "expected_type": "int64"}])
        with self.assertRaises(ValueError):
            validator.validate(rules)

    def test_unknown_column_is_rejected_not_injected(self):
        validator = duckdb_validator(make_data())
        rules = parseRules([{"rule_name": "not_null",
                             "column_id": 'x"; DROP TABLE dataset; --', "threshold": 0.5}])
        with self.assertRaises(ValueError):
            validator.validate(rules)


class TestFactory(unittest.TestCase):
    def test_polars_is_the_default(self):
        validator = validatorFactory.get("polars", make_data())
        self.assertIsInstance(validator, polars_validator)

    def test_duckdb_dispatch(self):
        validator = validatorFactory.get("duckdb", make_data())
        self.assertIsInstance(validator, duckdb_validator)

    def test_unknown_backend_raises_with_exit_code_2(self):
        with self.assertRaises(ValidatorBackendError) as cm:
            validatorFactory.get("spark", make_data())
        self.assertEqual(cm.exception.error_code, "E042")
        self.assertEqual(cm.exception.exit_code, 2)


if __name__ == "__main__":
    unittest.main()
