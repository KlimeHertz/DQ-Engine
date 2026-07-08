import unittest
from unittest.mock import patch

from source.helpers.errors import (
    ErrorLogError,
    ErrorsHistoryError,
    ProcessedFileLogError,
    ProcessedFilesHistoryError,
)
from source.helpers.persistence import HistoryManager, fileStatus, HistoryType


def _file_row(run_id, file_name="file.csv", status="SUCCESS", error_code=None,
              error_msg=None, rowCount=10, columnCount=5, execution_time_s=1.0):
    return {
        "run_id": run_id, "file_name": file_name, "status": status,
        "error_code": error_code, "error_msg": error_msg,
        "rowCount": rowCount, "columnCount": columnCount,
        "execution_time_s": execution_time_s,
    }


def _error_row(run_id, error_code="E001", error_msg="test error", occurred_at="2024-01-01"):
    return {
        "run_id": run_id, "error_code": error_code,
        "error_msg": error_msg, "occurred_at": occurred_at,
    }


_LOG_PARAMS = {
    "id": "1", "run_id": "r1", "client_name": "client",
    "file_path": "/f", "sheet_name": None, "extension": "csv",
    "file_name": "f.csv", "status": "SUCCESS", "error_code": None,
    "error_msg": None, "rowCount": 10, "columnCount": 5, "execution_time_s": 1.0,
}

_META_PARAMS = {
    "id": "1", "run_id": "r1", "client_name": "client",
    "file_path": "/f", "sheet_name": None, "extension": "csv",
    "file_name": "f.csv", "sheets": 1, "header": True,
    "rowCount": 10, "columnCount": 5,
}

_ERR_PARAMS = {
    "id": "1", "run_id": "r1", "client_name": "client",
    "error_code": "E001", "error_msg": "test",
}


class TestFileStatusEnum(unittest.TestCase):
    def test_success_value(self):
        self.assertEqual(fileStatus.SUCCESS.value, "SUCCESS")

    def test_failure_value(self):
        self.assertEqual(fileStatus.FAILURE.value, "FAILURE")

    def test_partial_value(self):
        self.assertEqual(fileStatus.PARTIAL.value, "PARTIAL")


class TestHistoryTypeEnum(unittest.TestCase):
    def test_processed_file_value(self):
        self.assertEqual(HistoryType.PROCESSED_FILE.value, "PROCESSED_FILE")

    def test_error_value(self):
        self.assertEqual(HistoryType.ERROR.value, "ERROR")


class TestLogProcessedFile(unittest.TestCase):
    @patch("source.helpers.persistence.SQLiteConnector")
    def test_returns_true_on_success(self, mock_cls):
        mock_cls.return_value.execute_query.return_value = []
        self.assertTrue(HistoryManager.logProcessedFile(_LOG_PARAMS))

    @patch("source.helpers.persistence.SQLiteConnector")
    def test_passes_params_to_execute_query(self, mock_cls):
        mock_connector = mock_cls.return_value
        mock_connector.execute_query.return_value = []
        HistoryManager.logProcessedFile(_LOG_PARAMS)
        self.assertEqual(mock_connector.execute_query.call_args.args[1], _LOG_PARAMS)

    @patch("source.helpers.persistence.SQLiteConnector")
    def test_raises_on_exception(self, mock_cls):
        mock_cls.return_value.execute_query.side_effect = Exception("DB failure")
        with self.assertRaises(ProcessedFileLogError):
            HistoryManager.logProcessedFile({})

    @patch("source.helpers.persistence.SQLiteConnector")
    def test_error_code_is_E021_on_failure(self, mock_cls):
        mock_cls.return_value.execute_query.side_effect = Exception("DB failure")
        with self.assertRaises(ProcessedFileLogError) as cm:
            HistoryManager.logProcessedFile({})
        self.assertEqual(cm.exception.error_code, "E021")


