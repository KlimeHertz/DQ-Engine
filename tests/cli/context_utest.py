import json
import os
import shutil
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import yaml

from source.cli.context import context
from source.helpers.errors import (
    ContextRegistrationError,
    InputDirCreationError,
    InvalidRulesFileError,
    OutputDirCreationError,
    WorkingDirCreationError,
)


def make_rules_file(directory: str, content: dict = None) -> str:
    path = os.path.join(directory, "rules.yaml")
    with open(path, "w") as f:
        yaml.dump(content or {"rules": []}, f)
    return path


def make_mock_repo():
    """Returns a mock MetadataRepository instance with registration pre-configured."""
    mock_repo = MagicMock()
    mock_repo.registerContext.return_value = True
    return mock_repo


class TestContextDefaults(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.rules_file = make_rules_file(self.tmpdir)
        self.db_patcher = patch("source.cli.context.MetadataRepository")
        mock_cls = self.db_patcher.start()
        mock_cls.return_value = make_mock_repo()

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
        self.db_patcher = patch("source.cli.context.MetadataRepository")
        mock_cls = self.db_patcher.start()
        mock_cls.return_value = make_mock_repo()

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
        self.db_patcher = patch("source.cli.context.MetadataRepository")
        mock_cls = self.db_patcher.start()
        mock_cls.return_value = make_mock_repo()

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
        self.db_patcher = patch("source.cli.context.MetadataRepository")
        self.MockRepository = self.db_patcher.start()
        self.mock_repo = make_mock_repo()
        self.MockRepository.return_value = self.mock_repo

    def tearDown(self):
        self.db_patcher.stop()
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_repository_is_called_on_successful_context(self):
        context("client", "project", self.tmpdir, None, None, self.rules_file)
        self.mock_repo.registerContext.assert_called_once()

    def test_register_receives_correct_fields(self):
        ctx = context("MyClient", "project", self.tmpdir, None, None, self.rules_file)
        kwargs = self.mock_repo.registerContext.call_args.kwargs
        self.assertEqual(kwargs["client_name"], "MyClient")
        self.assertEqual(kwargs["project_name"], "project")
        self.assertEqual(kwargs["working_dir"], self.tmpdir)
        self.assertEqual(kwargs["input_dir"], ctx.inputDir)
        self.assertEqual(kwargs["output_dir"], ctx.outputDir)
        self.assertEqual(kwargs["rules_config"], self.rules_file)

    def test_run_id_is_stored_in_db(self):
        ctx = context("client", "project", self.tmpdir, None, None, self.rules_file)
        kwargs = self.mock_repo.registerContext.call_args.kwargs
        self.assertEqual(kwargs["run_id"], ctx.runId)
        self.assertEqual(kwargs["id"], ctx.runId)

    def test_run_id_is_valid_uuid(self):
        import uuid
        ctx = context("client", "project", self.tmpdir, None, None, self.rules_file)
        try:
            uuid.UUID(ctx.runId)
        except ValueError:
            self.fail(f"runId '{ctx.runId}' is not a valid UUID")

    def test_repository_not_called_when_setup_fails(self):
        with self.assertRaises(InvalidRulesFileError):
            context("client", "project", self.tmpdir, None, None, "/nonexistent/rules.yaml")
        self.mock_repo.registerContext.assert_not_called()

    def test_generic_repository_failure_raises_registration_error(self):
        self.mock_repo.registerContext.side_effect = Exception("Connection refused")
        with self.assertRaises(ContextRegistrationError):
            context("client", "project", self.tmpdir, None, None, self.rules_file)

    def test_registration_error_propagates_unwrapped(self):
        self.mock_repo.registerContext.side_effect = ContextRegistrationError("duplicate id")
        with self.assertRaises(ContextRegistrationError):
            context("client", "project", self.tmpdir, None, None, self.rules_file)

    def test_context_json_not_written_when_db_fails(self):
        self.mock_repo.registerContext.side_effect = Exception("Connection refused")
        with self.assertRaises(ContextRegistrationError):
            context("client", "project", self.tmpdir, None, None, self.rules_file)
        context_json = os.path.join(self.tmpdir, "output", "context.json")
        self.assertFalse(os.path.exists(context_json))

    def test_each_run_gets_unique_run_id(self):
        ctx1 = context("client", "project", self.tmpdir, None, None, self.rules_file)
        ctx2 = context("client", "project", self.tmpdir, None, None, self.rules_file)
        self.assertNotEqual(ctx1.runId, ctx2.runId)


class TestDeadContextApiRemoved(unittest.TestCase):
    """
    Guards §2.5: the duplicated context-loading API on the context class was
    removed — contextLoader.loadContext (config_manager) is the single path.
    """

    def test_get_context_by_client_name_is_gone(self):
        self.assertFalse(hasattr(context, "getContextByClientName"))

    def test_load_classmethod_is_gone(self):
        self.assertFalse(hasattr(context, "load"))

    def test_db_columns_zip_table_is_gone(self):
        import source.cli.context as context_module
        self.assertFalse(hasattr(context_module, "_DB_COLUMNS"))

    def test_context_loader_is_the_single_loading_path(self):
        from source.bootstrap.config.config_manager import contextLoader
        self.assertTrue(callable(contextLoader.loadContext))


class TestNewRun(unittest.TestCase):
    """
    Every audit/profile invocation calls newRun() on the loaded context, so
    each run gets its own id — and its own report/results/log files —
    instead of reusing the context's stored run_id forever.
    """

    def make_loaded_context(self):
        return context("client", "project", "wd", "in", "out", "rules.yaml",
                       loaded=True, runId="stored-context-id")

    def test_new_run_replaces_the_stored_run_id(self):
        ctx = self.make_loaded_context()
        new_id = ctx.newRun()
        self.assertEqual(ctx.runId, new_id)
        self.assertNotEqual(new_id, "stored-context-id")

    def test_each_run_gets_a_distinct_id(self):
        ctx = self.make_loaded_context()
        first = ctx.newRun()
        second = ctx.newRun()
        self.assertNotEqual(first, second)


if __name__ == "__main__":
    unittest.main()
