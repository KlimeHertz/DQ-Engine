from typing import Union
import json
from source.helpers.errors import errors, ErrorSeverity
import base64
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC


errors.register("E005", "Failed to generate key from password", ErrorSeverity.ERROR)
errors.register("E006", "Failed to encrypt or decrypt file",    ErrorSeverity.ERROR)

class Secrets:
    def __init__(self):
        # the salt should be stored securely and should be unique for each user or application
        #todo : make the salt random and store it securly
        self.salt = b'\x92\xae\x9e\x12\x04\xac\x11\xee'  
        
    def generateKeyFromPassword(self, password: str) -> Union[errors, bytes]:
        """
        Generates a key from the provided password using PBKDF2HMAC.
        @param password : The password to generate the key from.
        @return : The generated key or an error object if the key generation fails.
        """
        try:
            kdf = PBKDF2HMAC(
                algorithm=hashes.SHA256(),
                length=32,
                salt=self.salt,
                iterations=100_000,
            )
            
            return base64.urlsafe_b64encode(kdf.derive(password.encode()))
        
        except Exception as e:
            return errors("E005", str(e))
        
        
    def decryptFile(self, filePath: str, password: str) -> Union[errors, str]:
        """
        Decrypts a file using the provided key.
        @param filePath : The path to the file to decrypt.
        @param password : The password to generate the key from.
        @return : The decrypted data as a string or an error object if decryption fails.
        """
        try:
            key = self.generateKeyFromPassword(password)
            with open(filePath, "rb") as f:
                encrypted_data = f.read()
            fernet = Fernet(key)
            decrypted_data = fernet.decrypt(encrypted_data)
            return decrypted_data.decode()
        except Exception as e:
            return errors("E006", str(e))
        
    def decryptString(self, encrypted_data: bytes, password: str) -> Union[errors, str]:
        """
        Decrypts a string using the provided key.
        @param encrypted_data : The encrypted data to decrypt.
        @param password : The password to generate the key from.
        @return : The decrypted data as a string or an error object if decryption fails.
        """
        try:
            key = self.generateKeyFromPassword(password)
            fernet = Fernet(key)
            decrypted_data = fernet.decrypt(encrypted_data)
            return decrypted_data.decode()
        except Exception as e:
            return errors("E006", str(e))
        
    def encryptString(self, data: str, password: str) -> Union[errors, bytes]:
        """
        Encrypts a string using the provided key.
        @param data : The string data to encrypt.
        @param password : The password to generate the key from.
        @return : The encrypted data as bytes or an error object if encryption fails.
        """
        try:
            key = self.generateKeyFromPassword(password)
            fernet = Fernet(key)
            encrypted_data = fernet.encrypt(data.encode())
            return encrypted_data
        except Exception as e:
            return errors("E006", str(e))
        
    
    def decryptJsonFile(self, filePath: str, password: str) -> Union[errors, dict]:
        """
        Decrypts a JSON file using the provided key and returns the JSON object.
        @param filePath : The path to the JSON file to decrypt.
        @param password : The password to generate the key from.
        @return : The decrypted JSON object or an error object if decryption fails.
        """
        try:
            decrypted_data = self.decryptFile(filePath, password)
            if isinstance(decrypted_data, errors):
                return decrypted_data
            return json.loads(decrypted_data)
        except Exception as e:
            return errors("E006", str(e))
        
        
    def encryptAndWriteStringToFile(self, filePath: str, password: str, data: str) -> Union[errors, bool]:
        """
        Encrypts a string and writes it to a file.
        @param filePath : The path to the file to write the encrypted data to.
        @param password : The password to generate the key from.
        @param data : The string data to encrypt and write to the file.
        @return : True if the operation is successful, or an error object if it fails.
        """
        try:
            key = self.generateKeyFromPassword(password)
            fernet = Fernet(key)
            encrypted_data = fernet.encrypt(data.encode())
            with open(filePath, "wb") as f:
                f.write(encrypted_data)
            return True
        except Exception as e:
            return errors("E006", str(e))
        
    def encryptFile(self, filePath: str, password: str) -> Union[errors, bool]:
        """
        Encrypts a file using the provided key.
        @param filePath : The path to the file to encrypt.
        @param password : The password to generate the key from.
        @return : True if the operation is successful, or an error object if it fails.
        """
        try:
            key = self.generateKeyFromPassword(password)
            with open(filePath, "rb") as f:
                data = f.read()
            fernet = Fernet(key)
            encrypted_data = fernet.encrypt(data)
            with open(filePath, "wb") as f:
                f.write(encrypted_data)
            return True
        except Exception as e:
            return errors("E006", str(e))