class TestLogProcessedFileMetadata(unittest.TestCase):
    @patch("source.helpers.persistence.SQLiteConnector")
    def test_returns_true_on_success(self, mock_cls):
        mock_cls.return_value.execute_query.return_value = []
        self.assertTrue(HistoryManager.logProcessedFileMetadata(_META_PARAMS))

    @patch("source.helpers.persistence.SQLiteConnector")
    def test_passes_params_to_execute_query(self, mock_cls):
        mock_connector = mock_cls.return_value
        mock_connector.execute_query.return_value = []
        HistoryManager.logProcessedFileMetadata(_META_PARAMS)
        self.assertEqual(mock_connector.execute_query.call_args.args[1], _META_PARAMS)

    @patch("source.helpers.persistence.SQLiteConnector")
    def test_raises_on_exception(self, mock_cls):
        mock_cls.return_value.execute_query.side_effect = Exception("DB failure")
        with self.assertRaises(ProcessedFileLogError):
            HistoryManager.logProcessedFileMetadata({})

    @patch("source.helpers.persistence.SQLiteConnector")
    def test_error_code_is_E021_on_failure(self, mock_cls):
        mock_cls.return_value.execute_query.side_effect = Exception("DB failure")
        with self.assertRaises(ProcessedFileLogError) as cm:
            HistoryManager.logProcessedFileMetadata({})
        self.assertEqual(cm.exception.error_code, "E021")


class TestLogError(unittest.TestCase):
    @patch("source.helpers.persistence.SQLiteConnector")
    def test_returns_true_on_success(self, mock_cls):
        mock_cls.return_value.execute_query.return_value = []
        self.assertTrue(HistoryManager().logError(_ERR_PARAMS))

    @patch("source.helpers.persistence.SQLiteConnector")
    def test_passes_params_to_execute_query(self, mock_cls):
        mock_connector = mock_cls.return_value
        mock_connector.execute_query.return_value = []
        HistoryManager().logError(_ERR_PARAMS)
        self.assertEqual(mock_connector.execute_query.call_args.args[1], _ERR_PARAMS)

    @patch("source.helpers.persistence.SQLiteConnector")
    def test_raises_on_exception(self, mock_cls):
        mock_cls.return_value.execute_query.side_effect = Exception("DB failure")
        with self.assertRaises(ErrorLogError):
            HistoryManager().logError({})

    @patch("source.helpers.persistence.SQLiteConnector")
    def test_error_code_is_E022_on_failure(self, mock_cls):
        mock_cls.return_value.execute_query.side_effect = Exception("DB failure")
        with self.assertRaises(ErrorLogError) as cm:
            HistoryManager().logError({})
        self.assertEqual(cm.exception.error_code, "E022")


class TestGetProcessedFilesHistory(unittest.TestCase):
    @patch("source.helpers.persistence.SQLiteConnector")
    def test_returns_empty_list_when_no_rows(self, mock_cls):
        mock_cls.return_value.execute_query.return_value = []
        self.assertEqual(HistoryManager.getProcessedFilesHistory("client"), [])

    @patch("source.helpers.persistence.SQLiteConnector")
    def test_returns_list_of_dicts(self, mock_cls):
        mock_cls.return_value.execute_query.return_value = [_file_row("run1")]
        result = HistoryManager.getProcessedFilesHistory("client")
        self.assertIsInstance(result, list)
        self.assertIsInstance(result[0], dict)

    @patch("source.helpers.persistence.SQLiteConnector")
    def test_groups_files_by_run_id(self, mock_cls):
        mock_cls.return_value.execute_query.return_value = [
            _file_row("run1", file_name="a.csv"),
            _file_row("run1", file_name="b.csv"),
        ]
        result = HistoryManager.getProcessedFilesHistory("client")
        self.assertEqual(len(result), 1)
        self.assertEqual(len(result[0]["files"]), 2)

    @patch("source.helpers.persistence.SQLiteConnector")
    def test_multiple_run_ids_produce_separate_entries(self, mock_cls):
        mock_cls.return_value.execute_query.return_value = [
            _file_row("run1"),
            _file_row("run2"),
        ]
        result = HistoryManager.getProcessedFilesHistory("client")
        run_ids = {entry["run_id"] for entry in result}
        self.assertEqual(run_ids, {"run1", "run2"})

    @patch("source.helpers.persistence.SQLiteConnector")
    def test_file_entry_contains_expected_keys(self, mock_cls):
        mock_cls.return_value.execute_query.return_value = [_file_row("run1")]
        result = HistoryManager.getProcessedFilesHistory("client")
        self.assertEqual(
            set(result[0]["files"][0].keys()),
            {"file_name", "status", "error_code", "error_msg",
             "rowCount", "columnCount", "execution_time_s"},
        )

    @patch("source.helpers.persistence.SQLiteConnector")
    def test_passes_client_name_to_query(self, mock_cls):
        mock_connector = mock_cls.return_value
        mock_connector.execute_query.return_value = []
        HistoryManager.getProcessedFilesHistory("acme_corp")
        self.assertEqual(
            mock_connector.execute_query.call_args.args[1],
            {"client_name": "acme_corp"},
        )

    @patch("source.helpers.persistence.SQLiteConnector")
    def test_raises_on_exception(self, mock_cls):
        mock_cls.return_value.execute_query.side_effect = Exception("DB failure")
        with self.assertRaises(ProcessedFilesHistoryError):
            HistoryManager.getProcessedFilesHistory("client")

    @patch("source.helpers.persistence.SQLiteConnector")
    def test_error_code_is_E023_on_failure(self, mock_cls):
        mock_cls.return_value.execute_query.side_effect = Exception("DB failure")
        with self.assertRaises(ProcessedFilesHistoryError) as cm:
            HistoryManager.getProcessedFilesHistory("client")
        self.assertEqual(cm.exception.error_code, "E023")


