from dataclasses import dataclass
from enum import Enum
from typing import Optional


@dataclass
class InferredColumn:
    """
    Inference result for one column: the inferred polars type (as a string),
    how confident the inference is, and the counts it was based on. Not frozen:
    inferSemanticTypes sets semantic_type after the fact.
    """
    type: str
    confidence: float
    comment: str
    total_count: int
    valid_count: int
    semantic_type: Optional[str] = None


class schemaType(Enum):
    """
    Enum-like class to represent the type of schema.
    """
    DATE  = "DATE"
    DATETIME = "DATETIME"
    TEXT = "TEXT"
    INTEGER = "INTEGER"
    FLOAT = "FLOAT"
    BOOLEAN = "BOOLEAN"
    OBJECT = "OBJECT"
    ARRAY = "ARRAY"

"""
    Regular expressions for validating various schema types.
    These regex patterns can be used to validate data against the expected format for each schema type.
"""
schemaFormats: dict[str, str] = {
    "DATE": r"^(?:(?:31/(?:0[13578]|1[02])|(?:29|30)/(?:0[13-9]|1[0-2])|(?:0[1-9]|1[0-9]|2[0-8])/(?:0[1-9]|1[0-2]))/(?:19|20)[0-9]{2}|29/02/(?:(?:19|20)(?:0[48]|[2468][048]|[13579][26])|2000))$",
    "TIME": r"^(?:[01][0-9]|2[0-3]):[0-5][0-9](?::[0-5][0-9])?$",
    "TIMESTAMP": r"^(?:19|20)[0-9]{2}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12][0-9]|3[01])T(?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9](?:\.[0-9]+)?(?:Z|[+-](?:[01][0-9]|2[0-3]):?[0-5][0-9])$",
    "EMAIL": r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$",
    "PHONE": r"^\+?[1-9][0-9]{1,14}$",
    "POSTAL_CODE": r"^(?:[0-9]{5}(?:-[0-9]{4})?|[A-Za-z][0-9][A-Za-z][ -]?[0-9][A-Za-z][0-9]|[A-Za-z]{1,2}[0-9]{1,2}[A-Za-z]?\s?[0-9][A-Za-z]{2}|[0-9]{4}\s?[A-Za-z]{2}|[0-9]{4,6})$",
    "URL": r"^[A-Za-z][A-Za-z0-9+.-]*://[^\s]+$",
    "IPV4": r"^(?:(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)$",
    "IPV6": r"^(?:(?:[0-9A-Fa-f]{1,4}:){7}[0-9A-Fa-f]{1,4}|(?:[0-9A-Fa-f]{1,4}:){1,7}:|(?:[0-9A-Fa-f]{1,4}:){1,6}:[0-9A-Fa-f]{1,4}|(?:[0-9A-Fa-f]{1,4}:){1,5}(?::[0-9A-Fa-f]{1,4}){1,2}|(?:[0-9A-Fa-f]{1,4}:){1,4}(?::[0-9A-Fa-f]{1,4}){1,3}|(?:[0-9A-Fa-f]{1,4}:){1,3}(?::[0-9A-Fa-f]{1,4}){1,4}|(?:[0-9A-Fa-f]{1,4}:){1,2}(?::[0-9A-Fa-f]{1,4}){1,5}|[0-9A-Fa-f]{1,4}:(?::[0-9A-Fa-f]{1,4}){1,6}|:(?::[0-9A-Fa-f]{1,4}){1,7}|::)$",
    "CREDIT_CARD": r"^(?:4[0-9]{12}(?:[0-9]{3})?|5[1-5][0-9]{14}|(?:222[1-9]|22[3-9][0-9]|2[3-6][0-9]{2}|27[01][0-9]|2720)[0-9]{12}|3[47][0-9]{13}|3(?:0[0-5]|[68][0-9])[0-9]{11}|6(?:011|5[0-9]{2})[0-9]{12}|(?:2131|1800|35[0-9]{3})[0-9]{11})$",
    "MAC_ADDRESS": r"^(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}$",
    "UUID": r"^[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}$",
    "HEX_COLOR": r"^#?(?:[A-Fa-f0-9]{6}|[A-Fa-f0-9]{3})$",
    "BASE64": r"^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$",
    "SLUG": r"^[a-z0-9]+(?:-[a-z0-9]+)*$",
    "TEXT": r"^[A-Za-z0-9\s]+$",
    "DIGIT": r"^[+-]?[0-9]+$",
    "DOUBLE": r"^[+-]?(?:[0-9]*\.[0-9]+|[0-9]+)$",
    "BOOLEAN": r"^(?:true|false|True|False|TRUE|FALSE|1|0)$",
    "SEPARATED_LIST": r"^[^,;/\\.]+(?:[,;/\\.][^,;/\\.]+)*$",
}
    

class schemaConstraint(Enum):
    """
    Enum-like class to represent the constraints of schema.
    """
    PRIMARY_KEY = "PRIMARY_KEY"
    UNIQUE = "UNIQUE"
    NOT_NULL = "NOT_NULL"
    MIN_LENGTH = "MIN_LENGTH"
    MAX_LENGTH = "MAX_LENGTH"
    MIN_VALUE = "MIN_VALUE"
    MAX_VALUE = "MAX_VALUE"
    
    
