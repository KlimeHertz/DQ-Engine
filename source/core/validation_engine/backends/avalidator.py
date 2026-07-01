from abc import ABC, abstractmethod

class AValidator(ABC):
    
    @abstractmethod
    def validate(self, data, schema, rules):
        pass
    
    @abstractmethod
    def validateCompleteness(self):
        pass
    
    @abstractmethod
    def validateUniqueness(self):
        pass
    
    @abstractmethod
    def validateValidity(self):
        pass
    
    @abstractmethod
    def validateSchema(self):
        pass
    
    @abstractmethod
    def validateConsistency(self):
        pass
    
    @abstractmethod
    def validateTimeliness(self):
        pass
    
    @abstractmethod
    def validateReferentialIntegrity(self):
        pass
    
    @abstractmethod
    def validateAccuracy(self):
        pass
    