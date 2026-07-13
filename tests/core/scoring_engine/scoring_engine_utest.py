import unittest

import polars as pl

from source.core.inference_engine.types import InferredColumn
from source.core.profiling_engine.profiling_engine import profilingEngine
from source.core.scoring_engine.scoring_engine import scoringEngine
from source.core.scoring_engine.types import dataQualityScore
from source.core.validation_engine.backends.polars_validator import polars_validator
from source.core.validation_engine.rules import parseRules
from source.core.validation_engine.types import RuleOutcome, ScalarOutcome, ValidationResults
from source.helpers.errors import ScoringError


def expression_result(rule_name, valid_count, invalid_count, threshold, column_id=None,
                      severity="medium", weight=1.0):
    total = valid_count + invalid_count
    valid_rate = valid_count / total if total else 0.0
    return RuleOutcome(
        rule_name=rule_name,
        valid_count=valid_count,
        invalid_count=invalid_count,
        valid_rate=valid_rate,
        threshold=threshold,
        is_valid=valid_rate >= threshold,
        column_id=column_id,
        severity=severity,
        weight=weight,
    )


class TestRuleWeightsAndSeverity(unittest.TestCase):
    """Per-rule weight: weighted average within the dimension. Severity:
    carried onto ruleScore for presentation/JSON, never part of the math."""

    def setUp(self):
        self.engine = scoringEngine()

    def test_weight_scales_dimension_contribution(self):
        # completeness rules: 100-score weight 1, 0-score weight 3 -> 25.0
        results = ValidationResults(expression_results=[
            expression_result("not_null", 10, 0, 0.5, weight=1.0),
            expression_result("not_null", 0, 10, 0.5, weight=3.0),
        ])
        scored = self.engine.scoreValidation(results)
        self.assertAlmostEqual(scored["dimension_scores"]["completeness"].score, 25.0)

    def test_default_weights_are_a_plain_average(self):
        results = ValidationResults(expression_results=[
            expression_result("not_null", 10, 0, 0.5),
            expression_result("not_null", 0, 10, 0.5),
        ])
        scored = self.engine.scoreValidation(results)
        self.assertAlmostEqual(scored["dimension_scores"]["completeness"].score, 50.0)

    def test_severity_is_carried_but_never_changes_the_score(self):
        plain = ValidationResults(expression_results=[
            expression_result("not_null", 5, 5, 0.5)])
        severe = ValidationResults(expression_results=[
            expression_result("not_null", 5, 5, 0.5, severity="critical")])
        self.assertEqual(self.engine.scoreValidation(plain)["score"],
                         self.engine.scoreValidation(severe)["score"])
        self.assertEqual(self.engine.scoreValidation(severe)["rule_scores"][0].severity,
                         "critical")

    def test_rules_without_new_keys_score_identically_to_before(self):
        # the backward-compat pin: a legacy rules file (no severity/weight)
        # must produce the exact same numbers as before the feature
        results = ValidationResults(expression_results=[
            expression_result("not_null", 9, 1, 0.5),
            expression_result("unique", 7, 3, 0.5),
        ])
        scored = self.engine.scoreValidation(results)
        self.assertAlmostEqual(scored["dimension_scores"]["completeness"].score, 90.0)
        self.assertAlmostEqual(scored["dimension_scores"]["uniqueness"].score, 70.0)


