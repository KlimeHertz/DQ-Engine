import unittest

import polars as pl

from source.core.validation_engine.backends.polars_validator import polars_validator
from source.core.validation_engine.rules import RULE_SPECS, Rule, columnIdOf, parseRules
from source.helpers.errors import ConfigLoadError


class TestRuleSpecsCatalogue(unittest.TestCase):
    def test_has_the_twenty_rule_types(self):
        self.assertEqual(len(RULE_SPECS), 20)

    def test_every_spec_method_exists_on_the_polars_backend(self):
        # drift guard: RULE_SPECS is the single source of truth, so every
        # declared method must exist on the backend that claims to implement it
        validator = polars_validator(pl.DataFrame({"a": [1]}))
        for spec in RULE_SPECS.values():
            self.assertTrue(
                callable(getattr(validator, spec.method, None)),
                f"RULE_SPECS['{spec.name}'].method = '{spec.method}' is not a polars_validator method",
            )

    def test_only_cross_table_consistency_remains_unimplemented(self):
        # it presupposes a second data source, which the single-input
        # config.json cannot express yet (see CHANGELOG for the design sketch)
        unimplemented = {name for name, spec in RULE_SPECS.items() if not spec.implemented}
        self.assertEqual(unimplemented, {"cross_table_consistency"})

    def test_every_spec_has_dimension_and_fix(self):
        for spec in RULE_SPECS.values():
            self.assertTrue(spec.dimension)
            self.assertTrue(spec.fix)

    def test_derived_views_match_the_specs(self):
        from source.core.recommendation_engine.recommendation_engine import recommendationEngine
        from source.core.scoring_engine.scoring_engine import scoringEngine
        self.assertEqual(scoringEngine.RULE_DIMENSIONS["not_null"], "completeness")
        self.assertEqual(set(scoringEngine.RULE_DIMENSIONS), set(RULE_SPECS))
        self.assertEqual(set(recommendationEngine.RULE_FIXES), set(RULE_SPECS))


class TestParseRules(unittest.TestCase):
    def test_parses_a_valid_rule(self):
        rules = parseRules([{"rule_name": "not_null", "column_id": "a", "threshold": 0.9}])
        self.assertEqual(len(rules), 1)
        rule = rules[0]
        self.assertEqual(rule.name, "not_null")
        self.assertEqual(rule.dimension, "completeness")
        self.assertEqual(rule.params, {"column_id": "a", "threshold": 0.9})
        self.assertEqual(rule.column_id, "a")

    def test_rule_ids_are_stable_and_unique(self):
        rules = parseRules([
            {"rule_name": "not_null", "column_id": "a", "threshold": 0.9},
            {"rule_name": "not_null", "column_id": "b", "threshold": 0.9},
        ])
        self.assertEqual([rule.rule_id for rule in rules], ["not_null#0", "not_null#1"])

    def test_multi_column_rule_joins_column_ids(self):
        rules = parseRules([{"rule_name": "unique_combination", "column_ids": ["a", "b"], "threshold": 0.9}])
        self.assertEqual(rules[0].column_id, "a,b")

    def test_table_level_rule_has_no_column(self):
        rules = parseRules([{"rule_name": "column_order_check", "column_id": None, "expected_order": 0}])
        self.assertIsNone(rules[0].column_id)

    def test_unknown_rule_raises_with_known_rules_listed(self):
        with self.assertRaises(ConfigLoadError) as cm:
            parseRules([{"rule_name": "no_such_rule"}])
        self.assertIn("no_such_rule", str(cm.exception))
        self.assertIn("not_null", str(cm.exception))

    def test_missing_param_raises_with_expected_params(self):
        with self.assertRaises(ConfigLoadError) as cm:
            parseRules([{"rule_name": "regex", "column_id": "a", "threshold": 0.9}])
        self.assertIn("regex_pattern", str(cm.exception))

    def test_unexpected_param_raises(self):
        with self.assertRaises(ConfigLoadError) as cm:
            parseRules([{"rule_name": "not_null", "column_id": "a", "threshold": 0.9, "oops": 1}])
        self.assertIn("oops", str(cm.exception))

    def test_unimplemented_rule_raises_at_parse_time(self):
        # §1.6's long-term home: unimplemented rules fail at load, not mid-audit
        with self.assertRaises(ConfigLoadError) as cm:
            parseRules([{"rule_name": "cross_table_consistency"}])
        self.assertIn("not implemented", str(cm.exception))

    def test_custom_rule_is_rejected_from_config(self):
        with self.assertRaises(ConfigLoadError) as cm:
            parseRules([{"rule_name": "custom_rule", "rule_function": "fn", "params": {}}])
        self.assertIn("programmatically", str(cm.exception))

    def test_rule_without_name_raises(self):
        with self.assertRaises(ConfigLoadError):
            parseRules([{"column_id": "a"}])

    def test_error_message_names_the_source_file(self):
        with self.assertRaises(ConfigLoadError) as cm:
            parseRules([{"rule_name": "nope"}], source="rules.yaml")
        self.assertIn("rules.yaml", str(cm.exception))

    def test_empty_list_parses_to_empty_list(self):
        self.assertEqual(parseRules([]), [])


