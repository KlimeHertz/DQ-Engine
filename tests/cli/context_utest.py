import json
import os
import shutil
import tempfile
import unittest
from unittest.mock import patch

import yaml

from source.helpers.errors import errors
from source.cli.context import context


def make_rules_file(directory: str, content: dict = None) -> str:
    path = os.path.join(directory, "rules.yaml")
    with open(path, "w") as f:
        yaml.dump(content or {"rules": []}, f)
    return path


class TestContextDefaults(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.rules_file = make_rules_file(self.tmpdir)

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_input_dir_defaults_to_workingdir_input(self):
        ctx = context("client", self.tmpdir, None, None, self.rules_file)
        self.assertEqual(ctx.inputDir, os.path.join(self.tmpdir, "input"))

    def test_output_dir_defaults_to_workingdir_output(self):
        ctx = context("client", self.tmpdir, None, None, self.rules_file)
        self.assertEqual(ctx.outputDir, os.path.join(self.tmpdir, "output"))

    def test_explicit_input_dir_is_used(self):
        custom = os.path.join(self.tmpdir, "custom_input")
        ctx = context("client", self.tmpdir, custom, None, self.rules_file)
        self.assertEqual(ctx.inputDir, custom)

    def test_explicit_output_dir_is_used(self):
        custom = os.path.join(self.tmpdir, "custom_output")
        ctx = context("client", self.tmpdir, None, custom, self.rules_file)
        self.assertEqual(ctx.outputDir, custom)


class TestContextSuccess(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.rules_file = make_rules_file(self.tmpdir)

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_result_is_true(self):
        ctx = context("client", self.tmpdir, None, None, self.rules_file)
        self.assertTrue(ctx.result)

    def test_working_dir_is_created(self):
        work_dir = os.path.join(self.tmpdir, "work")
        context("client", work_dir, None, None, self.rules_file)
        self.assertTrue(os.path.isdir(work_dir))

    def test_input_dir_is_created(self):
        ctx = context("client", self.tmpdir, None, None, self.rules_file)
        self.assertTrue(os.path.isdir(ctx.inputDir))

    def test_output_dir_is_created(self):
        ctx = context("client", self.tmpdir, None, None, self.rules_file)
        self.assertTrue(os.path.isdir(ctx.outputDir))

    def test_context_json_is_written(self):
        ctx = context("client", self.tmpdir, None, None, self.rules_file)
        self.assertTrue(os.path.exists(os.path.join(ctx.outputDir, "context.json")))

    def test_context_json_content(self):
        ctx = context("MyClient", self.tmpdir, None, None, self.rules_file)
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
        ctx = context("client", self.tmpdir, None, None, self.rules_file)
        self.assertTrue(ctx.result)


class TestContextRulesVerification(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_valid_yaml_passes(self):
        rules_file = make_rules_file(self.tmpdir, {"rules": [{"name": "rule1"}]})
        ctx = context("client", self.tmpdir, None, None, rules_file)
        self.assertTrue(ctx.result)

    def test_missing_rules_file_returns_error(self):
        ctx = context("client", self.tmpdir, None, None, "/nonexistent/rules.yaml")
        self.assertIsInstance(ctx.result, list)
        self.assertIsInstance(ctx.result[3], errors)

    def test_malformed_yaml_returns_error(self):
        rules_file = os.path.join(self.tmpdir, "bad.yaml")
        with open(rules_file, "w") as f:
            f.write(":\n  bad: yaml: [\n  - invalid")
        ctx = context("client", self.tmpdir, None, None, rules_file)
        self.assertIsInstance(ctx.result, list)
        self.assertIsInstance(ctx.result[3], errors)

    def test_context_json_not_written_on_rules_failure(self):
        ctx = context("client", self.tmpdir, None, None, "/nonexistent/rules.yaml")
        context_json = os.path.join(ctx.outputDir, "context.json")
        self.assertFalse(os.path.exists(context_json))


class TestContextDirectoryFailures(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.rules_file = make_rules_file(self.tmpdir)

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    @patch("os.makedirs")
    def test_working_dir_failure_returns_error(self, mock_makedirs):
        mock_makedirs.side_effect = OSError("Permission denied")
        ctx = context("client", self.tmpdir, None, None, self.rules_file)
        self.assertIsInstance(ctx.result, list)
        self.assertIsInstance(ctx.result[0], errors)

    @patch("os.makedirs")
    def test_input_dir_failure_returns_error(self, mock_makedirs):
        mock_makedirs.side_effect = [None, OSError("Permission denied"), None]
        ctx = context("client", self.tmpdir, None, None, self.rules_file)
        self.assertIsInstance(ctx.result, list)
        self.assertIsInstance(ctx.result[1], errors)

    @patch("os.makedirs")
    def test_output_dir_failure_returns_error(self, mock_makedirs):
        mock_makedirs.side_effect = [None, None, OSError("Permission denied")]
        ctx = context("client", self.tmpdir, None, None, self.rules_file)
        self.assertIsInstance(ctx.result, list)
        self.assertIsInstance(ctx.result[2], errors)

    @patch("os.makedirs")
    def test_result_has_four_elements_on_failure(self, mock_makedirs):
        mock_makedirs.side_effect = OSError("Permission denied")
        ctx = context("client", self.tmpdir, None, None, self.rules_file)
        self.assertIsInstance(ctx.result, list)
        self.assertEqual(len(ctx.result), 4)


if __name__ == "__main__":
    unittest.main()
