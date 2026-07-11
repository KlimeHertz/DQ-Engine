import json
import logging
import os
import shutil
import tempfile
import unittest

from source.logger import configure_run, get_logger, reset, setup


class LoggerTestCase(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        reset()
        setup()

    def tearDown(self):
        reset()
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def json_log_path(self, run_id="run-1"):
        return os.path.join(self.tmpdir, f"log_{run_id}.json")

    def read_json_lines(self, run_id="run-1"):
        with open(self.json_log_path(run_id), encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]


class TestPerRunJsonLog(LoggerTestCase):
    def test_configure_run_creates_a_json_log_named_after_the_run(self):
        configure_run(self.tmpdir, "run-1")
        self.assertTrue(os.path.exists(self.json_log_path("run-1")))

    def test_records_are_json_lines_with_run_id(self):
        configure_run(self.tmpdir, "run-1")
        logger = get_logger("test")
        logger.info("hello %s", "world")
        logger.warning("something odd")

        records = self.read_json_lines()
        self.assertEqual(len(records), 2)
        self.assertEqual(records[0]["message"], "hello world")
        self.assertEqual(records[0]["level"], "INFO")
        self.assertEqual(records[0]["logger"], "dq_engine.test")
        self.assertEqual(records[0]["run_id"], "run-1")
        self.assertIn("timestamp", records[0])
        self.assertEqual(records[1]["level"], "WARNING")

    def test_exceptions_are_captured_in_the_record(self):
        configure_run(self.tmpdir, "run-1")
        logger = get_logger("test")
        try:
            raise ValueError("boom")
        except ValueError:
            logger.exception("stage failed")

        records = self.read_json_lines()
        self.assertEqual(records[0]["level"], "ERROR")
        self.assertEqual(records[0]["message"], "stage failed")
        self.assertIn("ValueError: boom", records[0]["exception"])

    def test_rotating_text_log_is_still_written(self):
        configure_run(self.tmpdir, "run-1")
        get_logger("test").info("hello")
        text_log = os.path.join(self.tmpdir, "dq_engine.log")
        self.assertTrue(os.path.exists(text_log))
        with open(text_log, encoding="utf-8") as f:
            self.assertIn("hello", f.read())

    def test_configure_run_is_idempotent_within_a_process(self):
        configure_run(self.tmpdir, "run-1")
        configure_run(self.tmpdir, "run-2")
        get_logger("test").info("once")

        # the second call is a no-op: no run-2 file, no duplicated handlers
        self.assertFalse(os.path.exists(self.json_log_path("run-2")))
        self.assertEqual(len(self.read_json_lines("run-1")), 1)

    def test_non_ascii_messages_survive_round_trip(self):
        configure_run(self.tmpdir, "run-1")
        get_logger("test").info("colonne 'prénom' — 3 valeurs manquantes")
        records = self.read_json_lines()
        self.assertEqual(records[0]["message"], "colonne 'prénom' — 3 valeurs manquantes")


if __name__ == "__main__":
    unittest.main()
