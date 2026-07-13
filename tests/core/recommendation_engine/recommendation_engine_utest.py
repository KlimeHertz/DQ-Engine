import unittest

import polars as pl

from source.core.inference_engine.types import InferredColumn
from source.core.profiling_engine.profiling_engine import profilingEngine
from source.core.recommendation_engine.recommendation_engine import recommendationEngine
from source.core.recommendation_engine.types import recommendationReport
from source.core.scoring_engine.scoring_engine import scoringEngine
from source.core.validation_engine.backends.polars_validator import polars_validator
from source.core.validation_engine.rules import parseRules
from source.core.validation_engine.types import RuleOutcome, ScalarOutcome, ValidationResults
from source.helpers.errors import RecommendationError


def expression_result(rule_name, valid_count, invalid_count, threshold, column_id=None):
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
    )


class TestRecommendFromValidation(unittest.TestCase):
    def setUp(self):
        self.engine = recommendationEngine()

    def test_passing_rules_produce_no_recommendations(self):
        results = ValidationResults(
            expression_results=[expression_result("not_null", 10, 0, 0.9)],
            scalar_results=[ScalarOutcome(rule_name="type_check", result=True)],
        )
        self.assertEqual(self.engine.recommendFromValidation(results), [])

    def test_failed_expression_rule_produces_recommendation(self):
        results = ValidationResults(
            expression_results=[expression_result("not_null", 8, 2, 0.9)],
            scalar_results=[],
        )
        recommendations = self.engine.recommendFromValidation(results)
        self.assertEqual(len(recommendations), 1)
        self.assertIn("not_null", recommendations[0].message)
        self.assertIsNone(recommendations[0].column)

    def test_severity_high_when_valid_rate_below_half(self):
        results = ValidationResults(
            expression_results=[
                expression_result("regex", 2, 8, 0.9),
                expression_result("range", 8, 2, 0.9),
            ],
            scalar_results=[],
        )
        recommendations = self.engine.recommendFromValidation(results)
        severities = {r.message.split("'")[1]: r.severity for r in recommendations}
        self.assertEqual(severities["regex"], "HIGH")
        self.assertEqual(severities["range"], "MEDIUM")

    def test_failed_scalar_rule_is_high_severity(self):
        results = ValidationResults(
            expression_results=[],
            scalar_results=[ScalarOutcome(rule_name="schema_required_cols", result=False)],
        )
        recommendations = self.engine.recommendFromValidation(results)
        self.assertEqual(recommendations[0].severity, "HIGH")
        self.assertEqual(recommendations[0].dimension, "schema")

    def test_invalid_input_raises(self):
        with self.assertRaises(RecommendationError):
            self.engine.recommendFromValidation(None)


class TestRecommendFromProfile(unittest.TestCase):
    def setUp(self):
        self.engine = recommendationEngine()

    def test_clean_column_produces_no_recommendations(self):
        df = pl.DataFrame({"a": ["x", "y", "z", "w"]})
        profile = profilingEngine().profileData(df)
        self.assertEqual(self.engine.recommendFromProfile(profile), {})

    def test_nulls_produce_completeness_recommendation(self):
        df = pl.DataFrame({"a": ["x", "y", None, None]})
        profile = profilingEngine().profileData(df)
        recommendations = self.engine.recommendFromProfile(profile)
        self.assertIn("a", recommendations)
        rec = recommendations["a"][0]
        self.assertEqual(rec.dimension, "completeness")
        self.assertEqual(rec.severity, "HIGH")  # 50% nulls >= 20% threshold
        self.assertEqual(rec.suggested_rule["rule_name"], "not_null")

    def test_low_null_percentage_is_medium_severity(self):
        df = pl.DataFrame({"a": ["x"] * 99 + [None]})
        profile = profilingEngine().profileData(df)
        recommendations = self.engine.recommendFromProfile(profile)
        self.assertEqual(recommendations["a"][0].severity, "MEDIUM")

    def test_fully_null_column_suggests_dropping(self):
        df = pl.DataFrame({"a": [None, None, None]}, schema={"a": pl.String})
        profile = profilingEngine().profileData(df)
        recommendations = self.engine.recommendFromProfile(profile)
        self.assertIn("entirely null", recommendations["a"][0].message)

    def test_outliers_produce_validity_recommendation(self):
        values = [1.0] * 50 + [2.0] * 49 + [1000.0] * 6
        df = pl.DataFrame({"a": values})
        profile = profilingEngine().profileData(df)
        recommendations = self.engine.recommendFromProfile(profile)
        self.assertIn("a", recommendations)
        messages = " ".join(r.message for r in recommendations["a"])
        self.assertIn("outliers", messages)

    def test_constant_column_detected(self):
        df = pl.DataFrame({"a": ["same", "same", "same"]})
        profile = profilingEngine().profileData(df)
        recommendations = self.engine.recommendFromProfile(profile)
        self.assertIn("single distinct value", recommendations["a"][0].message)

    def test_malformed_profile_raises(self):
        with self.assertRaises(RecommendationError):
            self.engine.recommendFromProfile({"bad": []})


