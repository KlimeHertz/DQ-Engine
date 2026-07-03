import unittest
import polars as pl
from source.core.recommendation_engine.recommendation_engine import recommendationEngine
from source.core.recommendation_engine.types import recommendation, recommendationReport
from source.core.scoring_engine.scoring_engine import scoringEngine
from source.core.profiling_engine.profiling_engine import profilingEngine
from source.core.validation_engine.backends.polars_validator import polars_validator
from source.helpers.errors import errors


def expression_result(rule_name, valid_count, invalid_count, threshold):
    total = valid_count + invalid_count
    valid_rate = valid_count / total if total else 0.0
    return {
        "rule_name": rule_name,
        "valid_count": valid_count,
        "invalid_count": invalid_count,
        "valid_rate": valid_rate,
        "threshold": threshold,
        "is_valid": valid_rate >= threshold,
    }


class TestRecommendFromValidation(unittest.TestCase):
    def setUp(self):
        self.engine = recommendationEngine()

    def test_passing_rules_produce_no_recommendations(self):
        results = {
            "expression_results": [expression_result("not_null", 10, 0, 0.9)],
            "scalar_results": [{"rule_name": "type_check", "result": True}],
        }
        self.assertEqual(self.engine.recommendFromValidation(results), [])

    def test_failed_expression_rule_produces_recommendation(self):
        results = {
            "expression_results": [expression_result("not_null", 8, 2, 0.9)],
            "scalar_results": [],
        }
        recommendations = self.engine.recommendFromValidation(results)
        self.assertEqual(len(recommendations), 1)
        self.assertIn("not_null", recommendations[0].message)
        self.assertIsNone(recommendations[0].column)

    def test_severity_high_when_valid_rate_below_half(self):
        results = {
            "expression_results": [
                expression_result("regex", 2, 8, 0.9),
                expression_result("range", 8, 2, 0.9),
            ],
            "scalar_results": [],
        }
        recommendations = self.engine.recommendFromValidation(results)
        severities = {r.message.split("'")[1]: r.severity for r in recommendations}
        self.assertEqual(severities["regex"], "HIGH")
        self.assertEqual(severities["range"], "MEDIUM")

    def test_failed_scalar_rule_is_high_severity(self):
        results = {
            "expression_results": [],
            "scalar_results": [{"rule_name": "schema_required_cols", "result": False}],
        }
        recommendations = self.engine.recommendFromValidation(results)
        self.assertEqual(recommendations[0].severity, "HIGH")
        self.assertEqual(recommendations[0].dimension, "schema")

    def test_propagates_errors_input(self):
        err = errors("E035", "upstream failure")
        self.assertIs(self.engine.recommendFromValidation(err), err)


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

    def test_propagates_errors_input(self):
        err = errors("E030", "profiling failed")
        self.assertIs(self.engine.recommendFromProfile(err), err)

    def test_malformed_profile_returns_errors(self):
        self.assertIsInstance(self.engine.recommendFromProfile({"bad": []}), errors)


class TestRecommendFromInference(unittest.TestCase):
    def setUp(self):
        self.engine = recommendationEngine()

    def test_low_confidence_column_flagged(self):
        schema = {"a": {"type": "Int64", "confidence": 0.6, "comment": "", "total_count": 10, "valid_count": 10}}
        recommendations = self.engine.recommendFromInference(schema)
        self.assertIn("mixed content", recommendations["a"][0].message)
        self.assertEqual(recommendations["a"][0].severity, "HIGH")

    def test_castable_column_suggests_type_castable_rule(self):
        schema = {"a": {"type": "Int64", "confidence": 1.0, "comment": "", "total_count": 10, "valid_count": 10}}
        recommendations = self.engine.recommendFromInference(schema)
        rec = recommendations["a"][0]
        self.assertEqual(rec.suggested_rule["rule_name"], "type_castable")
        self.assertEqual(rec.suggested_rule["data_type"], "Int64")

    def test_confident_string_column_produces_no_type_recommendation(self):
        schema = {"a": {"type": "String", "confidence": 1.0, "comment": "", "total_count": 10, "valid_count": 10}}
        self.assertEqual(self.engine.recommendFromInference(schema), {})

    def test_null_like_placeholders_flagged(self):
        schema = {"a": {"type": "String", "confidence": 1.0, "comment": "", "total_count": 10, "valid_count": 7}}
        recommendations = self.engine.recommendFromInference(schema)
        self.assertIn("null-like placeholder", recommendations["a"][0].message)

    def test_semantic_type_suggests_regex_rule(self):
        schema = {"a": {"type": "String", "confidence": 1.0, "comment": "", "total_count": 10, "valid_count": 10, "semantic_type": "EMAIL"}}
        recommendations = self.engine.recommendFromInference(schema)
        rec = recommendations["a"][0]
        self.assertIn("EMAIL", rec.message)
        self.assertEqual(rec.suggested_rule["rule_name"], "regex")

    def test_propagates_errors_input(self):
        err = errors("E031", "inference failed")
        self.assertIs(self.engine.recommendFromInference(err), err)