class TestGetErrorsHistory(unittest.TestCase):
    @patch("source.helpers.persistence.SQLiteConnector")
    def test_returns_empty_list_when_no_rows(self, mock_cls):
        mock_cls.return_value.execute_query.return_value = []
        self.assertEqual(HistoryManager().getErrorsHistory("client"), [])

    @patch("source.helpers.persistence.SQLiteConnector")
    def test_returns_list_of_dicts(self, mock_cls):
        mock_cls.return_value.execute_query.return_value = [_error_row("run1")]
        result = HistoryManager().getErrorsHistory("client")
        self.assertIsInstance(result, list)
        self.assertIsInstance(result[0], dict)

    @patch("source.helpers.persistence.SQLiteConnector")
    def test_groups_errors_by_run_id(self, mock_cls):
        mock_cls.return_value.execute_query.return_value = [
            _error_row("run1", error_code="E001"),
            _error_row("run1", error_code="E002"),
        ]
        result = HistoryManager().getErrorsHistory("client")
        self.assertEqual(len(result), 1)
        self.assertEqual(len(result[0]["errors"]), 2)

    @patch("source.helpers.persistence.SQLiteConnector")
    def test_multiple_run_ids_produce_separate_entries(self, mock_cls):
        mock_cls.return_value.execute_query.return_value = [
            _error_row("run1"),
            _error_row("run2"),
        ]
        result = HistoryManager().getErrorsHistory("client")
        run_ids = {entry["run_id"] for entry in result}
        self.assertEqual(run_ids, {"run1", "run2"})

    @patch("source.helpers.persistence.SQLiteConnector")
    def test_error_entry_contains_expected_keys(self, mock_cls):
        mock_cls.return_value.execute_query.return_value = [_error_row("run1")]
        result = HistoryManager().getErrorsHistory("client")
        self.assertEqual(
            set(result[0]["errors"][0].keys()),
            {"error_code", "error_msg", "occurred_at"},
        )

    @patch("source.helpers.persistence.SQLiteConnector")
    def test_passes_client_name_to_query(self, mock_cls):
        mock_connector = mock_cls.return_value
        mock_connector.execute_query.return_value = []
        HistoryManager().getErrorsHistory("acme_corp")
        self.assertEqual(
            mock_connector.execute_query.call_args.args[1],
            {"client_name": "acme_corp"},
        )

    @patch("source.helpers.persistence.SQLiteConnector")
    def test_raises_on_exception(self, mock_cls):
        mock_cls.return_value.execute_query.side_effect = Exception("DB failure")
        with self.assertRaises(ErrorsHistoryError):
            HistoryManager().getErrorsHistory("client")

    @patch("source.helpers.persistence.SQLiteConnector")
    def test_error_code_is_E024_on_failure(self, mock_cls):
        mock_cls.return_value.execute_query.side_effect = Exception("DB failure")
        with self.assertRaises(ErrorsHistoryError) as cm:
            HistoryManager().getErrorsHistory("client")
        self.assertEqual(cm.exception.error_code, "E024")


if __name__ == "__main__":
    unittest.main()
