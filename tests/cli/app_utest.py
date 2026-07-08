import unittest
from unittest.mock import patch

import typer

from source.cli.app import cli_guard
from source.helpers.errors import CSVReadError


@cli_guard
def _failing_command():
    raise CSVReadError("bad file")


@cli_guard
def _crashing_command():
    raise RuntimeError("unexpected boom")


@cli_guard
def _exiting_command():
    raise typer.Exit(code=3)


@cli_guard
def _ok_command():
    return "ok"


class TestCliGuardSuccess(unittest.TestCase):
    def test_return_value_passes_through(self):
        self.assertEqual(_ok_command(), "ok")

    def test_typer_exit_passes_through_unchanged(self):
        with self.assertRaises(typer.Exit) as cm:
            _exiting_command()
        self.assertEqual(cm.exception.exit_code, 3)


class TestCliGuardIsTheLoggingBoundary(unittest.TestCase):
    """
    Guards §2.6: a DQEngineError is logged exactly once, at cli_guard, with its
    error code and traceback — not at construction time.
    """

    def test_dq_engine_error_exits_with_code_1(self):
        with self.assertLogs("dq_engine.cli", level="ERROR"):
            with self.assertRaises(typer.Exit) as cm:
                _failing_command()
        self.assertEqual(cm.exception.exit_code, 1)

    def test_dq_engine_error_is_logged_exactly_once(self):
        with self.assertLogs("dq_engine", level="ERROR") as captured:
            with self.assertRaises(typer.Exit):
                _failing_command()
        self.assertEqual(len(captured.records), 1)

    def test_log_record_contains_error_code_and_details(self):
        with self.assertLogs("dq_engine.cli", level="ERROR") as captured:
            with self.assertRaises(typer.Exit):
                _failing_command()
        message = captured.records[0].getMessage()
        self.assertIn("E019", message)
        self.assertIn("bad file", message)

    def test_log_record_carries_the_traceback(self):
        with self.assertLogs("dq_engine.cli", level="ERROR") as captured:
            with self.assertRaises(typer.Exit):
                _failing_command()
        self.assertIsNotNone(captured.records[0].exc_info)

    def test_user_message_is_echoed_to_stderr(self):
        with patch("source.cli.app.typer.echo") as mock_echo:
            with self.assertLogs("dq_engine.cli", level="ERROR"):
                with self.assertRaises(typer.Exit):
                    _failing_command()
        self.assertTrue(mock_echo.call_args.kwargs.get("err"))
        self.assertIn("E019", mock_echo.call_args.args[0])

    def test_unexpected_exception_is_logged_and_exits_1(self):
        with self.assertLogs("dq_engine.cli", level="ERROR") as captured:
            with self.assertRaises(typer.Exit) as cm:
                _crashing_command()
        self.assertEqual(cm.exception.exit_code, 1)
        self.assertIn("_crashing_command", captured.records[0].getMessage())
        self.assertIsNotNone(captured.records[0].exc_info)


if __name__ == "__main__":
    unittest.main()