class TestScoreValidation(unittest.TestCase):
    def setUp(self):
        self.engine = scoringEngine()

    def test_perfect_expression_results_score_100(self):
        results = ValidationResults(
            expression_results=[expression_result("not_null", 10, 0, 0.9)],
            scalar_results=[],
        )
        scored = self.engine.scoreValidation(results)
        self.assertEqual(scored["score"], 100.0)

    def test_rule_score_is_valid_rate_times_100(self):
        results = ValidationResults(
            expression_results=[expression_result("not_null", 8, 2, 0.9)],
            scalar_results=[],
        )
        scored = self.engine.scoreValidation(results)
        rule = scored["rule_scores"][0]
        self.assertAlmostEqual(rule.score, 80.0)
        self.assertFalse(rule.passed)

    def test_scalar_results_score_100_or_0(self):
        results = ValidationResults(
            expression_results=[],
            scalar_results=[
                ScalarOutcome(rule_name="schema_required_cols", result=True),
                ScalarOutcome(rule_name="type_check", result=False),
            ],
        )
        scored = self.engine.scoreValidation(results)
        scores = {r.rule_name: r.score for r in scored["rule_scores"]}
        self.assertEqual(scores["schema_required_cols"], 100.0)
        self.assertEqual(scores["type_check"], 0.0)

    def test_rules_grouped_into_dimensions(self):
        results = ValidationResults(
            expression_results=[
                expression_result("not_null", 10, 0, 0.9),
                expression_result("regex", 10, 0, 0.9),
                expression_result("unique", 10, 0, 0.9),
            ],
            scalar_results=[ScalarOutcome(rule_name="type_check", result=True)],
        )
        scored = self.engine.scoreValidation(results)
        self.assertCountEqual(
            scored["dimension_scores"].keys(),
            ["completeness", "validity", "uniqueness", "schema"],
        )

    def test_dimension_score_averages_its_rules(self):
        results = ValidationResults(
            expression_results=[
                expression_result("regex", 10, 0, 0.9),
                expression_result("range", 5, 5, 0.9),
            ],
            scalar_results=[],
        )
        scored = self.engine.scoreValidation(results)
        validity = scored["dimension_scores"]["validity"]
        self.assertAlmostEqual(validity.score, 75.0)
        self.assertEqual(validity.rule_count, 2)
        self.assertEqual(validity.passed_count, 1)
        self.assertEqual(validity.failed_count, 1)

    def test_unknown_rule_falls_back_to_custom_dimension(self):
        results = ValidationResults(
            expression_results=[],
            scalar_results=[ScalarOutcome(rule_name="my_special_rule", result=True)],
        )
        scored = self.engine.scoreValidation(results)
        self.assertIn("custom", scored["dimension_scores"])

    def test_weighted_score_uses_dimension_weights(self):
        engine = scoringEngine(dimension_weights={"completeness": 0.75, "validity": 0.25})
        results = ValidationResults(
            expression_results=[
                expression_result("not_null", 10, 0, 0.9),   # completeness: 100
                expression_result("regex", 0, 10, 0.9),      # validity: 0
            ],
            scalar_results=[],
        )
        scored = engine.scoreValidation(results)
        self.assertAlmostEqual(scored["score"], 75.0)

    def test_invalid_input_raises(self):
        with self.assertRaises(ScoringError):
            self.engine.scoreValidation(None)

    def test_malformed_results_raise(self):
        results = ValidationResults(expression_results=[{"rule_name": "not_null"}], scalar_results=[])
        with self.assertRaises(ScoringError):
            self.engine.scoreValidation(results)

    def test_scores_real_validator_output(self):
        df = pl.DataFrame({"id": [1, 2, 3, None], "name": ["a", "b", "b", "c"]})
        validator = polars_validator(df)
        results = validator.validate(parseRules([
            {"rule_name": "not_null", "column_id": "id", "threshold": 0.5},
            {"rule_name": "schema_required_cols", "column_ids": ["id", "name"]},
        ]))
        scored = self.engine.scoreValidation(results)
        self.assertEqual(len(scored["rule_scores"]), 2)


