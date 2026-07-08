import os
import tempfile
import unittest
from unittest.mock import patch

from source.helpers.db_path import DB_FILENAME, DB_PATH_ENV_VAR, getDatabasePath


class TestGetDatabasePath(unittest.TestCase):
    def test_env_override_is_respected(self):
        with tempfile.TemporaryDirectory() as tmp:
            override = os.path.join(tmp, "custom", "meta.db")
            with patch.dict(os.environ, {DB_PATH_ENV_VAR: override}):
                self.assertEqual(getDatabasePath(), os.path.abspath(override))

    def test_env_override_parent_directory_is_created(self):
        with tempfile.TemporaryDirectory() as tmp:
            override = os.path.join(tmp, "nested", "dir", "meta.db")
            with patch.dict(os.environ, {DB_PATH_ENV_VAR: override}):
                getDatabasePath()
            self.assertTrue(os.path.isdir(os.path.dirname(override)))

    def test_default_path_is_absolute(self):
        with patch.dict(os.environ):
            os.environ.pop(DB_PATH_ENV_VAR, None)
            self.assertTrue(os.path.isabs(getDatabasePath()))

    def test_default_path_uses_db_filename(self):
        with patch.dict(os.environ):
            os.environ.pop(DB_PATH_ENV_VAR, None)
            self.assertEqual(os.path.basename(getDatabasePath()), DB_FILENAME)

    def test_default_path_is_stable_across_calls(self):
        with patch.dict(os.environ):
            os.environ.pop(DB_PATH_ENV_VAR, None)
            self.assertEqual(getDatabasePath(), getDatabasePath())

    def test_path_does_not_depend_on_current_working_directory(self):
        # §2.4 regression: the metadata DB location must not change with the CWD
        with patch.dict(os.environ):
            os.environ.pop(DB_PATH_ENV_VAR, None)
            original_cwd = os.getcwd()
            first = getDatabasePath()
            with tempfile.TemporaryDirectory() as tmp:
                try:
                    os.chdir(tmp)
                    second = getDatabasePath()
                finally:
                    os.chdir(original_cwd)
            self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
