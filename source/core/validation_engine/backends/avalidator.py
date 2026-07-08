from abc import ABC, abstractmethod

class AValidator(ABC):
    
    @abstractmethod
    def validate(self, rules):
        pass
    
    @abstractmethod
    def applyRateRule(self, rule_name, valid_expr, threshold, column_id=None):
        pass
    
    @abstractmethod
    def notNull(self, column_id, threshold):
        pass
    
    @abstractmethod
    def regex(self, column_id, regex_pattern, threshold):
        pass
    
    @abstractmethod
    def allowedValues(self, column_id, allowed_values, threshold):
        pass
    
    @abstractmethod
    def range(self, column_id, min_value, max_value, threshold):
        pass
    
    @abstractmethod
    def minLength(self, column_id, min_length, threshold):
        pass
    
    @abstractmethod
    def maxLength(self, column_id, max_length, threshold):
        pass
    
    @abstractmethod
    def parseableDate(self, column_id, date_format, threshold):
        pass
    
    @abstractmethod
    def typeCastable(self, column_id, data_type, threshold):
        pass
    
    @abstractmethod
    def unique(self, column_id, threshold):
        pass
    
    @abstractmethod
    def uniqueCombination(self, column_ids, threshold):
        pass
    
    @abstractmethod
    def duplicateRateBelow(self, column_id, threshold):
        pass
    
    @abstractmethod
    def schemaRequiredCols(self, column_ids):
        pass
    
    @abstractmethod
    def typeCheck(self, column_id, expected_type):
        pass
    
    @abstractmethod
    def columnNotInSchema(self, column_id):
        pass
    
    @abstractmethod
    def columnOrderCheck(self, column_id, expected_order):
        pass
    
    @abstractmethod
    def crossColumnConsistency(self, column_ids, threshold, consistency_rule):
        pass
    
    @abstractmethod
    def crossTableConsistency(self, table_name, column_id, threshold, consistency_rule):
        pass
    
    @abstractmethod
    def dataFreshness(self, column_id, threshold):
        pass
    
    @abstractmethod
    def dataLatency(self, column_id, threshold):
        pass
    
    @abstractmethod
    def customRule(self, rule_function, params):
        pass