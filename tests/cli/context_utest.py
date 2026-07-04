import json
import os
import shutil
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import yaml

from source.helpers.errors import (
    ContextLoadError,
    ContextRegistrationError,
    InputDirCreationError,
    InvalidRulesFileError,
    OutputDirCreationError,
    QueryExecutionError,
    RecordNotFoundError,
    WorkingDirCreationError,
)
from source.cli.context import context


def make_rules_file(directory: str, content: dict = None) -> str:
    path = os.path.join(directory, "rules.yaml")
    with open(path, "w") as f:
        yaml.dump(content or {"rules": []}, f)
    return path


def make_mock_db():
    """Returns a mock SQLiteConnector instance with all methods pre-configured."""
    mock_db = MagicMock()
    mock_db.connect.return_value = None
    mock_db.execute_query.return_value = []
    mock_db.close.return_value = None
    return mock_db


class TestContextDefaults(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.rules_file = make_rules_file(self.tmpdir)
        self.db_patcher = patch("source.cli.context.SQLiteConnector")
        mock_cls = self.db_patcher.start()
        mock_cls.return_value = make_mock_db()

    def tearDown(self):
        self.db_patcher.stop()
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_input_dir_defaults_to_workingdir_input(self):
        ctx = context("client", "project", self.tmpdir, None, None, self.rules_file)
        self.assertEqual(ctx.inputDir, os.path.join(self.tmpdir, "input"))

    def test_output_dir_defaults_to_workingdir_output(self):
        ctx = context("client", "project", self.tmpdir, None, None, self.rules_file)
        self.assertEqual(ctx.outputDir, os.path.join(self.tmpdir, "output"))

    def test_explicit_input_dir_is_used(self):
        custom = os.path.join(self.tmpdir, "custom_input")
        ctx = context("client", "project", self.tmpdir, custom, None, self.rules_file)
        self.assertEqual(ctx.inputDir, custom)

    def test_explicit_output_dir_is_used(self):
        custom = os.path.join(self.tmpdir, "custom_output")
        ctx = context("client", "project", self.tmpdir, None, custom, self.rules_file)
        self.assertEqual(ctx.outputDir, custom)


class TestContextSuccess(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.rules_file = make_rules_file(self.tmpdir)
        self.db_patcher = patch("source.cli.context.SQLiteConnector")
        mock_cls = self.db_patcher.start()
        mock_cls.return_value = make_mock_db()

    def tearDown(self):
        self.db_patcher.stop()
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_result_is_true(self):
        ctx = context("client", "project", self.tmpdir, None, None, self.rules_file)
        self.assertTrue(ctx.result)

    def test_working_dir_is_created(self):
        work_dir = os.path.join(self.tmpdir, "work")
        context("client", "project", work_dir, None, None, self.rules_file)
        self.assertTrue(os.path.isdir(work_dir))

    def test_input_dir_is_created(self):
        ctx = context("client", "project", self.tmpdir, None, None, self.rules_file)
        self.assertTrue(os.path.isdir(ctx.inputDir))

    def test_output_dir_is_created(self):
        ctx = context("client", "project", self.tmpdir, None, None, self.rules_file)
        self.assertTrue(os.path.isdir(ctx.outputDir))

    def test_context_json_is_written(self):
        ctx = context("client", "project", self.tmpdir, None, None, self.rules_file)
        self.assertTrue(os.path.exists(os.path.join(ctx.outputDir, "context.json")))

    def test_context_json_content(self):
        ctx = context("MyClient", "project", self.tmpdir, None, None, self.rules_file)
        with open(os.path.join(ctx.outputDir, "context.json")) as f:
            data = json.load(f)
        self.assertEqual(data["clientName"], "MyClient")
        self.assertEqual(data["workingDir"], self.tmpdir)
        self.assertEqual(data["inputDir"], ctx.inputDir)
        self.assertEqual(data["outputDir"], ctx.outputDir)
        self.assertEqual(data["rulesConfig"], self.rules_file)

    def test_existing_dirs_are_tolerated(self):
        os.makedirs(os.path.join(self.tmpdir, "input"), exist_ok=True)
        os.makedirs(os.path.join(self.tmpdir, "output"), exist_ok=True)
        ctx = context("client", "project", self.tmpdir, None, None, self.rules_file)
        self.assertTrue(ctx.result)


class TestContextRulesVerification(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.db_patcher = patch("source.cli.context.SQLiteConnector")
        mock_cls = self.db_patcher.start()
        mock_cls.return_value = make_mock_db()

    def tearDown(self):
        self.db_patcher.stop()
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_valid_yaml_passes(self):
        rules_file = make_rules_file(self.tmpdir, {"rules": [{"name": "rule1"}]})
        ctx = context("client", "project", self.tmpdir, None, None, rules_file)
        self.assertTrue(ctx.result)

    def test_missing_rules_file_raises(self):
        with self.assertRaises(InvalidRulesFileError):
            context("client", "project", self.tmpdir, None, None, "/nonexistent/rules.yaml")

    def test_malformed_yaml_raises(self):
        rules_file = os.path.join(self.tmpdir, "bad.yaml")
        with open(rules_file, "w") as f:
            f.write(":\n  bad: yaml: [\n  - invalid")
        with self.assertRaises(InvalidRulesFileError):
            context("client", "project", self.tmpdir, None, None, rules_file)

    def test_context_json_not_written_on_rules_failure(self):
        with self.assertRaises(InvalidRulesFileError):
            context("client", "project", self.tmpdir, None, None, "/nonexistent/rules.yaml")
        context_json = os.path.join(self.tmpdir, "output", "context.json")
        self.assertFalse(os.path.exists(context_json))


class TestContextDirectoryFailures(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.rules_file = make_rules_file(self.tmpdir)

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    @patch("os.makedirs")
    def test_working_dir_failure_raises(self, mock_makedirs):
        mock_makedirs.side_effect = OSError("Permission denied")
        with self.assertRaises(WorkingDirCreationError):
            context("client", "project", self.tmpdir, None, None, self.rules_file)

    @patch("os.makedirs")
    def test_input_dir_failure_raises(self, mock_makedirs):
        mock_makedirs.side_effect = [None, OSError("Permission denied"), None]
        with self.assertRaises(InputDirCreationError):
            context("client", "project", self.tmpdir, None, None, self.rules_file)

    @patch("os.makedirs")
    def test_output_dir_failure_raises(self, mock_makedirs):
        mock_makedirs.side_effect = [None, None, OSError("Permission denied")]
        with self.assertRaises(OutputDirCreationError):
            context("client", "project", self.tmpdir, None, None, self.rules_file)


class TestContextRegisterInDb(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.rules_file = make_rules_file(self.tmpdir)
        self.db_patcher = patch("source.cli.context.SQLiteConnector")
        self.MockSQLiteConnector = self.db_patcher.start()
        self.mock_db = make_mock_db()
        self.MockSQLiteConnector.return_value = self.mock_db

    def tearDown(self):
        self.db_patcher.stop()
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_db_is_called_on_successful_context(self):
        context("client", "project", self.tmpdir, None, None, self.rules_file)
        self.MockSQLiteConnector.assert_called_once_with("DQEngine.db")
        self.mock_db.connect.assert_called_once()

    def test_create_table_is_executed(self):
        context("client", "project", self.tmpdir, None, None, self.rules_file)
        first_call = self.mock_db.execute_query.call_args_list[0]
        self.assertIn("CREATE TABLE IF NOT EXISTS context", first_call.args[0])

    def test_insert_is_executed_with_correct_fields(self):
        ctx = context("MyClient", "project", self.tmpdir, None, None, self.rules_file)
        insert_call = self.mock_db.execute_query.call_args_list[1]
        params = insert_call.args[1]
        self.assertIn("MyClient", params)
        self.assertIn(self.tmpdir, params)
        self.assertIn(ctx.inputDir, params)
        self.assertIn(ctx.outputDir, params)
        self.assertIn(self.rules_file, params)

    def test_run_id_is_stored_in_db(self):
        ctx = context("client", "project", self.tmpdir, None, None, self.rules_file)
        insert_call = self.mock_db.execute_query.call_args_list[1]
        params = insert_call.args[1]
        self.assertIn(ctx.runId, params)

    def test_run_id_is_valid_uuid(self):
        import uuid
        ctx = context("client", "project", self.tmpdir, None, None, self.rules_file)
        try:
            uuid.UUID(ctx.runId)
        except ValueError:
            self.fail(f"runId '{ctx.runId}' is not a valid UUID")

    def test_db_is_closed_after_operations(self):
        context("client", "project", self.tmpdir, None, None, self.rules_file)
        self.mock_db.close.assert_called_once()

    def test_db_not_called_when_setup_fails(self):
        with self.assertRaises(InvalidRulesFileError):
            context("client", "project", self.tmpdir, None, None, "/nonexistent/rules.yaml")
        self.MockSQLiteConnector.assert_not_called()

    def test_db_connect_failure_raises(self):
        self.mock_db.connect.side_effect = Exception("Connection refused")
        with self.assertRaises(ContextRegistrationError):
            context("client", "project", self.tmpdir, None, None, self.rules_file)

    def test_create_table_failure_raises(self):
        self.mock_db.execute_query.side_effect = Exception("Disk full")
        with self.assertRaises(ContextRegistrationError):
            context("client", "project", self.tmpdir, None, None, self.rules_file)

    def test_insert_failure_raises(self):
        self.mock_db.execute_query.side_effect = [[], Exception("Constraint violation")]
        with self.assertRaises(ContextRegistrationError):
            context("client", "project", self.tmpdir, None, None, self.rules_file)

    def test_context_json_not_written_when_db_fails(self):
        self.mock_db.connect.side_effect = Exception("Connection refused")
        with self.assertRaises(ContextRegistrationError):
            context("client", "project", self.tmpdir, None, None, self.rules_file)
        context_json = os.path.join(self.tmpdir, "output", "context.json")
        self.assertFalse(os.path.exists(context_json))

    def test_db_closed_even_when_insert_fails(self):
        self.mock_db.execute_query.side_effect = [[], Exception("Constraint violation")]
        with self.assertRaises(ContextRegistrationError):
            context("client", "project", self.tmpdir, None, None, self.rules_file)
        self.mock_db.close.assert_called_once()

    def test_each_run_gets_unique_run_id(self):
        ctx1 = context("client", "project", self.tmpdir, None, None, self.rules_file)
        ctx2 = context("client", "project", self.tmpdir, None, None, self.rules_file)
        self.assertNotEqual(ctx1.runId, ctx2.runId)


class TestGetContextByClientName(unittest.TestCase):
    SAMPLE_ROW = (
        "run-001", "client1", "project1", "/work", "/work/input", "/work/output", "rules.yaml", "run-001"
    )
    EXPECTED_DICT = {
        "id": "run-001",
        "clientName": "client1",
        "projectName": "project1",
        "workingDir": "/work",
        "inputDir": "/work/input",
        "outputDir": "/work/output",
        "rulesConfig": "rules.yaml",
        "runId": "run-001",
    }

    def setUp(self):
        self.db_patcher = patch("source.cli.context.SQLiteConnector")
        self.MockSQLiteConnector = self.db_patcher.start()
        self.mock_db = make_mock_db()
        self.MockSQLiteConnector.return_value = self.mock_db

    def tearDown(self):
        self.db_patcher.stop()

    def test_returns_list_of_dicts(self):
        self.mock_db.execute_query.return_value = [self.SAMPLE_ROW]
        result = context.getContextByClientName("client1")
        self.assertIsInstance(result, list)
        self.assertIsInstance(result[0], dict)

    def test_dict_has_all_expected_keys_and_values(self):
        self.mock_db.execute_query.return_value = [self.SAMPLE_ROW]
        result = context.getContextByClientName("client1")
        self.assertEqual(result[0], self.EXPECTED_DICT)

    def test_multiple_rows_all_returned(self):
        row2 = ("run-002", "client1", "project1", "/work2", "/work2/input", "/work2/output", "rules.yaml", "run-002")
        self.mock_db.execute_query.return_value = [self.SAMPLE_ROW, row2]
        result = context.getContextByClientName("client1")
        self.assertEqual(len(result), 2)
        self.assertEqual(result[1]["id"], "run-002")

    def test_no_rows_raises(self):
        self.mock_db.execute_query.return_value = []
        with self.assertRaises(RecordNotFoundError):
            context.getContextByClientName("unknown_client")

    def test_db_failure_raises(self):
        self.mock_db.connect.side_effect = Exception("Connection failed")
        with self.assertRaises(QueryExecutionError):
            context.getContextByClientName("client1")

    def test_query_filters_by_client_name(self):
        self.mock_db.execute_query.return_value = [self.SAMPLE_ROW]
        context.getContextByClientName("client1")
        call_args = self.mock_db.execute_query.call_args
        self.assertIn("client1", call_args.args[1])

    def test_db_is_closed_after_query(self):
        self.mock_db.execute_query.return_value = [self.SAMPLE_ROW]
        context.getContextByClientName("client1")
        self.mock_db.close.assert_called_once()

    def test_db_closed_even_when_no_rows(self):
        self.mock_db.execute_query.return_value = []
        with self.assertRaises(RecordNotFoundError):
            context.getContextByClientName("client1")
        self.mock_db.close.assert_called_once()


class TestContextLoad(unittest.TestCase):
    SAMPLE_DICT = {
        "id": "run-001",
        "clientName": "client1",
        "projectName": "project1",
        "workingDir": "/work",
        "inputDir": "/work/input",
        "outputDir": "/work/output",
        "rulesConfig": "rules.yaml",
        "runId": "run-001",
    }

    def setUp(self):
        self.configure_patcher = patch("source.cli.context.configure_run")
        self.mock_configure_run = self.configure_patcher.start()

    def tearDown(self):
        self.configure_patcher.stop()

    def test_returns_context_object(self):
        result = context.load(self.SAMPLE_DICT)
        self.assertIsInstance(result, context)

    def test_loaded_context_keeps_run_id(self):
        result = context.load(self.SAMPLE_DICT)
        self.assertEqual(result.runId, "run-001")

    def test_calls_configure_run_with_output_dir_and_run_id(self):
        context.load(self.SAMPLE_DICT)
        self.mock_configure_run.assert_called_once_with("/work/output", "run-001")

    def test_missing_output_dir_raises(self):
        with self.assertRaises(ContextLoadError):
            context.load({"runId": "run-001"})

    def test_missing_run_id_raises(self):
        with self.assertRaises(ContextLoadError):
            context.load({"outputDir": "/work/output"})

    def test_empty_dict_raises(self):
        with self.assertRaises(ContextLoadError):
            context.load({})

    def test_configure_run_failure_raises(self):
        self.mock_configure_run.side_effect = Exception("Logger not initialized")
        with self.assertRaises(ContextLoadError):
            context.load(self.SAMPLE_DICT)

    def test_configure_run_not_called_on_missing_keys(self):
        with self.assertRaises(ContextLoadError):
            context.load({"runId": "run-001"})
        self.mock_configure_run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
