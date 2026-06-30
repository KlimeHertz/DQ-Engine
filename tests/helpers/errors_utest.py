import unittest
from unittest.mock import patch

from source.helpers.errors import errors, ErrorSeverity


class TestErrorsRegister(unittest.TestCase):
    def test_register_adds_to_registry(self):
        errors.register("T001", "Test message", ErrorSeverity.ERROR)
        self.assertIn("T001", errors._registry)

    def test_register_stores_message(self):
        errors.register("T002", "My message", ErrorSeverity.WARNING)
        self.assertEqual(errors._registry["T002"].message, "My message")

    def test_register_stores_severity(self):
        errors.register("T003", "Critical msg", ErrorSeverity.CRITICAL)
        self.assertEqual(errors._registry["T003"].severity, ErrorSeverity.CRITICAL)

    def test_register_default_severity_is_error(self):
        errors.register("T004", "Default severity")
        self.assertEqual(errors._registry["T004"].severity, ErrorSeverity.ERROR)

    def test_register_overwrites_existing_code(self):
        errors.register("T005", "Original")
        errors.register("T005", "Updated")
        self.assertEqual(errors._registry["T005"].message, "Updated")


class TestErrorsInit(unittest.TestCase):
    def setUp(self):
        errors.register("T010", "Init error msg",   ErrorSeverity.ERROR)
        errors.register("T011", "Init warning msg", ErrorSeverity.WARNING)

    def test_known_code_sets_error_msg(self):
        e = errors("T010")
        self.assertEqual(e.error_msg, "Init error msg")

    def test_known_code_sets_severity(self):
        e = errors("T010")
        self.assertEqual(e.severity, ErrorSeverity.ERROR)

    def test_unknown_code_sets_unknown_error(self):
        e = errors("ZZZZ")
        self.assertEqual(e.error_msg, "Unknown error")

    def test_unknown_code_defaults_to_error_severity(self):
        e = errors("ZZZZ")
        self.assertEqual(e.severity, ErrorSeverity.ERROR)

    def test_error_code_is_stored(self):
        e = errors("T010")
        self.assertEqual(e.error_code, "T010")

    def test_details_is_stored(self):
        e = errors("T010", "some detail")
        self.assertEqual(e.details, "some detail")

    def test_details_defaults_to_none(self):
        e = errors("T010")
        self.assertIsNone(e.details)


class TestErrorsGetErrorMsg(unittest.TestCase):
    def setUp(self):
        errors.register("T020", "Lookup message", ErrorSeverity.ERROR)

    def test_known_code_returns_message(self):
        self.assertEqual(errors.getErrorMsg("T020"), "Lookup message")

    def test_unknown_code_returns_unknown_error(self):
        self.assertEqual(errors.getErrorMsg("ZZZZ"), "Unknown error")

    def test_does_not_instantiate_errors_object(self):
        result = errors.getErrorMsg("T020")
        self.assertIsInstance(result, str)


class TestErrorsDisplay(unittest.TestCase):
    def setUp(self):
        errors.register("T030", "Display test error", ErrorSeverity.ERROR)
        errors.register("T031", "Display warning",    ErrorSeverity.WARNING)

    def test_str_contains_error_code(self):
        self.assertIn("T030", str(errors("T030")))

    def test_str_contains_error_message(self):
        self.assertIn("Display test error", str(errors("T030")))

    def test_str_contains_severity(self):
        self.assertIn("ERROR", str(errors("T030")))

    def test_str_with_details_includes_details(self):
        self.assertIn("extra info", str(errors("T030", "extra info")))

    def test_str_without_details_has_no_separator(self):
        self.assertNotIn("|", str(errors("T030")))

    def test_repr_contains_error_code(self):
        self.assertIn("T030", repr(errors("T030")))

    def test_repr_contains_error_msg(self):
        self.assertIn("Display test error", repr(errors("T030")))

    def test_repr_contains_severity(self):
        self.assertIn("ERROR", repr(errors("T030")))


class TestErrorsLogger(unittest.TestCase):
    def setUp(self):
        errors.register("T040", "Warning msg",  ErrorSeverity.WARNING)
        errors.register("T041", "Error msg",    ErrorSeverity.ERROR)
        errors.register("T042", "Critical msg", ErrorSeverity.CRITICAL)

    @patch("source.helpers.errors._logger")
    def test_warning_severity_calls_logger_warning(self, mock_logger):
        errors("T040")
        mock_logger.warning.assert_called_once()

    @patch("source.helpers.errors._logger")
    def test_error_severity_calls_logger_error(self, mock_logger):
        errors("T041")
        mock_logger.error.assert_called_once()

    @patch("source.helpers.errors._logger")
    def test_critical_severity_calls_logger_critical(self, mock_logger):
        errors("T042")
        mock_logger.critical.assert_called_once()

    @patch("source.helpers.errors._logger")
    def test_log_message_contains_error_code(self, mock_logger):
        errors("T041")
        log_msg = mock_logger.error.call_args.args[0]
        self.assertIn("T041", log_msg)

    @patch("source.helpers.errors._logger")
    def test_log_message_contains_details_when_provided(self, mock_logger):
        errors("T041", "important detail")
        log_msg = mock_logger.error.call_args.args[0]
        self.assertIn("important detail", log_msg)

    @patch("source.helpers.errors._logger")
    def test_unknown_code_still_logs_error(self, mock_logger):
        errors("ZZZZ")
        mock_logger.error.assert_called_once()


if __name__ == "__main__":
    unittest.main()