class TestRecommendFromInference(unittest.TestCase):
    def setUp(self):
        self.engine = recommendationEngine()

    def test_low_confidence_column_flagged(self):
        schema = {"a": InferredColumn(type="Int64", confidence=0.6, comment="", total_count=10, valid_count=10)}
        recommendations = self.engine.recommendFromInference(schema)
        self.assertIn("mixed content", recommendations["a"][0].message)
        self.assertEqual(recommendations["a"][0].severity, "HIGH")

    def test_castable_column_suggests_type_castable_rule(self):
        schema = {"a": InferredColumn(type="Int64", confidence=1.0, comment="", total_count=10, valid_count=10)}
        recommendations = self.engine.recommendFromInference(schema)
        rec = recommendations["a"][0]
        self.assertEqual(rec.suggested_rule["rule_name"], "type_castable")
        self.assertEqual(rec.suggested_rule["data_type"], "Int64")

    def test_confident_string_column_produces_no_type_recommendation(self):
        schema = {"a": InferredColumn(type="String", confidence=1.0, comment="", total_count=10, valid_count=10)}
        self.assertEqual(self.engine.recommendFromInference(schema), {})

    def test_null_like_placeholders_flagged(self):
        schema = {"a": InferredColumn(type="String", confidence=1.0, comment="", total_count=10, valid_count=7)}
        recommendations = self.engine.recommendFromInference(schema)
        self.assertIn("null-like placeholder", recommendations["a"][0].message)

    def test_semantic_type_suggests_regex_rule(self):
        schema = {"a": InferredColumn(type="String", confidence=1.0, comment="",
                                      total_count=10, valid_count=10, semantic_type="EMAIL")}
        recommendations = self.engine.recommendFromInference(schema)
        rec = recommendations["a"][0]
        self.assertIn("EMAIL", rec.message)
        self.assertEqual(rec.suggested_rule["rule_name"], "regex")

    def test_invalid_input_raises(self):
        with self.assertRaises(RecommendationError):
            self.engine.recommendFromInference(None)


