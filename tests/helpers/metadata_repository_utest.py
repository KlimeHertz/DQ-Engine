import os
import shutil
import tempfile
import unittest

from source.helpers.errors import (
    ContextRegistrationError,
    DatabaseConnectionError,
    ErrorLogError,
    ProcessedFileLogError,
)
from source.helpers.metadata_repository import MetadataRepository, fileStatus


_FILE_PARAMS = {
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


def _file_params(id, run_id, file_name="f.csv", status="SUCCESS", client_name="client"):
    params = dict(_FILE_PARAMS)
    params.update(id=id, run_id=run_id, file_name=file_name, status=status, client_name=client_name)
    return params


def _err_params(id, run_id, error_code="E001", client_name="client"):
    params = dict(_ERR_PARAMS)
    params.update(id=id, run_id=run_id, error_code=error_code, client_name=client_name)
    return params


class RepositoryTestCase(unittest.TestCase):
    """Base: every test runs against a real SQLite file in a temp directory."""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.repo = MetadataRepository(db_path=os.path.join(self.tmpdir, "meta.db"))

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)


class TestFileStatusEnum(unittest.TestCase):
    def test_values(self):
        self.assertEqual(fileStatus.SUCCESS.value, "SUCCESS")
        self.assertEqual(fileStatus.FAILURE.value, "FAILURE")
        self.assertEqual(fileStatus.PARTIAL.value, "PARTIAL")


class TestSchemaCreation(RepositoryTestCase):
    def test_default_db_path_uses_central_location(self):
        env_path = os.path.join(self.tmpdir, "override.db")
        os.environ["DQ_ENGINE_DB"] = env_path
        try:
            self.assertEqual(MetadataRepository().db_path, env_path)
        finally:
            del os.environ["DQ_ENGINE_DB"]

    def test_schema_created_lazily_without_init(self):
        # reads work against a brand-new database — no `init` required first
        self.assertEqual(self.repo.getProcessedFilesHistory("client"), [])
        self.assertEqual(self.repo.getErrorsHistory("client"), [])
        self.assertEqual(self.repo.loadContexts("client"), [])

    def test_ensure_schema_is_idempotent(self):
        self.repo.ensureSchema()
        self.repo.ensureSchema()

    def test_two_instances_share_the_same_file(self):
        self.repo.logProcessedFile(_FILE_PARAMS)
        other = MetadataRepository(db_path=self.repo.db_path)
        self.assertEqual(len(other.getProcessedFilesHistory("client")), 1)


class TestContextRoundtrip(RepositoryTestCase):
    _CTX = {
        "id": "run-1", "client_name": "acme", "project_name": "proj",
        "working_dir": "/wd", "input_dir": "/wd/in", "output_dir": "/wd/out",
        "rules_config": "/wd/rules.yaml", "run_id": "run-1",
    }

    def test_register_then_load(self):
        self.repo.registerContext(**self._CTX)
        rows = self.repo.loadContexts("acme")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["project_name"], "proj")
        self.assertEqual(rows[0]["working_dir"], "/wd")
        self.assertEqual(rows[0]["input_dir"], "/wd/in")
        self.assertEqual(rows[0]["output_dir"], "/wd/out")
        self.assertEqual(rows[0]["rules_config"], "/wd/rules.yaml")
        self.assertEqual(rows[0]["run_id"], "run-1")

    def test_rows_are_name_keyed_dicts(self):
        self.repo.registerContext(**self._CTX)
        row = self.repo.loadContexts("acme")[0]
        self.assertIsInstance(row, dict)
        self.assertEqual(
            set(row.keys()),
            {"project_name", "working_dir", "input_dir", "output_dir", "rules_config", "run_id"},
        )

    def test_other_clients_are_not_returned(self):
        self.repo.registerContext(**self._CTX)
        self.assertEqual(self.repo.loadContexts("someone_else"), [])

    def test_duplicate_id_raises_registration_error(self):
        self.repo.registerContext(**self._CTX)
        with self.assertRaises(ContextRegistrationError) as cm:
            self.repo.registerContext(**self._CTX)
        self.assertEqual(cm.exception.error_code, "E016")


class TestLogProcessedFile(RepositoryTestCase):
    def test_returns_true_on_success(self):
        self.assertTrue(self.repo.logProcessedFile(_FILE_PARAMS))

    def test_roundtrip_preserves_fields(self):
        self.repo.logProcessedFile(_FILE_PARAMS)
        entry = self.repo.getProcessedFilesHistory("client")[0]["files"][0]
        self.assertEqual(entry["file_name"], "f.csv")
        self.assertEqual(entry["status"], "SUCCESS")
        self.assertEqual(entry["rowCount"], 10)
        self.assertEqual(entry["columnCount"], 5)
        self.assertEqual(entry["execution_time_s"], 1.0)

    def test_malformed_params_raise(self):
        with self.assertRaises(ProcessedFileLogError) as cm:
            self.repo.logProcessedFile({})
        self.assertEqual(cm.exception.error_code, "E021")


