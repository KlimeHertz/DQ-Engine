import base64
import json
import os

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from source.helpers.errors import DQEngineError, EncryptionError, KeyGenerationError

# Number of random bytes prepended to every ciphertext. The salt is generated
# per encryption and stored with the data, so identical passwords never derive
# identical keys across encryptions.
SALT_SIZE = 16


class Secrets:
    def __init__(self):
        # Legacy fixed salt, used only when generateKeyFromPassword is called
        # without an explicit salt (deterministic key derivation). Encryption
        # methods always generate a fresh random salt per call.
        self.salt = b'\x92\xae\x9e\x12\x04\xac\x11\xee'

    def generateKeyFromPassword(self, password: str, salt: bytes = None) -> bytes:
        """
        Generates a key from the provided password using PBKDF2HMAC.
        @param password : The password to generate the key from.
        @param salt : The salt to derive with; the legacy fixed salt is used when omitted.
        @return : The generated key.
        @raise KeyGenerationError : If the key generation fails.
        """
        try:
            kdf = PBKDF2HMAC(
                algorithm=hashes.SHA256(),
                length=32,
                salt=salt if salt is not None else self.salt,
                iterations=100_000,
            )

            return base64.urlsafe_b64encode(kdf.derive(password.encode()))

        except Exception as e:
            raise KeyGenerationError(str(e)) from e

    def __encryptBytes(self, data: bytes, password: str) -> bytes:
        """
        private
        Encrypts raw bytes with a fresh random salt.
        @param data : The bytes to encrypt.
        @param password : The password to generate the key from.
        @return : salt (SALT_SIZE bytes) followed by the Fernet token.
        """
        salt = os.urandom(SALT_SIZE)
        key = self.generateKeyFromPassword(password, salt)
        return salt + Fernet(key).encrypt(data)

    def __decryptBytes(self, payload: bytes, password: str) -> bytes:
        """
        private
        Decrypts a payload produced by __encryptBytes (salt-prefixed token).
        @param payload : The salt-prefixed encrypted bytes.
        @param password : The password to generate the key from.
        @return : The decrypted bytes.
        """
        if len(payload) <= SALT_SIZE:
            raise EncryptionError("Encrypted payload is too short to contain a salt.")
        salt, token = payload[:SALT_SIZE], payload[SALT_SIZE:]
        key = self.generateKeyFromPassword(password, salt)
        return Fernet(key).decrypt(token)

    @staticmethod
    def __writeFileAtomically(filePath: str, data: bytes) -> None:
        """
        private
        Writes bytes to a temporary sibling file and atomically replaces the
        target, so an interruption can never destroy the only copy of the data.
        @param filePath : The destination path.
        @param data : The bytes to write.
        """
        tmp_path = f"{filePath}.tmp"
        with open(tmp_path, "wb") as f:
            f.write(data)
        os.replace(tmp_path, filePath)

    def decryptFile(self, filePath: str, password: str) -> str:
        """
        Decrypts a file using the provided key.
        @param filePath : The path to the file to decrypt.
        @param password : The password to generate the key from.
        @return : The decrypted data as a string.
        @raise EncryptionError : If the decryption fails.
        """
        try:
            with open(filePath, "rb") as f:
                encrypted_data = f.read()
            return self.__decryptBytes(encrypted_data, password).decode()
        except DQEngineError:
            raise
        except Exception as e:
            raise EncryptionError(f"Failed to decrypt '{filePath}': {e}") from e

    def decryptString(self, encrypted_data: bytes, password: str) -> str:
        """
        Decrypts a string using the provided key.
        @param encrypted_data : The encrypted data to decrypt (salt-prefixed).
        @param password : The password to generate the key from.
        @return : The decrypted data as a string.
        @raise EncryptionError : If the decryption fails.
        """
        try:
            return self.__decryptBytes(encrypted_data, password).decode()
        except DQEngineError:
            raise
        except Exception as e:
            raise EncryptionError(f"Failed to decrypt data: {e}") from e

    def encryptString(self, data: str, password: str) -> bytes:
        """
        Encrypts a string using a key derived with a fresh random salt.
        @param data : The string data to encrypt.
        @param password : The password to generate the key from.
        @return : The encrypted data as bytes (salt-prefixed).
        @raise EncryptionError : If the encryption fails.
        """
        try:
            return self.__encryptBytes(data.encode(), password)
        except DQEngineError:
            raise
        except Exception as e:
            raise EncryptionError(f"Failed to encrypt data: {e}") from e

    def decryptJsonFile(self, filePath: str, password: str) -> dict:
        """
        Decrypts a JSON file using the provided key and returns the JSON object.
        @param filePath : The path to the JSON file to decrypt.
        @param password : The password to generate the key from.
        @return : The decrypted JSON object.
        @raise EncryptionError : If the decryption or JSON parsing fails.
        """
        try:
            decrypted_data = self.decryptFile(filePath, password)
            return json.loads(decrypted_data)
        except DQEngineError:
            raise
        except Exception as e:
            raise EncryptionError(f"Failed to decrypt JSON file '{filePath}': {e}") from e

    def encryptAndWriteStringToFile(self, filePath: str, password: str, data: str) -> bool:
        """
        Encrypts a string and writes it to a file atomically.
        @param filePath : The path to the file to write the encrypted data to.
        @param password : The password to generate the key from.
        @param data : The string data to encrypt and write to the file.
        @return : True if the operation is successful.
        @raise EncryptionError : If the encryption or write fails.
        """
        try:
            encrypted_data = self.__encryptBytes(data.encode(), password)
            self.__writeFileAtomically(filePath, encrypted_data)
            return True
        except DQEngineError:
            raise
        except Exception as e:
            raise EncryptionError(f"Failed to encrypt to '{filePath}': {e}") from e

    def encryptFile(self, filePath: str, password: str) -> bool:
        """
        Encrypts a file in place, atomically: the ciphertext is written to a
        temporary sibling file which then replaces the original, so an
        interruption cannot destroy the only copy of the plaintext.
        @param filePath : The path to the file to encrypt.
        @param password : The password to generate the key from.
        @return : True if the operation is successful.
        @raise EncryptionError : If the encryption fails.
        """
        try:
            with open(filePath, "rb") as f:
                data = f.read()
            encrypted_data = self.__encryptBytes(data, password)
            self.__writeFileAtomically(filePath, encrypted_data)
            return True
        except DQEngineError:
            raise
        except Exception as e:
            raise EncryptionError(f"Failed to encrypt '{filePath}': {e}") from e