class TestRecommendFromScore(unittest.TestCase):
    def setUp(self):
        self.engine = recommendationEngine()
        self.scorer = scoringEngine()

    def test_poor_grade_produces_global_recommendation(self):
        results = ValidationResults(
            expression_results=[expression_result("not_null", 1, 9, 0.9)],
            scalar_results=[],
        )
        score = self.scorer.compileScore(validation_results=results)
        recommendations = self.engine.recommendFromScore(score)
        messages = " ".join(r.message for r in recommendations["global_recommendations"])
        self.assertIn("Overall data quality is poor", messages)

    def test_weak_dimension_produces_global_recommendation(self):
        results = ValidationResults(
            expression_results=[expression_result("unique", 5, 5, 0.9)],
            scalar_results=[],
        )
        score = self.scorer.compileScore(validation_results=results)
        recommendations = self.engine.recommendFromScore(score)
        dimensions = [r.dimension for r in recommendations["global_recommendations"]]
        self.assertIn("uniqueness", dimensions)

    def test_weak_column_produces_column_recommendation(self):
        schema = {"a": InferredColumn(type="String", confidence=0.4, comment="", total_count=10, valid_count=10)}
        score = self.scorer.compileScore(inferred_schema=schema)
        recommendations = self.engine.recommendFromScore(score)
        self.assertIn("a", recommendations["column_recommendations"])

    def test_good_score_produces_no_recommendations(self):
        results = ValidationResults(
            expression_results=[expression_result("not_null", 10, 0, 0.9)],
            scalar_results=[],
        )
        score = self.scorer.compileScore(validation_results=results)
        recommendations = self.engine.recommendFromScore(score)
        self.assertEqual(recommendations["global_recommendations"], [])
        self.assertEqual(recommendations["column_recommendations"], {})

    def test_invalid_input_raises(self):
        with self.assertRaises(RecommendationError):
            self.engine.recommendFromScore(None)


class TestCompileRecommendations(unittest.TestCase):
    def setUp(self):
        self.engine = recommendationEngine()
        self.scorer = scoringEngine()

    def test_requires_at_least_one_result(self):
        with self.assertRaises(RecommendationError):
            self.engine.compileRecommendations()

    def test_returns_recommendation_report(self):
        results = ValidationResults(
            expression_results=[expression_result("not_null", 8, 2, 0.9)],
            scalar_results=[],
        )
        report = self.engine.compileRecommendations(validation_results=results)
        self.assertIsInstance(report, recommendationReport)

    def test_validation_failures_are_global(self):
        results = ValidationResults(
            expression_results=[expression_result("not_null", 8, 2, 0.9)],
            scalar_results=[],
        )
        report = self.engine.compileRecommendations(validation_results=results)
        self.assertEqual(report.column_recommendations, {})
        self.assertEqual(len(report.global_recommendations), 1)

    def test_profile_and_inference_recommendations_split_by_column(self):
        df = pl.DataFrame({"a": ["x", "y", None, None], "b": ["1", "2", "3", "4"]})
        profile = profilingEngine().profileData(df)
        schema = {
            "a": InferredColumn(type="String", confidence=1.0, comment="", total_count=4, valid_count=4),
            "b": InferredColumn(type="Int64", confidence=1.0, comment="", total_count=4, valid_count=4),
        }
        report = self.engine.compileRecommendations(profile=profile, inferred_schema=schema)
        self.assertIn("a", report.column_recommendations)
        self.assertIn("b", report.column_recommendations)

    def test_failed_rules_from_score_when_validation_absent(self):
        results = ValidationResults(
            expression_results=[expression_result("not_null", 1, 9, 0.9)],
            scalar_results=[],
        )
        score = self.scorer.compileScore(validation_results=results)
        report = self.engine.compileRecommendations(score=score)
        messages = " ".join(r.message for r in report.global_recommendations)
        self.assertIn("not_null", messages)

    def test_no_duplicate_rule_recommendations_when_both_given(self):
        results = ValidationResults(
            expression_results=[expression_result("not_null", 8, 2, 0.9)],
            scalar_results=[],
        )
        score = self.scorer.compileScore(validation_results=results)
        report = self.engine.compileRecommendations(score=score, validation_results=results)
        rule_recs = [r for r in report.global_recommendations if "Rule 'not_null'" in r.message]
        self.assertEqual(len(rule_recs), 1)

    def test_recommendations_sorted_by_severity(self):
        df = pl.DataFrame({"a": ["x"] * 99 + [None], "b": [None] * 60 + ["y"] * 40})
        profile = profilingEngine().profileData(df)
        report = self.engine.compileRecommendations(profile=profile)
        for recs in report.column_recommendations.values():
            severities = [{"HIGH": 0, "MEDIUM": 1, "LOW": 2}[r.severity] for r in recs]
            self.assertEqual(severities, sorted(severities))

    def test_to_dict_is_serializable(self):
        results = ValidationResults(
            expression_results=[expression_result("not_null", 8, 2, 0.9)],
            scalar_results=[],
        )
        report = self.engine.compileRecommendations(validation_results=results)
        as_dict = report.toDict()
        self.assertIsInstance(as_dict, dict)
        self.assertIsInstance(as_dict["global_recommendations"][0], dict)
        self.assertEqual(as_dict["global_recommendations"][0]["severity"], "MEDIUM")

    def test_malformed_profile_raises(self):
        with self.assertRaises(RecommendationError):
            self.engine.compileRecommendations(profile={"bad": []})

    def test_full_pipeline(self):
        df = pl.DataFrame({
            "id": [1, 2, 3, 4],
            "email": ["a@b.com", "bad", None, "c@d.com"],
        })
        validator = polars_validator(df)
        validation = validator.validate(parseRules([
            {"rule_name": "not_null", "column_id": "email", "threshold": 0.9},
            {"rule_name": "unique", "column_id": "id", "threshold": 1.0},
        ]))
        profile = profilingEngine().profileData(df)
        score = self.scorer.compileScore(validation_results=validation, profile=profile)
        report = self.engine.compileRecommendations(
            score=score,
            validation_results=validation,
            profile=profile,
        )
        self.assertIsInstance(report, recommendationReport)
        self.assertIn("email", report.column_recommendations)
        # §2.1: the failed not_null rule is attributed to its column instead of
        # landing in the global section
        email_messages = " ".join(r.message for r in report.column_recommendations["email"])
        self.assertIn("not_null", email_messages)


