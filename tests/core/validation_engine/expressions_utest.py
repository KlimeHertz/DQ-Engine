import unittest

import polars as pl

from source.core.validation_engine.expressions import (
    ConsistencyExpression,
    parseConsistencyExpression,
)


def evaluate(text, column_ids, df):
    expr = parseConsistencyExpression(text, column_ids).toPolars()
    return df.select(expr.alias("v"))["v"].to_list()


class TestGrammar(unittest.TestCase):
    def test_column_vs_column(self):
        expr = parseConsistencyExpression("end_date >= start_date", ["end_date", "start_date"])
        self.assertIsInstance(expr, ConsistencyExpression)
        self.assertEqual(expr.columns, ("end_date", "start_date"))

    def test_every_operator(self):
        df = pl.DataFrame({"a": [1, 2, 3], "b": [2, 2, 2]})
        expected = {
            ">=": [False, True, True],
            "<=": [True, True, False],
            ">": [False, False, True],
            "<": [True, False, False],
            "==": [False, True, False],
            "!=": [True, False, True],
        }
        for op, want in expected.items():
            self.assertEqual(evaluate(f"a {op} b", ["a", "b"], df), want, op)

    def test_column_vs_number(self):
        df = pl.DataFrame({"q": [0, 5, -1]})
        self.assertEqual(evaluate("q > 0", ["q"], df), [False, True, False])

    def test_column_vs_quoted_string(self):
        df = pl.DataFrame({"status": ["ok", "cancelled", "ok"]})
        self.assertEqual(evaluate("status != 'cancelled'", ["status"], df),
                         [True, False, True])

    def test_column_plus_offset(self):
        df = pl.DataFrame({"ship": [10, 40], "order": [5, 5]})
        self.assertEqual(evaluate("ship <= order + 30", ["ship", "order"], df),
                         [True, False])

    def test_column_minus_offset(self):
        df = pl.DataFrame({"a": [10.0, 1.0], "b": [12.5, 12.5]})
        self.assertEqual(evaluate("a >= b - 2.5", ["a", "b"], df), [True, False])

    def test_null_comparison_is_null(self):
        # applyRateRule's fill_null(False) turns these into failures
        df = pl.DataFrame({"a": [1, None], "b": [1, 1]})
        self.assertEqual(evaluate("a >= b", ["a", "b"], df), [True, None])


class TestRejections(unittest.TestCase):
    """The security cases: anything but a single comparison is refused."""

    def reject(self, text, column_ids=("a", "b")):
        with self.assertRaises(ValueError, msg=text) as cm:
            parseConsistencyExpression(text, list(column_ids))
        return str(cm.exception)

    def test_function_calls(self):
        self.reject("__import__('os') >= a")
        self.reject("len(a) >= b")

    def test_chained_comparisons(self):
        message = self.reject("a >= b >= 0")
        self.assertIn("one comparison", message)

    def test_boolean_chaining(self):
        self.reject("a >= b and b >= 0")
        self.reject("a >= b or 1 == 1")

    def test_arbitrary_python_tokens(self):
        self.reject("a >= b; import os")
        self.reject("a.__class__ == b")
        self.reject("[x for x in a] >= b")

    def test_missing_operator_or_operand(self):
        self.reject("a")
        self.reject("a >=")
        self.reject(">= b")
        self.reject("")
        self.reject(None)

    def test_no_column_at_all(self):
        message = self.reject("1 >= 0")
        self.assertIn("references no column", message)

    def test_undeclared_column(self):
        message = self.reject("a >= c", column_ids=("a", "b"))
        self.assertIn("'c'", message)
        self.assertIn("column_ids", message)

    def test_assignment_is_not_comparison(self):
        self.reject("a = b")


if __name__ == "__main__":
    unittest.main()
