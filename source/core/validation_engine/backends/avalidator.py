from abc import ABC, abstractmethod


class AValidator(ABC):
    """
    Contract for validation backends. A backend declares which rules it can
    evaluate (supports) and evaluates a list of parsed Rule objects (validate).
    How each rule is implemented is the backend's own business — the catalogue
    of rule types lives in source/core/validation_engine/rules.py.
    """

    @abstractmethod
    def supports(self, rule) -> bool:
        """
        @param rule : A parsed Rule object.
        @return : True when this backend can evaluate the rule.
        """

    @abstractmethod
    def validate(self, rules):
        """
        @param rules : The list of parsed Rule objects to evaluate.
        @return : The validation results.
        """
