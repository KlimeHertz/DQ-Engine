import unittest

import polars as pl

from source.core.profiling_engine.profiling_engine import profilingEngine
from source.core.profiling_engine.types import ColumnProfile, DatasetProfile
from source.helpers.errors import ProfilingError


def stat_value(result: DatasetProfile, column: str, statistic: str):
    return result.columns[column].statistic(statistic)


class TestProfilingEngineInit(unittest.TestCase):
    def test_z_scores_initialized_as_empty_dict(self):
        engine = profilingEngine()
        self.assertIsInstance(engine.z_scores, dict)
        self.assertEqual(len(engine.z_scores), 0)

    def test_instances_have_independent_z_scores(self):
        engine1 = profilingEngine()
        engine2 = profilingEngine()
        engine1.z_scores["col"] = pl.Series([1.0, 2.0])
        self.assertNotIn("col", engine2.z_scores)


class TestZScore(unittest.TestCase):
    def setUp(self):
        self.engine = profilingEngine()

    def test_returns_series_for_valid_column(self):
        df = pl.DataFrame({"values": [1.0, 2.0, 3.0, 4.0, 5.0]})
        result = self.engine.z_score(df, "values")
        self.assertIsInstance(result, pl.Series)

    def test_returns_correct_length(self):
        df = pl.DataFrame({"values": [1.0, 2.0, 3.0, 4.0, 5.0]})
        result = self.engine.z_score(df, "values")
        self.assertEqual(len(result), 5)

    def test_mean_of_z_scores_is_approximately_zero(self):
        df = pl.DataFrame({"values": [1.0, 2.0, 3.0, 4.0, 5.0]})
        result = self.engine.z_score(df, "values")
        self.assertAlmostEqual(result.mean(), 0.0, places=10)

    def test_std_of_z_scores_is_approximately_one(self):
        df = pl.DataFrame({"values": [1.0, 2.0, 3.0, 4.0, 5.0]})
        result = self.engine.z_score(df, "values")
        self.assertAlmostEqual(result.std(), 1.0, places=10)

    def test_known_z_score_values(self):
        # mean=3, std=2 (sample)
        df = pl.DataFrame({"a": [1.0, 3.0, 5.0]})
        result = self.engine.z_score(df, "a")
        self.assertAlmostEqual(result[0], -1.0, places=10)
        self.assertAlmostEqual(result[1], 0.0, places=10)
        self.assertAlmostEqual(result[2], 1.0, places=10)

    def test_nonexistent_column_raises(self):
        df = pl.DataFrame({"values": [1.0, 2.0]})
        with self.assertRaises(ProfilingError):
            self.engine.z_score(df, "missing")

    def test_nonexistent_column_error_code(self):
        df = pl.DataFrame({"values": [1.0, 2.0]})
        with self.assertRaises(ProfilingError) as cm:
            self.engine.z_score(df, "missing")
        self.assertEqual(cm.exception.error_code, "E030")

    def test_constant_column_returns_zero_z_scores(self):
        # A constant column has std=0 (no spread), so every z-score is 0 and there
        # are no outliers — the engine guards against the 0/0 = NaN division.
        df = pl.DataFrame({"constant": [5.0, 5.0, 5.0]})
        result = self.engine.z_score(df, "constant")
        self.assertIsInstance(result, pl.Series)
        self.assertEqual(result.to_list(), [0.0, 0.0, 0.0])
        self.assertEqual(int((result.abs() > 3).sum()), 0)

    def test_integer_column_works(self):
        df = pl.DataFrame({"ints": [10, 20, 30]})
        result = self.engine.z_score(df, "ints")
        self.assertIsInstance(result, pl.Series)

    def test_uses_specified_column_in_multicolumn_df(self):
        # Linearly scaled columns share the same z-score shape
        df = pl.DataFrame({
            "a": [1.0, 2.0, 3.0],
            "b": [100.0, 200.0, 300.0],
        })
        result_a = self.engine.z_score(df, "a")
        result_b = self.engine.z_score(df, "b")
        for i in range(3):
            self.assertAlmostEqual(result_a[i], result_b[i], places=10)

    def test_does_not_modify_z_scores_dict(self):
        df = pl.DataFrame({"values": [1.0, 2.0, 3.0]})
        self.engine.z_score(df, "values")
        self.assertEqual(self.engine.z_scores, {})


