import os
import shutil
import tempfile
import unittest

from source.helpers.errors import (
    DirectoryCreateError,
    DirectoryDeleteError,
    DirectoryListError,
    FileCreateError,
    FileDeleteError,
    FileMoveError,
)
from source.helpers.filemanager import fileManager


class TestMoveFile(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.src = os.path.join(self.tmpdir, "source.txt")
        self.dst = os.path.join(self.tmpdir, "dest.txt")
        with open(self.src, "w") as f:
            f.write("content")

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_returns_true(self):
        self.assertTrue(fileManager.moveFile(self.src, self.dst))

    def test_source_no_longer_exists(self):
        fileManager.moveFile(self.src, self.dst)
        self.assertFalse(os.path.exists(self.src))

    def test_destination_exists(self):
        fileManager.moveFile(self.src, self.dst)
        self.assertTrue(os.path.exists(self.dst))

    def test_content_is_preserved(self):
        fileManager.moveFile(self.src, self.dst)
        with open(self.dst) as f:
            self.assertEqual(f.read(), "content")

    def test_nonexistent_source_raises(self):
        with self.assertRaises(FileMoveError):
            fileManager.moveFile("/nonexistent/file.txt", self.dst)

    def test_error_code_is_E007(self):
        with self.assertRaises(FileMoveError) as cm:
            fileManager.moveFile("/nonexistent/file.txt", self.dst)
        self.assertEqual(cm.exception.error_code, "E007")


class TestDeleteFile(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.path = os.path.join(self.tmpdir, "file.txt")
        with open(self.path, "w") as f:
            f.write("content")
        self.fm = fileManager()

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_returns_true(self):
        self.assertTrue(self.fm.deleteFile(self.path))

    def test_file_no_longer_exists(self):
        self.fm.deleteFile(self.path)
        self.assertFalse(os.path.exists(self.path))

    def test_nonexistent_file_raises(self):
        with self.assertRaises(FileDeleteError):
            self.fm.deleteFile("/nonexistent/file.txt")

    def test_error_code_is_E008(self):
        with self.assertRaises(FileDeleteError) as cm:
            self.fm.deleteFile("/nonexistent/file.txt")
        self.assertEqual(cm.exception.error_code, "E008")


class TestCreateFile(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.path = os.path.join(self.tmpdir, "new_file.txt")
        self.fm = fileManager()

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_returns_true(self):
        self.assertTrue(self.fm.createFile(self.path))

    def test_file_exists_after_creation(self):
        self.fm.createFile(self.path)
        self.assertTrue(os.path.exists(self.path))

    def test_file_is_empty(self):
        self.fm.createFile(self.path)
        self.assertEqual(os.path.getsize(self.path), 0)

    def test_invalid_path_raises(self):
        with self.assertRaises(FileCreateError):
            self.fm.createFile("/nonexistent_dir/file.txt")

    def test_error_code_is_E009(self):
        with self.assertRaises(FileCreateError) as cm:
            self.fm.createFile("/nonexistent_dir/file.txt")
        self.assertEqual(cm.exception.error_code, "E009")


class TestCreateDirectory(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.fm = fileManager()

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_returns_true(self):
        path = os.path.join(self.tmpdir, "new_dir")
        self.assertTrue(self.fm.createDirectory(path))

    def test_directory_exists(self):
        path = os.path.join(self.tmpdir, "new_dir")
        self.fm.createDirectory(path)
        self.assertTrue(os.path.isdir(path))

    def test_nested_directories_created(self):
        path = os.path.join(self.tmpdir, "a", "b", "c")
        self.fm.createDirectory(path)
        self.assertTrue(os.path.isdir(path))

    def test_existing_directory_is_tolerated(self):
        self.assertTrue(self.fm.createDirectory(self.tmpdir))

    def test_error_code_is_E010(self):
        from unittest.mock import patch
        with patch("os.makedirs", side_effect=OSError("Permission denied")):
            with self.assertRaises(DirectoryCreateError) as cm:
                self.fm.createDirectory("/some/path")
        self.assertEqual(cm.exception.error_code, "E010")


class TestDeleteDirectory(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.target = os.path.join(self.tmpdir, "to_delete")
        os.makedirs(self.target)
        self.fm = fileManager()

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_returns_true(self):
        self.assertTrue(self.fm.deleteDirectory(self.target))

    def test_directory_no_longer_exists(self):
        self.fm.deleteDirectory(self.target)
        self.assertFalse(os.path.exists(self.target))

    def test_nonexistent_directory_raises(self):
        with self.assertRaises(DirectoryDeleteError):
            self.fm.deleteDirectory("/nonexistent/dir")

    def test_nonempty_directory_raises(self):
        open(os.path.join(self.target, "file.txt"), "w").close()
        with self.assertRaises(DirectoryDeleteError):
            self.fm.deleteDirectory(self.target)

    def test_error_code_is_E011(self):
        with self.assertRaises(DirectoryDeleteError) as cm:
            self.fm.deleteDirectory("/nonexistent/dir")
        self.assertEqual(cm.exception.error_code, "E011")


class TestListFiles(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        for name in ["a.txt", "b.txt", "c.csv"]:
            open(os.path.join(self.tmpdir, name), "w").close()
        self.fm = fileManager()

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_returns_list(self):
        self.assertIsInstance(self.fm.listFiles(self.tmpdir), list)

    def test_returns_correct_filenames(self):
        result = self.fm.listFiles(self.tmpdir)
        self.assertIn("a.txt", result)
        self.assertIn("b.txt", result)
        self.assertIn("c.csv", result)

    def test_correct_count(self):
        self.assertEqual(len(self.fm.listFiles(self.tmpdir)), 3)

    def test_empty_directory_returns_empty_list(self):
        empty = os.path.join(self.tmpdir, "empty")
        os.makedirs(empty)
        self.assertEqual(self.fm.listFiles(empty), [])

    def test_nonexistent_directory_raises(self):
        with self.assertRaises(DirectoryListError):
            self.fm.listFiles("/nonexistent/dir")

    def test_error_code_is_E012(self):
        with self.assertRaises(DirectoryListError) as cm:
            self.fm.listFiles("/nonexistent/dir")
        self.assertEqual(cm.exception.error_code, "E012")


if __name__ == "__main__":
    unittest.main()