class TestRecommendFromScore(unittest.TestCase):
    def setUp(self):
        self.engine = recommendationEngine()
        self.scorer = scoringEngine()

    def test_poor_grade_produces_global_recommendation(self):
        results = {
            "expression_results": [expression_result("not_null", 1, 9, 0.9)],
            "scalar_results": [],
        }
        score = self.scorer.compileScore(validation_results=results)
        recommendations = self.engine.recommendFromScore(score)
        messages = " ".join(r.message for r in recommendations["global_recommendations"])
        self.assertIn("Overall data quality is poor", messages)

    def test_weak_dimension_produces_global_recommendation(self):
        results = {
            "expression_results": [expression_result("unique", 5, 5, 0.9)],
            "scalar_results": [],
        }
        score = self.scorer.compileScore(validation_results=results)
        recommendations = self.engine.recommendFromScore(score)
        dimensions = [r.dimension for r in recommendations["global_recommendations"]]
        self.assertIn("uniqueness", dimensions)

    def test_weak_column_produces_column_recommendation(self):
        schema = {"a": {"type": "String", "confidence": 0.4, "comment": "", "total_count": 10, "valid_count": 10}}
        score = self.scorer.compileScore(inferred_schema=schema)
        recommendations = self.engine.recommendFromScore(score)
        self.assertIn("a", recommendations["column_recommendations"])

    def test_good_score_produces_no_recommendations(self):
        results = {
            "expression_results": [expression_result("not_null", 10, 0, 0.9)],
            "scalar_results": [],
        }
        score = self.scorer.compileScore(validation_results=results)
        recommendations = self.engine.recommendFromScore(score)
        self.assertEqual(recommendations["global_recommendations"], [])
        self.assertEqual(recommendations["column_recommendations"], {})

    def test_propagates_errors_input(self):
        err = errors("E032", "scoring failed")
        self.assertIs(self.engine.recommendFromScore(err), err)


class TestCompileRecommendations(unittest.TestCase):
    def setUp(self):
        self.engine = recommendationEngine()
        self.scorer = scoringEngine()

    def test_requires_at_least_one_result(self):
        self.assertIsInstance(self.engine.compileRecommendations(), errors)

    def test_returns_recommendation_report(self):
        results = {
            "expression_results": [expression_result("not_null", 8, 2, 0.9)],
            "scalar_results": [],
        }
        report = self.engine.compileRecommendations(validation_results=results)
        self.assertIsInstance(report, recommendationReport)

    def test_validation_failures_are_global(self):
        results = {
            "expression_results": [expression_result("not_null", 8, 2, 0.9)],
            "scalar_results": [],
        }
        report = self.engine.compileRecommendations(validation_results=results)
        self.assertEqual(report.column_recommendations, {})
        self.assertEqual(len(report.global_recommendations), 1)

    def test_profile_and_inference_recommendations_split_by_column(self):
        df = pl.DataFrame({"a": ["x", "y", None, None], "b": ["1", "2", "3", "4"]})
        profile = profilingEngine().profileData(df)
        schema = {
            "a": {"type": "String", "confidence": 1.0, "comment": "", "total_count": 4, "valid_count": 4},
            "b": {"type": "Int64", "confidence": 1.0, "comment": "", "total_count": 4, "valid_count": 4},
        }
        report = self.engine.compileRecommendations(profile=profile, inferred_schema=schema)
        self.assertIn("a", report.column_recommendations)
        self.assertIn("b", report.column_recommendations)

    def test_failed_rules_from_score_when_validation_absent(self):
        results = {
            "expression_results": [expression_result("not_null", 1, 9, 0.9)],
            "scalar_results": [],
        }
        score = self.scorer.compileScore(validation_results=results)
        report = self.engine.compileRecommendations(score=score)
        messages = " ".join(r.message for r in report.global_recommendations)
        self.assertIn("not_null", messages)

    def test_no_duplicate_rule_recommendations_when_both_given(self):
        results = {
            "expression_results": [expression_result("not_null", 8, 2, 0.9)],
            "scalar_results": [],
        }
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
        results = {
            "expression_results": [expression_result("not_null", 8, 2, 0.9)],
            "scalar_results": [],
        }
        report = self.engine.compileRecommendations(validation_results=results)
        as_dict = report.toDict()
        self.assertIsInstance(as_dict, dict)
        self.assertIsInstance(as_dict["global_recommendations"][0], dict)
        self.assertEqual(as_dict["global_recommendations"][0]["severity"], "MEDIUM")

    def test_propagates_engine_errors(self):
        err = errors("E030", "profiling failed upstream")
        self.assertIs(self.engine.compileRecommendations(profile=err), err)

    def test_full_pipeline(self):
        df = pl.DataFrame({
            "id": [1, 2, 3, 4],
            "email": ["a@b.com", "bad", None, "c@d.com"],
        })
        validator = polars_validator(df)
        validation = validator.validate([
            {"rule_name": "not_null", "column_id": "email", "threshold": 0.9},
            {"rule_name": "unique", "column_id": "id", "threshold": 1.0},
        ])
        profile = profilingEngine().profileData(df)
        score = self.scorer.compileScore(validation_results=validation, profile=profile)
        report = self.engine.compileRecommendations(
            score=score,
            validation_results=validation,
            profile=profile,
        )
        self.assertIsInstance(report, recommendationReport)
        self.assertIn("email", report.column_recommendations)
        self.assertGreater(len(report.global_recommendations), 0)


if __name__ == "__main__":
    unittest.main()
