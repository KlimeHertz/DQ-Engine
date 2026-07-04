import json
import os
import tempfile
import unittest

from source.helpers.errors import EncryptionError
from source.helpers.secrets import Secrets


class TestGenerateKeyFromPassword(unittest.TestCase):
    def setUp(self):
        self.secrets = Secrets()

    def test_returns_bytes(self):
        result = self.secrets.generateKeyFromPassword("password")
        self.assertIsInstance(result, bytes)

    def test_deterministic(self):
        key1 = self.secrets.generateKeyFromPassword("same_password")
        key2 = self.secrets.generateKeyFromPassword("same_password")
        self.assertEqual(key1, key2)

    def test_different_passwords_produce_different_keys(self):
        key1 = self.secrets.generateKeyFromPassword("password_a")
        key2 = self.secrets.generateKeyFromPassword("password_b")
        self.assertNotEqual(key1, key2)

    def test_empty_password(self):
        result = self.secrets.generateKeyFromPassword("")
        self.assertIsInstance(result, bytes)

    def test_unicode_password(self):
        result = self.secrets.generateKeyFromPassword("pässwörd_日本語")
        self.assertIsInstance(result, bytes)

    def test_long_password(self):
        result = self.secrets.generateKeyFromPassword("x" * 10_000)
        self.assertIsInstance(result, bytes)


class TestEncryptString(unittest.TestCase):
    def setUp(self):
        self.secrets = Secrets()
        self.password = "test_password"

    def test_returns_bytes(self):
        result = self.secrets.encryptString("hello", self.password)
        self.assertIsInstance(result, bytes)

    def test_output_is_not_plaintext(self):
        plaintext = "sensitive_data"
        result = self.secrets.encryptString(plaintext, self.password)
        self.assertNotIn(plaintext.encode(), result)

    def test_same_input_produces_different_ciphertext(self):
        # Fernet uses a random IV so repeated calls differ
        c1 = self.secrets.encryptString("hello", self.password)
        c2 = self.secrets.encryptString("hello", self.password)
        self.assertNotEqual(c1, c2)

    def test_empty_string(self):
        result = self.secrets.encryptString("", self.password)
        self.assertIsInstance(result, bytes)
        self.assertGreater(len(result), 0)


class TestDecryptString(unittest.TestCase):
    def setUp(self):
        self.secrets = Secrets()
        self.password = "test_password"

    def test_roundtrip(self):
        plaintext = "hello world"
        encrypted = self.secrets.encryptString(plaintext, self.password)
        result = self.secrets.decryptString(encrypted, self.password)
        self.assertEqual(result, plaintext)

    def test_roundtrip_empty_string(self):
        encrypted = self.secrets.encryptString("", self.password)
        result = self.secrets.decryptString(encrypted, self.password)
        self.assertEqual(result, "")

    def test_roundtrip_multiline(self):
        plaintext = "line1\nline2\nline3"
        encrypted = self.secrets.encryptString(plaintext, self.password)
        result = self.secrets.decryptString(encrypted, self.password)
        self.assertEqual(result, plaintext)

    def test_roundtrip_unicode(self):
        plaintext = "日本語テスト"
        encrypted = self.secrets.encryptString(plaintext, self.password)
        result = self.secrets.decryptString(encrypted, self.password)
        self.assertEqual(result, plaintext)

    def test_wrong_password_raises(self):
        encrypted = self.secrets.encryptString("secret", self.password)
        with self.assertRaises(EncryptionError):
            self.secrets.decryptString(encrypted, "wrong_password")

    def test_corrupted_data_raises(self):
        with self.assertRaises(EncryptionError):
            self.secrets.decryptString(b"not_valid_fernet_token", self.password)

    def test_empty_bytes_raises(self):
        with self.assertRaises(EncryptionError):
            self.secrets.decryptString(b"", self.password)


class TestEncryptAndWriteStringToFile(unittest.TestCase):
    def setUp(self):
        self.secrets = Secrets()
        self.password = "file_password"

    def test_creates_file(self):
        with tempfile.NamedTemporaryFile(delete=False) as f:
            path = f.name
        try:
            result = self.secrets.encryptAndWriteStringToFile(path, self.password, "data")
            self.assertTrue(result)
            self.assertTrue(os.path.exists(path))
        finally:
            os.remove(path)

    def test_written_content_is_not_plaintext(self):
        plaintext = "sensitive_data"
        with tempfile.NamedTemporaryFile(delete=False) as f:
            path = f.name
        try:
            self.secrets.encryptAndWriteStringToFile(path, self.password, plaintext)
            with open(path, "rb") as f:
                raw = f.read()
            self.assertNotIn(plaintext.encode(), raw)
        finally:
            os.remove(path)

    def test_roundtrip_via_decrypt_file(self):
        plaintext = "roundtrip content"
        with tempfile.NamedTemporaryFile(delete=False) as f:
            path = f.name
        try:
            self.secrets.encryptAndWriteStringToFile(path, self.password, plaintext)
            result = self.secrets.decryptFile(path, self.password)
            self.assertEqual(result, plaintext)
        finally:
            os.remove(path)

    def test_invalid_path_raises(self):
        with self.assertRaises(EncryptionError):
            self.secrets.encryptAndWriteStringToFile(
                "/nonexistent/path/file.enc", self.password, "data"
            )


