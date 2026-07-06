import os
import tempfile
import unittest

import polars as pl

from source.core.profiling_engine.profiling_engine import profilingEngine
from source.helpers.errors import ReportGenerationError
from source.reporting.profiling_report_engine import profilingReportEngine


def sample_dataframe():
    return pl.DataFrame({
        "id": [1, 2, 3, 4, None],
        "email": ["a@b.com", "c@d.com", "not-an-email", "e@f.com", "g@h.com"],
        "amount": [10.0, 12.5, 11.0, 9.5, 1000.0],
    })


def sample_profile():
    return profilingEngine().profileData(sample_dataframe())


class TestGenerateReport(unittest.TestCase):
    def setUp(self):
        self.engine = profilingReportEngine()
        self.profile = sample_profile()

    def test_requires_a_profile(self):
        with self.assertRaises(ReportGenerationError):
            self.engine.generateReport({})

    def test_rejects_profile_without_statistics(self):
        with self.assertRaises(ReportGenerationError):
            self.engine.generateReport({"id": [1.0]})

    def test_rejects_profile_without_columns(self):
        with self.assertRaises(ReportGenerationError):
            self.engine.generateReport({"statistic": ["count"]})

    def test_returns_standalone_html_document(self):
        report = self.engine.generateReport(self.profile)
        self.assertIsInstance(report, str)
        self.assertIn("<!DOCTYPE html>", report)
        self.assertIn("<style>", report)
        self.assertIn("Data Profiling Report", report)

    def test_report_contains_overview_section(self):
        report = self.engine.generateReport(self.profile)
        self.assertIn("Overview", report)
        self.assertIn("Completeness", report)
        self.assertIn("Rows", report)
        self.assertIn("Duplicate rows", report)

    def test_report_contains_completeness_and_statistics_sections(self):
        report = self.engine.generateReport(self.profile)
        self.assertIn("Column completeness", report)
        self.assertIn("Profiling statistics", report)
        for col in ("id", "email", "amount"):
            self.assertIn(col, report)

    def test_report_contains_describe_statistics(self):
        report = self.engine.generateReport(self.profile)
        for label in ("Non-null", "Null %", "Distinct", "Mean", "Std dev", "Median", "Outliers"):
            self.assertIn(label, report)

    def test_dataset_name_shown_in_header(self):
        report = self.engine.generateReport(self.profile, dataset_name="orders.csv")
        self.assertIn("orders.csv", report)

    def test_custom_title(self):
        engine = profilingReportEngine(title="Orders Profile")
        report = engine.generateReport(self.profile)
        self.assertIn("<title>Orders Profile</title>", report)

    def test_html_is_escaped(self):
        df = pl.DataFrame({"<script>col</script>": [1, 2, 3]})
        profile = profilingEngine().profileData(df)
        report = self.engine.generateReport(profile)
        self.assertNotIn("<script>col</script>", report)
        self.assertIn("&lt;script&gt;col&lt;/script&gt;", report)

    def test_string_only_dataframe(self):
        df = pl.DataFrame({"name": ["a", "b", None, "d"]})
        profile = profilingEngine().profileData(df)
        report = self.engine.generateReport(profile)
        self.assertIn("name", report)
        self.assertIn("Profiling statistics", report)


class TestSaveReport(unittest.TestCase):
    def setUp(self):
        self.engine = profilingReportEngine()
        self.profile = sample_profile()

    def test_writes_report_to_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "reports", "profile.html")
            written = self.engine.saveReport(path, self.profile)
            self.assertTrue(os.path.isfile(written))
            with open(written, encoding="utf-8") as f:
                content = f.read()
            self.assertIn("<!DOCTYPE html>", content)
            self.assertIn("Profiling statistics", content)

    def test_save_requires_a_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ReportGenerationError):
                self.engine.saveReport(os.path.join(tmp, "profile.html"), {})


if __name__ == "__main__":
    unittest.main()