class TestScoreProfile(unittest.TestCase):
    def setUp(self):
        self.engine = scoringEngine()

    def test_scores_real_profiler_output(self):
        df = pl.DataFrame({"a": [1.0, 2.0, 3.0, None], "b": ["x", "y", "z", "w"]})
        profile = profilingEngine().profileData(df)
        scored = self.engine.scoreProfile(profile)
        self.assertCountEqual(scored["column_scores"].keys(), ["a", "b"])

    def test_column_without_nulls_or_outliers_scores_100(self):
        df = pl.DataFrame({"a": [1.0, 2.0, 3.0, 4.0]})
        profile = profilingEngine().profileData(df)
        scored = self.engine.scoreProfile(profile)
        self.assertAlmostEqual(scored["column_scores"]["a"], 100.0)

    def test_null_percentage_lowers_column_score(self):
        df = pl.DataFrame({"b": ["x", "y", None, None]})
        profile = profilingEngine().profileData(df)
        scored = self.engine.scoreProfile(profile)
        self.assertAlmostEqual(scored["column_scores"]["b"], 50.0)

    def test_overall_score_is_mean_of_column_scores(self):
        df = pl.DataFrame({"full": ["x", "y", "z", "w"], "half": ["x", "y", None, None]})
        profile = profilingEngine().profileData(df)
        scored = self.engine.scoreProfile(profile)
        expected = (scored["column_scores"]["full"] + scored["column_scores"]["half"]) / 2
        self.assertAlmostEqual(scored["score"], expected)

    def test_invalid_input_raises(self):
        with self.assertRaises(ScoringError):
            self.engine.scoreProfile(None)

    def test_malformed_profile_raises(self):
        with self.assertRaises(ScoringError):
            self.engine.scoreProfile({"no_statistic": []})


class TestScoreInference(unittest.TestCase):
    def setUp(self):
        self.engine = scoringEngine()
        self.schema = {
            "id": InferredColumn(type="Int64", confidence=1.0, comment="", total_count=4, valid_count=4),
            "mixed": InferredColumn(type="String", confidence=0.6, comment="", total_count=4, valid_count=4),
        }

    def test_score_is_mean_confidence_times_100(self):
        scored = self.engine.scoreInference(self.schema)
        self.assertAlmostEqual(scored["score"], 80.0)

    def test_low_confidence_columns_detected(self):
        scored = self.engine.scoreInference(self.schema)
        self.assertEqual(scored["low_confidence_columns"], ["mixed"])

    def test_confidence_threshold_is_configurable(self):
        engine = scoringEngine(confidence_threshold=0.5)
        scored = engine.scoreInference(self.schema)
        self.assertEqual(scored["low_confidence_columns"], [])

    def test_empty_schema_scores_0(self):
        scored = self.engine.scoreInference({})
        self.assertEqual(scored["score"], 0.0)

    def test_invalid_input_raises(self):
        with self.assertRaises(ScoringError):
            self.engine.scoreInference(None)


