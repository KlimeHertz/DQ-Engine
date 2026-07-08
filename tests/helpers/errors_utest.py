import unittest

from source.helpers.errors import (
    CSVReadError,
    DQEngineError,
    ErrorSeverity,
    ProfilingError,
)


class _WarningError(DQEngineError):
    error_code = "T040"
    error_msg  = "Warning msg"
    severity   = ErrorSeverity.WARNING


class _CriticalError(DQEngineError):
    error_code = "T042"
    error_msg  = "Critical msg"
    severity   = ErrorSeverity.CRITICAL


class TestDQEngineErrorInit(unittest.TestCase):
    def test_is_an_exception(self):
        self.assertIsInstance(DQEngineError(), Exception)

    def test_subclass_is_dq_engine_error(self):
        self.assertIsInstance(CSVReadError(), DQEngineError)

    def test_subclass_sets_error_code(self):
        self.assertEqual(CSVReadError().error_code, "E019")

    def test_subclass_sets_error_msg(self):
        self.assertEqual(CSVReadError().error_msg, "Failed to read CSV file")

    def test_default_severity_is_error(self):
        self.assertEqual(CSVReadError().severity, ErrorSeverity.ERROR)

    def test_details_is_stored(self):
        e = ProfilingError("some detail")
        self.assertEqual(e.details, "some detail")

    def test_details_defaults_to_none(self):
        self.assertIsNone(ProfilingError().details)

    def test_can_be_raised_and_caught_as_base(self):
        with self.assertRaises(DQEngineError):
            raise CSVReadError("boom")


class TestDQEngineErrorDisplay(unittest.TestCase):
    def test_str_contains_error_code(self):
        self.assertIn("E019", str(CSVReadError()))

    def test_str_contains_error_message(self):
        self.assertIn("Failed to read CSV file", str(CSVReadError()))

    def test_str_contains_severity(self):
        self.assertIn("ERROR", str(CSVReadError()))

    def test_str_with_details_includes_details(self):
        self.assertIn("extra info", str(CSVReadError("extra info")))

    def test_repr_contains_class_name(self):
        self.assertIn("CSVReadError", repr(CSVReadError()))

    def test_repr_contains_error_code(self):
        self.assertIn("E019", repr(CSVReadError()))


class TestDQEngineErrorHasNoLoggingSideEffect(unittest.TestCase):
    """
    Guards §2.6: constructing an exception must not log. Errors are logged once
    at the boundary that handles them (cli_guard), so a caught-and-handled or
    retried error never produces a false-alarm log line.
    """

    def test_constructing_error_does_not_log(self):
        with self.assertNoLogs("dq_engine", level="DEBUG"):
            CSVReadError("some detail")

    def test_constructing_warning_severity_does_not_log(self):
        with self.assertNoLogs("dq_engine", level="DEBUG"):
            _WarningError()

    def test_constructing_critical_severity_does_not_log(self):
        with self.assertNoLogs("dq_engine", level="DEBUG"):
            _CriticalError()

    def test_wrapping_another_exception_does_not_log(self):
        with self.assertNoLogs("dq_engine", level="DEBUG"):
            try:
                raise ValueError("original failure")
            except ValueError:
                CSVReadError("wrapped")

    def test_raising_and_handling_does_not_log(self):
        with self.assertNoLogs("dq_engine", level="DEBUG"):
            try:
                raise ProfilingError("handled internally")
            except ProfilingError:
                pass  # handled: no user-visible failure, so no log expected


if __name__ == "__main__":
    unittest.main()