class TestDecryptFile(unittest.TestCase):
    def setUp(self):
        self.secrets = Secrets()
        self.password = "file_password"

    def _write_encrypted_file(self, plaintext: str) -> str:
        with tempfile.NamedTemporaryFile(delete=False) as f:
            path = f.name
        self.secrets.encryptAndWriteStringToFile(path, self.password, plaintext)
        return path

    def test_roundtrip(self):
        plaintext = "file content"
        path = self._write_encrypted_file(plaintext)
        try:
            result = self.secrets.decryptFile(path, self.password)
            self.assertEqual(result, plaintext)
        finally:
            os.remove(path)

    def test_wrong_password_raises(self):
        path = self._write_encrypted_file("secret")
        try:
            with self.assertRaises(EncryptionError):
                self.secrets.decryptFile(path, "wrong_password")
        finally:
            os.remove(path)

    def test_nonexistent_file_raises(self):
        with self.assertRaises(EncryptionError):
            self.secrets.decryptFile("/nonexistent/file.enc", self.password)

    def test_non_encrypted_file_raises(self):
        with tempfile.NamedTemporaryFile(delete=False, suffix=".txt") as f:
            f.write(b"plain text content")
            path = f.name
        try:
            with self.assertRaises(EncryptionError):
                self.secrets.decryptFile(path, self.password)
        finally:
            os.remove(path)


class TestDecryptJsonFile(unittest.TestCase):
    def setUp(self):
        self.secrets = Secrets()
        self.password = "json_password"

    def _write_encrypted_json(self, data: dict) -> str:
        with tempfile.NamedTemporaryFile(delete=False) as f:
            path = f.name
        self.secrets.encryptAndWriteStringToFile(path, self.password, json.dumps(data))
        return path

    def test_roundtrip(self):
        data = {"key": "value", "number": 42}
        path = self._write_encrypted_json(data)
        try:
            result = self.secrets.decryptJsonFile(path, self.password)
            self.assertEqual(result, data)
        finally:
            os.remove(path)

    def test_nested_json(self):
        data = {"outer": {"inner": [1, 2, 3]}}
        path = self._write_encrypted_json(data)
        try:
            result = self.secrets.decryptJsonFile(path, self.password)
            self.assertEqual(result, data)
        finally:
            os.remove(path)

    def test_wrong_password_raises(self):
        path = self._write_encrypted_json({"key": "value"})
        try:
            with self.assertRaises(EncryptionError):
                self.secrets.decryptJsonFile(path, "wrong_password")
        finally:
            os.remove(path)

    def test_invalid_json_raises(self):
        with tempfile.NamedTemporaryFile(delete=False) as f:
            path = f.name
        self.secrets.encryptAndWriteStringToFile(path, self.password, "not json {{{{")
        try:
            with self.assertRaises(EncryptionError):
                self.secrets.decryptJsonFile(path, self.password)
        finally:
            os.remove(path)

    def test_nonexistent_file_raises(self):
        with self.assertRaises(EncryptionError):
            self.secrets.decryptJsonFile("/nonexistent/file.json.enc", self.password)


class TestEncryptFile(unittest.TestCase):
    def setUp(self):
        self.secrets = Secrets()
        self.password = "encrypt_password"

    def test_file_content_changes_after_encryption(self):
        plaintext = b"original file content"
        with tempfile.NamedTemporaryFile(delete=False) as f:
            f.write(plaintext)
            path = f.name
        try:
            self.secrets.encryptFile(path, self.password)
            with open(path, "rb") as f:
                encrypted = f.read()
            self.assertNotEqual(encrypted, plaintext)
        finally:
            os.remove(path)

    def test_encrypted_file_is_decryptable(self):
        plaintext = b"recover me"
        with tempfile.NamedTemporaryFile(delete=False) as f:
            f.write(plaintext)
            path = f.name
        try:
            self.secrets.encryptFile(path, self.password)
            result = self.secrets.decryptFile(path, self.password)
            self.assertEqual(result.encode(), plaintext)
        finally:
            os.remove(path)

    def test_returns_true_on_success(self):
        with tempfile.NamedTemporaryFile(delete=False) as f:
            f.write(b"data")
            path = f.name
        try:
            result = self.secrets.encryptFile(path, self.password)
            self.assertTrue(result)
        finally:
            os.remove(path)

    def test_nonexistent_file_raises(self):
        with self.assertRaises(EncryptionError):
            self.secrets.encryptFile("/nonexistent/file.bin", self.password)

    def test_wrong_password_cannot_decrypt(self):
        with tempfile.NamedTemporaryFile(delete=False) as f:
            f.write(b"sensitive")
            path = f.name
        try:
            self.secrets.encryptFile(path, self.password)
            with self.assertRaises(EncryptionError):
                self.secrets.decryptFile(path, "wrong_password")
        finally:
            os.remove(path)


if __name__ == "__main__":
    unittest.main()
