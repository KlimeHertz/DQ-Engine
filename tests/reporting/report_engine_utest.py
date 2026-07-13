import os
import tempfile
import unittest

import polars as pl

from source.core.inference_engine.inference_engine import InferenceEngine
from source.core.profiling_engine.profiling_engine import profilingEngine
from source.core.recommendation_engine.recommendation_engine import recommendationEngine
from source.core.scoring_engine.scoring_engine import scoringEngine
from source.core.validation_engine.backends.polars_validator import polars_validator
from source.core.validation_engine.rules import parseRules
from source.helpers.errors import ReportGenerationError
from source.reporting.report_engine import reportEngine


def sample_dataframe():
    return pl.DataFrame({
        "id": [1, 2, 3, 4, None],
        "email": ["a@b.com", "c@d.com", "not-an-email", "e@f.com", "g@h.com"],
        "amount": [10.0, 12.5, 11.0, 9.5, 1000.0],
    })


def compiled_results():
    df = sample_dataframe()
    profile = profilingEngine().profileData(df)
    inferred = InferenceEngine(df).inferSchema(df)
    validation = polars_validator(df).validate(parseRules([
        {"rule_name": "not_null", "column_id": "id", "threshold": 0.9},
        {"rule_name": "unique", "column_id": "id", "threshold": 0.9},
    ]))
    score = scoringEngine().compileScore(
        validation_results=validation,
        profile=profile,
        inferred_schema=inferred,
    )
    recommendations = recommendationEngine().compileRecommendations(
        score=score,
        profile=profile,
        inferred_schema=inferred,
    )
    return score, recommendations, profile, inferred


class TestGenerateReport(unittest.TestCase):
    def setUp(self):
        self.engine = reportEngine()
        self.score, self.recommendations, self.profile, self.inferred = compiled_results()

    def test_requires_at_least_one_result(self):
        with self.assertRaises(ReportGenerationError):
            self.engine.generateReport()

    def test_returns_standalone_html_document(self):
        report = self.engine.generateReport(score=self.score)
        self.assertIsInstance(report, str)
        self.assertIn("<!DOCTYPE html>", report)
        self.assertIn("<style>", report)
        self.assertIn("Data Quality Report", report)

    def test_report_contains_overall_score_and_grade(self):
        report = self.engine.generateReport(score=self.score)
        self.assertIn("Overall score", report)
        self.assertIn(self.score.grade, report)

    def test_report_contains_dimension_and_rule_sections(self):
        report = self.engine.generateReport(score=self.score)
        self.assertIn("Quality dimensions", report)
        self.assertIn("Rule results", report)
        self.assertIn("not_null", report)
        self.assertIn("unique", report)

    def test_report_contains_profile_section(self):
        report = self.engine.generateReport(profile=self.profile)
        self.assertIn("Profiling statistics", report)
        for col in ("id", "email", "amount"):
            self.assertIn(col, report)

    def test_report_contains_column_section_from_inference_only(self):
        report = self.engine.generateReport(inferred_schema=self.inferred)
        self.assertIn("Column quality", report)
        self.assertIn("Int64", report)

    def test_report_contains_recommendations(self):
        report = self.engine.generateReport(recommendations=self.recommendations)
        self.assertIn("Recommendations", report)
        for rec in self.recommendations.global_recommendations:
            self.assertIn(rec.severity.capitalize(), report)

    def test_dataset_name_shown_in_header(self):
        report = self.engine.generateReport(score=self.score, dataset_name="orders.csv")
        self.assertIn("orders.csv", report)

    def test_custom_title(self):
        engine = reportEngine(title="Orders Audit")
        report = engine.generateReport(score=self.score)
        self.assertIn("<title>Orders Audit</title>", report)

    def test_html_is_escaped(self):
        df = pl.DataFrame({"<script>col</script>": [1, 2, 3]})
        profile = profilingEngine().profileData(df)
        report = self.engine.generateReport(profile=profile)
        self.assertNotIn("<script>col</script>", report)
        self.assertIn("&lt;script&gt;col&lt;/script&gt;", report)

    def test_full_pipeline_report(self):
        report = self.engine.generateReport(
            score=self.score,
            recommendations=self.recommendations,
            profile=self.profile,
            inferred_schema=self.inferred,
            dataset_name="sample",
        )
        for section in ("Overview", "Quality dimensions", "Rule results",
                        "Column quality", "Profiling statistics", "Recommendations"):
            self.assertIn(section, report)


class TestSaveReport(unittest.TestCase):
    def setUp(self):
        self.engine = reportEngine()
        self.score, _, _, _ = compiled_results()

    def test_writes_report_to_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "report.html")
            result = self.engine.saveReport(path, score=self.score)
            self.assertEqual(result, os.path.abspath(path))
            with open(path, encoding="utf-8") as f:
                content = f.read()
            self.assertIn("<!DOCTYPE html>", content)
            self.assertIn("Overall score", content)

    def test_creates_missing_directories(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "nested", "dir", "report.html")
            result = self.engine.saveReport(path, score=self.score)
            self.assertTrue(os.path.isfile(path))
            self.assertEqual(result, os.path.abspath(path))

    def test_requires_at_least_one_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "report.html")
            with self.assertRaises(ReportGenerationError):
                self.engine.saveReport(path)
            self.assertFalse(os.path.exists(path))


class TestRuleSectionSeverity(unittest.TestCase):
    """Configured severities show as chips and order failed rules first,
    most severe first."""

    def test_severity_chip_and_header_present(self):
        df = pl.DataFrame({"id": [1, 2, None]})
        validation = polars_validator(df).validate(parseRules([
            {"rule_name": "not_null", "column_id": "id", "threshold": 0.9,
             "severity": "critical"},
        ]))
        score = scoringEngine().compileScore(validation_results=validation)
        html = reportEngine().generateReport(score=score)
        self.assertIn("Severity", html)
        self.assertIn("critical", html)

    def test_failed_critical_ordered_before_failed_low(self):
        df = pl.DataFrame({"id": [1, 2, None], "email": [None, None, None]})
        validation = polars_validator(df).validate(parseRules([
            {"rule_name": "not_null", "column_id": "id", "threshold": 1.0,
             "severity": "low"},
            {"rule_name": "not_null", "column_id": "email", "threshold": 1.0,
             "severity": "critical"},
        ]))
        score = scoringEngine().compileScore(validation_results=validation)
        html = reportEngine().generateReport(score=score)
        self.assertLess(html.find("email"), html.find(">id<"))


class TestRuleSectionColumnAttribution(unittest.TestCase):
    """
    Guards §2.1: the rule results table shows which column each rule was
    evaluated on, so two rules of the same type are distinguishable.
    """

    def test_rule_table_has_a_column_header_and_the_column_name(self):
        df = pl.DataFrame({"id": [1, 2, None], "email": ["a@b.c", "d@e.f", None]})
        validation = polars_validator(df).validate(parseRules([
            {"rule_name": "not_null", "column_id": "id", "threshold": 0.9},
            {"rule_name": "not_null", "column_id": "email", "threshold": 0.9},
        ]))
        score = scoringEngine().compileScore(validation_results=validation)
        report = reportEngine().generateReport(score=score)
        self.assertIn("<th>Column</th>", report)
        self.assertIn("id", report)
        self.assertIn("email", report)


if __name__ == "__main__":
    unittest.main()
