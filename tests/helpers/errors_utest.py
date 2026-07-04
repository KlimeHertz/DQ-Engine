import unittest
from unittest.mock import patch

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


class TestDQEngineErrorLogger(unittest.TestCase):
    @patch("source.helpers.errors._logger")
    def test_warning_severity_calls_logger_warning(self, mock_logger):
        _WarningError()
        mock_logger.warning.assert_called_once()

    @patch("source.helpers.errors._logger")
    def test_error_severity_calls_logger_error(self, mock_logger):
        CSVReadError()
        mock_logger.error.assert_called_once()

    @patch("source.helpers.errors._logger")
    def test_critical_severity_calls_logger_critical(self, mock_logger):
        _CriticalError()
        mock_logger.critical.assert_called_once()

    @patch("source.helpers.errors._logger")
    def test_log_message_contains_error_code(self, mock_logger):
        CSVReadError()
        log_msg = mock_logger.error.call_args.args[0]
        self.assertIn("E019", log_msg)

    @patch("source.helpers.errors._logger")
    def test_log_message_contains_details_when_provided(self, mock_logger):
        CSVReadError("important detail")
        log_msg = mock_logger.error.call_args.args[0]
        self.assertIn("important detail", log_msg)

    @patch("source.helpers.errors._logger")
    def test_no_traceback_outside_except_block(self, mock_logger):
        CSVReadError()
        self.assertFalse(mock_logger.error.call_args.kwargs.get("exc_info"))

    @patch("source.helpers.errors._logger")
    def test_traceback_attached_when_wrapping_an_exception(self, mock_logger):
        try:
            raise ValueError("original failure")
        except ValueError:
            CSVReadError("wrapped")
        self.assertTrue(mock_logger.error.call_args.kwargs.get("exc_info"))


if __name__ == "__main__":
    unittest.main()
