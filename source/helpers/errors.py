
class errors:
    """
    This class is responsible for handling errors.
    """
    
    def __init__(self,errorCode):
        self.error_msg = ""
        self.error_code = errorCode
        self.errors_dict = {
            "E001": "Invalid rules file",
            "E002": "Failed to create working directory",
            "E003": "Failed to create input directory",
            "E004": "Failed to create output directory",
            "E005": "Failed to generate key from password",
            "E006": "Failed to encrypt or decrypt file",
            "E007": "Failed to move file"
        }
        
    @classmethod
    def getErrorMsg(cls, error_code):
        """
        Returns the error message corresponding to the given error code. 
        @param error_code : The error code for which to retrieve the message.
        @return : The error message corresponding to the error code.
        """
        return cls.errors_dict.get(error_code, "Unknown error")