class TestSeverityAndWeight(unittest.TestCase):
    """Optional per-rule keys: accepted everywhere, validated eagerly, kept
    out of params so dispatch signatures never see them."""

    def test_defaults_applied(self):
        rules = parseRules([{"rule_name": "not_null", "column_id": "a", "threshold": 0.9}])
        self.assertEqual(rules[0].severity, "medium")
        self.assertEqual(rules[0].weight, 1.0)

    def test_severity_and_weight_accepted_and_normalized(self):
        rules = parseRules([{"rule_name": "not_null", "column_id": "a", "threshold": 0.9,
                             "severity": "Critical", "weight": 3}])
        self.assertEqual(rules[0].severity, "critical")
        self.assertEqual(rules[0].weight, 3.0)

    def test_optional_keys_stay_out_of_params(self):
        rules = parseRules([{"rule_name": "not_null", "column_id": "a", "threshold": 0.9,
                             "severity": "high", "weight": 2}])
        self.assertNotIn("severity", rules[0].params)
        self.assertNotIn("weight", rules[0].params)

    def test_invalid_severity_rejected_at_load(self):
        from source.helpers.errors import ConfigLoadError
        with self.assertRaises(ConfigLoadError) as cm:
            parseRules([{"rule_name": "not_null", "column_id": "a", "threshold": 0.9,
                         "severity": "urgent"}], source="rules.yaml")
        self.assertIn("severity", str(cm.exception))
        self.assertIn("rules.yaml", str(cm.exception))

    def test_invalid_weight_rejected_at_load(self):
        from source.helpers.errors import ConfigLoadError
        for bad in (0, -1, "heavy", True):
            with self.assertRaises(ConfigLoadError, msg=repr(bad)):
                parseRules([{"rule_name": "not_null", "column_id": "a", "threshold": 0.9,
                             "weight": bad}])


class TestValidatorSupports(unittest.TestCase):
    def setUp(self):
        self.validator = polars_validator(pl.DataFrame({"a": [1]}))

    def test_supports_an_implemented_rule(self):
        rule = parseRules([{"rule_name": "not_null", "column_id": "a", "threshold": 0.9}])[0]
        self.assertTrue(self.validator.supports(rule))

    def test_does_not_support_unimplemented_rules(self):
        rule = Rule(rule_id="x#0", name="cross_table_consistency", dimension="consistency",
                    params={"table_name": "t", "column_id": "a", "threshold": 0.9,
                            "consistency_rule": "a >= 0"}, column_id="a")
        self.assertFalse(self.validator.supports(rule))

    def test_does_not_support_unknown_rules(self):
        rule = Rule(rule_id="x#0", name="no_such_rule", dimension="?", params={})
        self.assertFalse(self.validator.supports(rule))


class TestColumnIdOf(unittest.TestCase):
    def test_column_id_passthrough(self):
        self.assertEqual(columnIdOf({"column_id": "a"}), "a")

    def test_column_ids_joined(self):
        self.assertEqual(columnIdOf({"column_ids": ["a", "b"]}), "a,b")

    def test_no_column_returns_none(self):
        self.assertIsNone(columnIdOf({"threshold": 0.9}))


if __name__ == "__main__":
    unittest.main()