class TestLogProcessedFileMetadata(RepositoryTestCase):
    def test_returns_true_on_success(self):
        self.assertTrue(self.repo.logProcessedFileMetadata(_META_PARAMS))

    def test_malformed_params_raise(self):
        with self.assertRaises(ProcessedFileLogError) as cm:
            self.repo.logProcessedFileMetadata({})
        self.assertEqual(cm.exception.error_code, "E021")


class TestLogError(RepositoryTestCase):
    def test_returns_true_on_success(self):
        self.assertTrue(self.repo.logError(_ERR_PARAMS))

    def test_roundtrip_preserves_fields(self):
        self.repo.logError(_ERR_PARAMS)
        entry = self.repo.getErrorsHistory("client")[0]["errors"][0]
        self.assertEqual(entry["error_code"], "E001")
        self.assertEqual(entry["error_msg"], "test")
        self.assertIsNotNone(entry["occurred_at"])

    def test_malformed_params_raise(self):
        with self.assertRaises(ErrorLogError) as cm:
            self.repo.logError({})
        self.assertEqual(cm.exception.error_code, "E022")


class TestGetProcessedFilesHistory(RepositoryTestCase):
    def test_empty_history_returns_empty_list(self):
        self.assertEqual(self.repo.getProcessedFilesHistory("client"), [])

    def test_groups_files_by_run_id(self):
        self.repo.logProcessedFile(_file_params("1", "run1", file_name="a.csv"))
        self.repo.logProcessedFile(_file_params("2", "run1", file_name="b.csv"))
        result = self.repo.getProcessedFilesHistory("client")
        self.assertEqual(len(result), 1)
        self.assertEqual(len(result[0]["files"]), 2)

    def test_multiple_run_ids_produce_separate_entries(self):
        self.repo.logProcessedFile(_file_params("1", "run1"))
        self.repo.logProcessedFile(_file_params("2", "run2"))
        run_ids = {entry["run_id"] for entry in self.repo.getProcessedFilesHistory("client")}
        self.assertEqual(run_ids, {"run1", "run2"})

    def test_entry_contains_expected_keys(self):
        self.repo.logProcessedFile(_FILE_PARAMS)
        entry = self.repo.getProcessedFilesHistory("client")[0]["files"][0]
        self.assertEqual(
            set(entry.keys()),
            {"file_name", "status", "error_code", "error_msg",
             "rowCount", "columnCount", "execution_time_s"},
        )

    def test_filters_by_client_name(self):
        self.repo.logProcessedFile(_file_params("1", "run1", client_name="acme"))
        self.repo.logProcessedFile(_file_params("2", "run2", client_name="other"))
        result = self.repo.getProcessedFilesHistory("acme")
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["run_id"], "run1")

    def test_unopenable_db_raises_connection_error(self):
        broken = MetadataRepository(db_path=os.path.join(self.tmpdir, "not_a_dir", "x", "meta.db"))
        with self.assertRaises(DatabaseConnectionError):
            broken.getProcessedFilesHistory("client")


class TestGetErrorsHistory(RepositoryTestCase):
    def test_empty_history_returns_empty_list(self):
        self.assertEqual(self.repo.getErrorsHistory("client"), [])

    def test_groups_errors_by_run_id(self):
        self.repo.logError(_err_params("1", "run1", error_code="E001"))
        self.repo.logError(_err_params("2", "run1", error_code="E002"))
        result = self.repo.getErrorsHistory("client")
        self.assertEqual(len(result), 1)
        self.assertEqual(len(result[0]["errors"]), 2)

    def test_multiple_run_ids_produce_separate_entries(self):
        self.repo.logError(_err_params("1", "run1"))
        self.repo.logError(_err_params("2", "run2"))
        run_ids = {entry["run_id"] for entry in self.repo.getErrorsHistory("client")}
        self.assertEqual(run_ids, {"run1", "run2"})

    def test_entry_contains_expected_keys(self):
        self.repo.logError(_ERR_PARAMS)
        entry = self.repo.getErrorsHistory("client")[0]["errors"][0]
        self.assertEqual(set(entry.keys()), {"error_code", "error_msg", "occurred_at"})

    def test_filters_by_client_name(self):
        self.repo.logError(_err_params("1", "run1", client_name="acme"))
        self.repo.logError(_err_params("2", "run2", client_name="other"))
        result = self.repo.getErrorsHistory("acme")
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["run_id"], "run1")


if __name__ == "__main__":
    unittest.main()