class TestOutliersCount(unittest.TestCase):
    def setUp(self):
        self.engine = profilingEngine()
        # 15 tightly clustered points + 1 extreme outlier — z(1000) ≈ 3.75
        self.df = pl.DataFrame({"values": [1.0] * 15 + [1000.0]})
        self.engine.z_scores["values"] = self.engine.z_score(self.df, "values")

    def test_returns_int_for_valid_column(self):
        result = self.engine.outliersCount(self.df, "values")
        self.assertIsInstance(result, int)

    def test_detects_single_outlier(self):
        result = self.engine.outliersCount(self.df, "values")
        self.assertEqual(result, 1)

    def test_no_outliers_returns_zero(self):
        engine = profilingEngine()
        df = pl.DataFrame({"values": [1.0, 2.0, 3.0, 4.0, 5.0]})
        engine.z_scores["values"] = engine.z_score(df, "values")
        self.assertEqual(engine.outliersCount(df, "values"), 0)

    def test_custom_threshold_lowers_outlier_bar(self):
        engine = profilingEngine()
        df = pl.DataFrame({"values": [1.0, 2.0, 3.0, 4.0, 5.0]})
        engine.z_scores["values"] = engine.z_score(df, "values")
        count_tight = engine.outliersCount(df, "values", threshold=1.0)
        count_default = engine.outliersCount(df, "values", threshold=3.0)
        self.assertGreaterEqual(count_tight, count_default)

    def test_default_threshold_matches_explicit_3(self):
        result_default = self.engine.outliersCount(self.df, "values")
        result_explicit = self.engine.outliersCount(self.df, "values", threshold=3.0)
        self.assertEqual(result_default, result_explicit)

    def test_nonexistent_column_raises(self):
        with self.assertRaises(ProfilingError):
            self.engine.outliersCount(self.df, "nonexistent")

    def test_nonexistent_column_error_code(self):
        with self.assertRaises(ProfilingError) as cm:
            self.engine.outliersCount(self.df, "nonexistent")
        self.assertEqual(cm.exception.error_code, "E030")

    def test_unprofiled_column_raises(self):
        engine = profilingEngine()
        df = pl.DataFrame({"values": [1.0, 2.0, 3.0]})
        with self.assertRaises(ProfilingError):
            engine.outliersCount(df, "values")

    def test_unprofiled_column_error_code(self):
        engine = profilingEngine()
        df = pl.DataFrame({"values": [1.0, 2.0, 3.0]})
        with self.assertRaises(ProfilingError) as cm:
            engine.outliersCount(df, "values")
        self.assertEqual(cm.exception.error_code, "E030")