class TestValidationRecommendationColumnAttribution(unittest.TestCase):
    """
    Guards §2.1: validation results now carry the rule's column, so failed-rule
    recommendations are attributed to that column instead of always being global.
    """

    def setUp(self):
        self.engine = recommendationEngine()

    def _failed_result(self, column_id=None):
        result = expression_result("not_null", 8, 2, 0.9, column_id=column_id)
        return ValidationResults(expression_results=[result], scalar_results=[])

    def test_recommendation_carries_the_rule_column(self):
        recommendations = self.engine.recommendFromValidation(self._failed_result("email"))
        self.assertEqual(recommendations[0].column, "email")

    def test_recommendation_message_names_the_column(self):
        recommendations = self.engine.recommendFromValidation(self._failed_result("email"))
        self.assertIn("'email'", recommendations[0].message)

    def test_rule_without_column_stays_global(self):
        recommendations = self.engine.recommendFromValidation(self._failed_result())
        self.assertIsNone(recommendations[0].column)

    def test_compile_routes_column_rules_to_column_sections(self):
        report = self.engine.compileRecommendations(validation_results=self._failed_result("email"))
        self.assertIn("email", report.column_recommendations)
        rule_messages = [r.message for r in report.column_recommendations["email"]]
        self.assertTrue(any("not_null" in m for m in rule_messages))

    def test_compile_keeps_table_level_rules_global(self):
        results = ValidationResults(
            expression_results=[],
            scalar_results=[ScalarOutcome(rule_name="column_order_check", result=False)],
        )
        report = self.engine.compileRecommendations(validation_results=results)
        self.assertEqual(report.column_recommendations, {})
        self.assertEqual(len(report.global_recommendations), 1)

    def test_failed_scalar_rule_with_column_is_attributed(self):
        results = ValidationResults(
            expression_results=[],
            scalar_results=[ScalarOutcome(rule_name="type_check", result=False, column_id="age")],
        )
        report = self.engine.compileRecommendations(validation_results=results)
        self.assertIn("age", report.column_recommendations)


if __name__ == "__main__":
    unittest.main()
