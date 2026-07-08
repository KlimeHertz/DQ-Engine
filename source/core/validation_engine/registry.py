from source.core.validation_engine.backends.avalidator import AValidator

class registry:
    def __init__(self, engine : AValidator):
        self._registry = {}
        self.rule_registry = {}
        self.__catalogueRules(engine)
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
                "schema_required_cols": ["column_ids"],
                "type_check": ["column_id","expected_type"],
                "column_not_in_schema": ["column_id"],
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
            
            "custom": {
                "custom_rule": ["rule_function","params"],
            }
        }
        
    def getRuleFunction(self, rule_name):
        """
        Retrieves the validation function associated with the provided rule name.
        @param rule_name: The name of the rule to retrieve the function for
        @return: The validation function corresponding to the rule name
        """
        if rule_name not in self.rulesCatalogue:
            raise ValueError(f"Rule '{rule_name}' is not registered in the registry.")
        
        return self.rulesCatalogue[rule_name]
        
    def __catalogueRules(self, validator: AValidator):
        """
        Catalogues the rules from the provided validator into the registry.
        @param validator: An instance of AValidator containing rules to catalogue
        """
        self.rulesCatalogue = {
            "not_null" : validator.notNull,
            "regex" : validator.regex,
            "allowed_values" : validator.allowedValues,
            "range" : validator.range,
            "min_length" : validator.minLength,
            "max_length" : validator.maxLength,
            "parseable_date" : validator.parseableDate,
            "type_castable" : validator.typeCastable,
            "unique" : validator.unique,
            "unique_combination" : validator.uniqueCombination,
            "duplicate_rate_below" : validator.duplicateRateBelow,
            "schema_required_cols" : validator.schemaRequiredCols,
            "type_check" : validator.typeCheck,
            "column_not_in_schema" : validator.columnNotInSchema,
            "column_order_check" : validator.columnOrderCheck,
            "cross_column_consistency" : validator.crossColumnConsistency,
            "cross_table_consistency" : validator.crossTableConsistency,
            "data_freshness" : validator.dataFreshness,
            "data_latency" : validator.dataLatency,
            "custom_rule" : validator.customRule,
        }

    def registerRules(self, rules):
        """
        Registers a rule and its corresponding validation function in the registry.
        @param rules: The list of rules to register
        
        """
        for index, rule in enumerate(rules):
            rule_name = rule['rule_name']
            self.__checkRuleValidity(rule_name, rule)
            # Key by a unique id: the same rule type can be applied to several
            # columns, so keying by rule_name alone would drop all but the last.
            self.rule_registry[f"{rule_name}#{index}"] = rule
        
        
    def __checkRuleValidity(self, rule_name: str, rule_object: dict):
        """
        Checks if the provided rule name and parameters are valid based on the predefined rules.
        @param rule_name: The name of the rule to check
        @param rule_object: The rule object containing parameters to validate
        all "params" should be in the self.rules[rule_name] array
        """
        expected_params = None
        for category_rules in self.rules.values():
            if rule_name in category_rules:
                expected_params = category_rules[rule_name]
                break

        if expected_params is None:
            raise ValueError(f"Unknown rule '{rule_name}'.")

        provided = {param for param in rule_object.keys() if param != "rule_name"}

        unexpected = provided - set(expected_params)
        if unexpected:
            raise ValueError(
                f"Invalid parameter(s) {sorted(unexpected)} for rule '{rule_name}'. "
                f"Expected parameters: {expected_params}"
            )

        missing = set(expected_params) - provided
        if missing:
            raise ValueError(
                f"Missing required parameter(s) {sorted(missing)} for rule '{rule_name}'. "
                f"Expected parameters: {expected_params}"
            )