class TestProfileData(unittest.TestCase):
    def setUp(self):
        self.engine = profilingEngine()

    def test_returns_dataset_profile(self):
        df = pl.DataFrame({"x": [1.0, 2.0, 3.0]})
        result = self.engine.profileData(df)
        self.assertIsInstance(result, DatasetProfile)
        self.assertIsInstance(result.columns["x"], ColumnProfile)

    def test_one_column_profile_per_column(self):
        df = pl.DataFrame({"a": [1.0], "b": ["x"]})
        result = self.engine.profileData(df)
        self.assertEqual(list(result.columns), ["a", "b"])

    def test_row_count_matches_data(self):
        df = pl.DataFrame({"x": [1.0, 2.0, 3.0]})
        result = self.engine.profileData(df)
        self.assertEqual(result.row_count, 3)

    def test_column_profile_carries_name_and_dtype(self):
        df = pl.DataFrame({"x": [1.0, 2.0, 3.0]})
        result = self.engine.profileData(df)
        self.assertEqual(result.columns["x"].name, "x")
        self.assertEqual(result.columns["x"].dtype, "Float64")

    def test_describe_statistics_are_carried_over(self):
        df = pl.DataFrame({"x": [1.0, 2.0, 3.0]})
        col = self.engine.profileData(df).columns["x"]
        self.assertEqual(float(col.count), 3.0)
        self.assertEqual(float(col.mean), 2.0)
        self.assertEqual(float(col.min), 1.0)
        self.assertEqual(float(col.max), 3.0)
        self.assertEqual(float(col.median), 2.0)

    def test_misleading_unique_count_name_is_gone(self):
        # §2.2: the row-level statistic used to be named "unique_count", which
        # read as a per-column figure next to "distinct_count"; it is now the
        # dataset-level DatasetProfile.unique_row_count
        df = pl.DataFrame({"x": [1.0, 2.0, 3.0]})
        result = self.engine.profileData(df)
        self.assertFalse(hasattr(result.columns["x"], "unique_count"))
        self.assertFalse(hasattr(result.columns["x"], "unique_row_count"))
        self.assertTrue(hasattr(result, "unique_row_count"))

    def test_outlier_count_value_present_for_float_column(self):
        df = pl.DataFrame({"x": [1.0, 2.0, 3.0]})
        result = self.engine.profileData(df)
        self.assertIsNotNone(stat_value(result, "x", "outlier_count"))

    def test_outlier_count_value_present_for_int_column(self):
        df = pl.DataFrame({"x": [1, 2, 3]})
        result = self.engine.profileData(df)
        self.assertIsNotNone(stat_value(result, "x", "outlier_count"))

    def test_outlier_count_value_none_for_string_column(self):
        df = pl.DataFrame({"name": ["a", "b", "c"]})
        result = self.engine.profileData(df)
        self.assertIsNone(stat_value(result, "name", "outlier_count"))

    def test_z_scores_cache_untouched_by_profiling(self):
        # profileData computes outliers inside its single lazy pass; the
        # z_scores cache belongs to the explicit z_score() API only
        df = pl.DataFrame({"x": [1.0, 2.0, 3.0]})
        self.engine.profileData(df)
        self.assertEqual(self.engine.z_scores, {})

    def test_z_scores_not_populated_for_string_column(self):
        df = pl.DataFrame({"name": ["a", "b", "c"]})
        self.engine.profileData(df)
        self.assertNotIn("name", self.engine.z_scores)

    def test_null_percentage_correct(self):
        df = pl.DataFrame({"x": [1.0, None, None, 4.0]})
        result = self.engine.profileData(df)
        self.assertAlmostEqual(stat_value(result, "x", "null_percentage"), 50.0)

    def test_null_percentage_zero_when_no_nulls(self):
        df = pl.DataFrame({"x": [1.0, 2.0, 3.0]})
        result = self.engine.profileData(df)
        self.assertAlmostEqual(stat_value(result, "x", "null_percentage"), 0.0)

    def test_null_percentage_present_for_every_column(self):
        df = pl.DataFrame({"a": [1.0, 2.0], "b": [3.0, 4.0]})
        result = self.engine.profileData(df)
        self.assertIsNotNone(stat_value(result, "a", "null_percentage"))
        self.assertIsNotNone(stat_value(result, "b", "null_percentage"))

    def test_distinct_count_correct(self):
        df = pl.DataFrame({"x": [1.0, 1.0, 2.0, 3.0]})
        result = self.engine.profileData(df)
        self.assertEqual(stat_value(result, "x", "distinct_count"), 3)

    def test_distinct_count_present_for_every_column(self):
        df = pl.DataFrame({"a": [1.0, 2.0], "b": [3.0, 4.0]})
        result = self.engine.profileData(df)
        self.assertIsNotNone(stat_value(result, "a", "distinct_count"))
        self.assertIsNotNone(stat_value(result, "b", "distinct_count"))

    def test_unique_row_count_is_float(self):
        df = pl.DataFrame({"x": [1.0, 2.0, 3.0]})
        result = self.engine.profileData(df)
        self.assertIsInstance(result.unique_row_count, float)

    def test_unique_row_count_all_unique_rows(self):
        df = pl.DataFrame({"x": [1.0, 2.0, 3.0]})
        result = self.engine.profileData(df)
        self.assertEqual(result.unique_row_count, 3)

    def test_unique_row_count_with_duplicate_rows(self):
        df = pl.DataFrame({"x": [1.0, 1.0, 3.0]})
        result = self.engine.profileData(df)
        # Only the row with x=3 is unique; the two x=1 rows are duplicates
        self.assertEqual(result.unique_row_count, 1)

    def test_unique_row_count_considers_all_columns(self):
        # rows duplicated in one column are still unique as whole rows
        df = pl.DataFrame({"a": [1.0, 1.0, 3.0], "b": [4.0, 5.0, 6.0]})
        result = self.engine.profileData(df)
        self.assertEqual(result.unique_row_count, 3)

    def test_outlier_count_detects_outlier(self):
        # 15 tightly clustered points + 1 extreme outlier — z(1000) ≈ 3.75
        df = pl.DataFrame({"x": [1.0] * 15 + [1000.0]})
        result = self.engine.profileData(df)
        self.assertEqual(stat_value(result, "x", "outlier_count"), 1)

    def test_outlier_count_is_float(self):
        df = pl.DataFrame({"x": [1.0, 2.0, 3.0]})
        result = self.engine.profileData(df)
        self.assertIsInstance(stat_value(result, "x", "outlier_count"), float)

    def test_empty_dataframe_raises(self):
        df = pl.DataFrame({"x": pl.Series([], dtype=pl.Float64)})
        with self.assertRaises(ProfilingError):
            self.engine.profileData(df)

    def test_empty_dataframe_error_code(self):
        df = pl.DataFrame({"x": pl.Series([], dtype=pl.Float64)})
        with self.assertRaises(ProfilingError) as cm:
            self.engine.profileData(df)
        self.assertEqual(cm.exception.error_code, "E030")

    def test_invalid_input_type_raises(self):
        with self.assertRaises(ProfilingError):
            self.engine.profileData("not a dataframe")

    def test_invalid_input_error_code(self):
        with self.assertRaises(ProfilingError) as cm:
            self.engine.profileData(42)
        self.assertEqual(cm.exception.error_code, "E030")

    def test_mixed_columns_only_numeric_get_outlier_value(self):
        df = pl.DataFrame({
            "num": [1.0, 2.0, 3.0],
            "cat": ["a", "b", "c"],
        })
        result = self.engine.profileData(df)
        self.assertIsNotNone(stat_value(result, "num", "outlier_count"))
        self.assertIsNone(stat_value(result, "cat", "outlier_count"))

    def test_profiling_accepts_a_lazyframe(self):
        # the pipeline hands profileData a LazyFrame; results must match the
        # eager path exactly
        df = pl.DataFrame({"a": [1.0, 2.0, None], "b": ["x", "y", "y"]})
        eager = self.engine.profileData(df)
        lazy = profilingEngine().profileData(df.lazy())
        self.assertEqual(eager, lazy)


if __name__ == "__main__":
    unittest.main()