class TestCompileScore(unittest.TestCase):
    def setUp(self):
        self.engine = scoringEngine()
        self.validation_results = ValidationResults(
            expression_results=[expression_result("not_null", 9, 1, 0.8)],
            scalar_results=[ScalarOutcome(rule_name="type_check", result=True)],
        )
        self.schema = {
            "a": InferredColumn(type="Int64", confidence=1.0, comment="", total_count=4, valid_count=4),
        }

    def test_requires_at_least_one_result(self):
        with self.assertRaises(ScoringError):
            self.engine.compileScore()

    def test_returns_data_quality_score(self):
        score = self.engine.compileScore(validation_results=self.validation_results)
        self.assertIsInstance(score, dataQualityScore)

    def test_validation_only_overall_equals_validation_score(self):
        score = self.engine.compileScore(validation_results=self.validation_results)
        self.assertAlmostEqual(score.overall_score, score.validation_score)
        self.assertIsNone(score.profiling_score)
        self.assertIsNone(score.inference_score)

    def test_source_weights_renormalized_over_provided_sources(self):
        engine = scoringEngine(source_weights={"validation": 0.5, "profiling": 0.3, "inference": 0.2})
        score = engine.compileScore(
            validation_results=self.validation_results,
            inferred_schema=self.schema,
        )
        expected = (score.validation_score * 0.5 + score.inference_score * 0.2) / 0.7
        self.assertAlmostEqual(score.overall_score, expected)

    def test_failed_rules_collected(self):
        results = ValidationResults(
            expression_results=[expression_result("not_null", 1, 9, 0.9)],
            scalar_results=[ScalarOutcome(rule_name="type_check", result=False)],
        )
        score = self.engine.compileScore(validation_results=results)
        self.assertCountEqual(score.failed_rules, ["not_null", "type_check"])

    def test_grades(self):
        for value, expected in [(95.0, "A"), (85.0, "B"), (75.0, "C"), (65.0, "D"), (30.0, "F")]:
            self.assertEqual(self.engine._scoringEngine__grade(value), expected)

    def test_column_scores_merged_from_profile_and_inference(self):
        df = pl.DataFrame({"a": [1.0, 2.0, 3.0, 4.0]})
        profile = profilingEngine().profileData(df)
        score = self.engine.compileScore(profile=profile, inferred_schema=self.schema)
        # profile score for "a" is 100 and inference confidence is 1.0 -> merged 100
        self.assertAlmostEqual(score.column_scores["a"], 100.0)

    def test_to_dict_is_serializable(self):
        score = self.engine.compileScore(
            validation_results=self.validation_results,
            inferred_schema=self.schema,
        )
        as_dict = score.toDict()
        self.assertIsInstance(as_dict, dict)
        self.assertIn("overall_score", as_dict)
        self.assertIsInstance(as_dict["dimension_scores"]["completeness"], dict)
        self.assertIsInstance(as_dict["rule_scores"][0], dict)

    def test_malformed_profile_raises(self):
        with self.assertRaises(ScoringError):
            self.engine.compileScore(profile={"no_statistic": []})

    def test_full_pipeline_compilation(self):
        df = pl.DataFrame({"id": [1, 2, 3, 4], "name": ["a", "b", "c", None]})
        validator = polars_validator(df)
        validation = validator.validate(parseRules([
            {"rule_name": "not_null", "column_id": "name", "threshold": 0.5},
            {"rule_name": "unique", "column_id": "id", "threshold": 1.0},
        ]))
        profile = profilingEngine().profileData(df)
        score = self.engine.compileScore(validation_results=validation, profile=profile)
        self.assertIsInstance(score, dataQualityScore)
        self.assertGreater(score.overall_score, 0.0)
        self.assertLessEqual(score.overall_score, 100.0)
        self.assertIn(score.grade, ["A", "B", "C", "D", "F"])


class TestRuleScoreColumnAttribution(unittest.TestCase):
    """
    Guards §2.1: the column carried by validation results is propagated into
    the ruleScore objects, so reports and recommendations can attribute a rule
    to the column it was evaluated on.
    """

    def setUp(self):
        self.engine = scoringEngine()

    def test_expression_result_column_id_reaches_rule_score(self):
        result = expression_result("not_null", 8, 2, 0.9, column_id="email")
        scored = self.engine.scoreValidation(ValidationResults(expression_results=[result], scalar_results=[]))
        self.assertEqual(scored["rule_scores"][0].column_id, "email")

    def test_scalar_result_column_id_reaches_rule_score(self):
        scalar = ScalarOutcome(rule_name="type_check", result=False, column_id="age")
        scored = self.engine.scoreValidation(ValidationResults(expression_results=[], scalar_results=[scalar]))
        self.assertEqual(scored["rule_scores"][0].column_id, "age")

    def test_missing_column_id_defaults_to_none(self):
        result = expression_result("not_null", 8, 2, 0.9)
        scored = self.engine.scoreValidation(ValidationResults(expression_results=[result], scalar_results=[]))
        self.assertIsNone(scored["rule_scores"][0].column_id)

    def test_column_attribution_from_real_validator(self):
        df = pl.DataFrame({"id": [1, 2, None], "name": ["a", "b", "b"]})
        validator = polars_validator(df)
        results = validator.validate(parseRules([
            {"rule_name": "not_null", "column_id": "id", "threshold": 0.5},
            {"rule_name": "unique", "column_id": "name", "threshold": 0.5},
        ]))
        scored = self.engine.scoreValidation(results)
        columns = [rule.column_id for rule in scored["rule_scores"]]
        self.assertEqual(columns, ["id", "name"])


if __name__ == "__main__":
    unittest.main()
