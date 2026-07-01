from source.core.validation_engine.backends.avalidator import AValidator

class registry:
    def __init__(self, engine):
        self._registry = {}
        self.rule_registry = {}
        self.rules = {
            "completeness": {
                "not_null": ["column_id","threshold"],
            },
            
            "validity": {
                "regex": ["column_id","regex_pattern", "threshold"],
                "allowed_values": ["column_id","allowed_values", "threshold"],
                "range": ["column_id","min_value", "max_value", "threshold"],
                "min_length": ["column_id","min_length", "threshold"],
                "max_length": ["column_id","max_length", "threshold"],
                "parseable_date": ["column_id","date_format", "threshold"],
                "type_castable": ["column_id","data_type", "threshold"],
            },
            
            "uniqueness": {
                "unique": ["column_id","threshold"],
                "unique_combination": ["column_ids","threshold"],
                "duplicate_rate_below": ["column_id","threshold"],
            },
            
            "schema": {
                "schema_required_cols": ["column_id"],
                "type_check": ["column_id","type"],
                "column_not_in_schema": [],
                "column_order_check": ["column_id","expected_order"],
            },
            
            "consistency": {
                "cross_column_consistency": ["column_ids","threshold","consistency_rule"],
                "cross_table_consistency": ["table_name","column_id","threshold","consistency_rule"],
            },
            
            "timeliness": {
                "data_freshness": ["column_id","threshold"],
                "data_latency": ["column_id","threshold"],
            },
        }

    def registerRules(self, rules, validator: AValidator):
        """
        Registers a rule and its corresponding validation function in the registry.
        @param rules: The list of rules to register
        @param validator: The validator instance associated with the rules
        """
        