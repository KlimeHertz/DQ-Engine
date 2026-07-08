import unittest
from unittest.mock import patch

import polars as pl
from source.core.inference_engine.inference_engine import InferenceEngine, inferedColumnType
from source.core.profiling_engine import profilingEngine
from source.helpers.errors import DQEngineError, InferenceError


def _engine(data: pl.DataFrame = None) -> InferenceEngine:
    if data is None:
        data = pl.DataFrame({"x": [1, 2, 3]})
    return InferenceEngine(data=data)


class TestInferenceEngineInit(unittest.TestCase):
    def test_stores_data(self):
        df = pl.DataFrame({"a": [1, 2, 3]})
        engine = InferenceEngine(data=df)
        self.assertEqual(engine.data.shape, df.shape)

    def test_default_threshold_is_0_9(self):
        engine = _engine()
        self.assertAlmostEqual(engine.threshold, 0.9)

    def test_custom_threshold_stored(self):
        df = pl.DataFrame({"a": [1, 2, 3]})
        engine = InferenceEngine(data=df, threshold=0.75)
        self.assertAlmostEqual(engine.threshold, 0.75)

    def test_null_strings_include_empty_string(self):
        engine = _engine()
        self.assertIn("", engine.nullString)

    def test_null_strings_include_null_keyword(self):
        engine = _engine()
        self.assertIn("null", engine.nullString)

    def test_samples_created_on_init(self):
        engine = _engine()
        self.assertIsInstance(engine.samples, pl.DataFrame)

    def test_large_data_is_sampled_to_1000(self):
        df = pl.DataFrame({"a": list(range(5000))})
        engine = InferenceEngine(data=df)
        self.assertLessEqual(engine.samples.height, 1000)

    def test_small_data_not_sampled(self):
        df = pl.DataFrame({"a": list(range(50))})
        engine = InferenceEngine(data=df)
        self.assertEqual(engine.samples.height, 50)

    def test_string_is_last_candidate(self):
        engine = _engine()
        self.assertEqual(engine.inferanceCandidates[-1], pl.String)

    def test_int64_is_first_candidate(self):
        engine = _engine()
        self.assertEqual(engine.inferanceCandidates[0], pl.Int64)


class TestInferColumn(unittest.TestCase):
    def setUp(self):
        self.engine = _engine()

    def _infer(self, df: pl.DataFrame, col: str) -> inferedColumnType:
        result = self.engine._InferenceEngine__inferColumn(df, col)
        self.assertIsInstance(result, inferedColumnType)
        return result

    def test_returns_named_tuple_for_valid_column(self):
        df = pl.DataFrame({"a": [1, 2, 3]})
        result = self.engine._InferenceEngine__inferColumn(df, "a")
        self.assertIsInstance(result, inferedColumnType)

    def test_missing_column_raises(self):
        df = pl.DataFrame({"a": [1, 2, 3]})
        with self.assertRaises(InferenceError):
            self.engine._InferenceEngine__inferColumn(df, "missing")

    def test_missing_column_error_code(self):
        df = pl.DataFrame({"a": [1, 2, 3]})
        with self.assertRaises(InferenceError) as cm:
            self.engine._InferenceEngine__inferColumn(df, "missing")
        self.assertEqual(cm.exception.error_code, "E031")

    def test_integer_column_inferred_as_int64(self):
        df = pl.DataFrame({"a": [1, 2, 3, 4, 5]})
        result = self._infer(df, "a")
        self.assertEqual(result.type, pl.Int64)

    def test_float_column_inferred_as_float64(self):
        df = pl.DataFrame({"a": [1.1, 2.2, 3.3]})
        result = self._infer(df, "a")
        self.assertEqual(result.type, pl.Float64)

    def test_string_int_column_inferred_as_int64(self):
        df = pl.DataFrame({"a": ["1", "2", "3", "4", "5"]})
        result = self._infer(df, "a")
        self.assertEqual(result.type, pl.Int64)

    def test_string_float_column_inferred_as_float64(self):
        df = pl.DataFrame({"a": ["1.1", "2.2", "3.3"]})
        result = self._infer(df, "a")
        self.assertEqual(result.type, pl.Float64)

    def test_plain_string_column_inferred_as_string(self):
        df = pl.DataFrame({"a": ["hello", "world", "foo", "bar"]})
        result = self._infer(df, "a")
        self.assertEqual(result.type, pl.String)

    def test_date_column_inferred_as_date(self):
        df = pl.DataFrame({"a": ["2023-01-01", "2023-06-15", "2024-12-31"]})
        result = self._infer(df, "a")
        self.assertEqual(result.type, pl.Date)

    def test_high_confidence_for_pure_type(self):
        df = pl.DataFrame({"a": [10, 20, 30, 40, 50]})
        result = self._infer(df, "a")
        self.assertAlmostEqual(result.confidence, 1.0)

    def test_mixed_column_falls_back_to_string(self):
        # Int64 scores 0.8 (< default threshold 0.9); String scores 1.0 and is returned
        df = pl.DataFrame({"a": ["1", "2", "3", "4", "hello"]})
        result = self._infer(df, "a")
        self.assertEqual(result.type, pl.String)

    def test_total_count_is_row_count(self):
        df = pl.DataFrame({"a": [1, 2, 3, 4, 5]})
        result = self._infer(df, "a")
        self.assertEqual(result.total_count, 5)

    def test_valid_count_excludes_nulls(self):
        df = pl.DataFrame({"a": [1, 2, None, 4, 5]})
        result = self._infer(df, "a")
        self.assertEqual(result.valid_count, 4)

    def test_valid_count_excludes_null_strings(self):
        df = pl.DataFrame({"a": ["1", "2", "null", "4", ""]})
        result = self._infer(df, "a")
        self.assertEqual(result.valid_count, 3)

    def test_comment_inferred_successfully_when_above_threshold(self):
        df = pl.DataFrame({"a": [1, 2, 3, 4, 5]})
        result = self._infer(df, "a")
        self.assertEqual(result.comment, "Inferred successfully")

    def test_comment_highest_confidence_when_all_values_are_null_strings(self):
        # valid_count=0 → all scores 0.0 → no type meets threshold → fallback path
        df = pl.DataFrame({"a": ["null", "na", "n/a", ""]})
        result = self.engine._InferenceEngine__inferColumn(df, "a")
        self.assertIsInstance(result, inferedColumnType)
        self.assertEqual(result.comment, "Inferred with highest confidence")

    def test_empty_dataframe_returns_named_tuple_with_zero_confidence(self):
        df = pl.DataFrame({"a": pl.Series([], dtype=pl.String)})
        result = self.engine._InferenceEngine__inferColumn(df, "a")
        self.assertIsInstance(result, inferedColumnType)
        self.assertAlmostEqual(result.confidence, 0.0)

    def test_empty_dataframe_comment_is_empty_column(self):
        df = pl.DataFrame({"a": pl.Series([], dtype=pl.String)})
        result = self.engine._InferenceEngine__inferColumn(df, "a")
        self.assertEqual(result.comment, "Empty column")

    def test_all_null_strings_returns_string_with_zero_confidence(self):
        df = pl.DataFrame({"a": ["null", "na", "n/a", ""]})
        result = self._infer(df, "a")
        # valid_count = 0 → scores all 0.0 → falls back to best (String)
        self.assertAlmostEqual(result.confidence, 0.0)

    def test_boolean_string_column_inferred_as_boolean(self):
        df = pl.DataFrame({"a": ["true", "false", "true", "false", "true"]})
        result = self._infer(df, "a")
        self.assertEqual(result.type, pl.Boolean)


class TestInferSchema(unittest.TestCase):
    def setUp(self):
        self.engine = _engine()

    def test_returns_dict_for_valid_dataframe(self):
        df = pl.DataFrame({"a": [1, 2, 3]})
        result = self.engine.inferSchema(df)
        self.assertIsInstance(result, dict)

    def test_schema_has_key_per_column(self):
        df = pl.DataFrame({"a": [1, 2, 3], "b": ["x", "y", "z"]})
        result = self.engine.inferSchema(df)
        self.assertIn("a", result)
        self.assertIn("b", result)

    def test_schema_entry_has_type_key(self):
        df = pl.DataFrame({"a": [1, 2, 3]})
        result = self.engine.inferSchema(df)
        self.assertIn("type", result["a"])

    def test_schema_entry_has_confidence_key(self):
        df = pl.DataFrame({"a": [1, 2, 3]})
        result = self.engine.inferSchema(df)
        self.assertIn("confidence", result["a"])

    def test_schema_entry_has_comment_key(self):
        df = pl.DataFrame({"a": [1, 2, 3]})
        result = self.engine.inferSchema(df)
        self.assertIn("comment", result["a"])

    def test_schema_entry_has_total_count_key(self):
        df = pl.DataFrame({"a": [1, 2, 3]})
        result = self.engine.inferSchema(df)
        self.assertIn("total_count", result["a"])

    def test_schema_entry_has_valid_count_key(self):
        df = pl.DataFrame({"a": [1, 2, 3]})
        result = self.engine.inferSchema(df)
        self.assertIn("valid_count", result["a"])

    def test_integer_column_type_in_schema(self):
        df = pl.DataFrame({"a": [1, 2, 3]})
        result = self.engine.inferSchema(df)
        self.assertIn("Int64", result["a"]["type"])

    def test_string_column_type_in_schema(self):
        df = pl.DataFrame({"a": ["hello", "world", "foo"]})
        result = self.engine.inferSchema(df)
        self.assertIn("String", result["a"]["type"])

    def test_empty_dataframe_raises(self):
        df = pl.DataFrame({"a": pl.Series([], dtype=pl.Int64)})
        with self.assertRaises(InferenceError):
            self.engine.inferSchema(df)

    def test_empty_dataframe_error_code(self):
        df = pl.DataFrame({"a": pl.Series([], dtype=pl.Int64)})
        with self.assertRaises(InferenceError) as cm:
            self.engine.inferSchema(df)
        self.assertEqual(cm.exception.error_code, "E031")

    def test_invalid_input_raises(self):
        with self.assertRaises(DQEngineError):
            self.engine.inferSchema("not a dataframe")

    def test_invalid_input_raises_for_non_dataframe(self):
        with self.assertRaises(DQEngineError):
            self.engine.inferSchema(42)

    def test_total_count_matches_row_count(self):
        df = pl.DataFrame({"a": [1, 2, 3, 4, 5]})
        result = self.engine.inferSchema(df)
        self.assertEqual(result["a"]["total_count"], 5)

    def test_confidence_is_float(self):
        df = pl.DataFrame({"a": [1, 2, 3]})
        result = self.engine.inferSchema(df)
        self.assertIsInstance(result["a"]["confidence"], float)

    def test_multiple_column_types_inferred_independently(self):
        df = pl.DataFrame({
            "ints": [1, 2, 3],
            "floats": [1.1, 2.2, 3.3],
            "strs": ["hello", "world", "foo"],
        })
        result = self.engine.inferSchema(df)
        self.assertIn("Int64", result["ints"]["type"])
        self.assertIn("Float64", result["floats"]["type"])
        self.assertIn("String", result["strs"]["type"])


class TestInferSchemaDoesNotProfile(unittest.TestCase):
    """
    Guards §2.3: inferSchema used to run a full profiling pass and throw the
    result away — pure wasted work, duplicated by the audit pipeline.
    """

    def test_infer_schema_never_instantiates_the_profiler(self):
        df = pl.DataFrame({"a": [1, 2, 3]})
        engine = InferenceEngine(df)
        with patch("source.core.inference_engine.inference_engine.profilingEngine") as mock_profiler:
            engine.inferSchema(df)
        mock_profiler.assert_not_called()

    def test_infer_anomalies_never_instantiates_the_profiler(self):
        df = pl.DataFrame({"a": [1, 2, 3]})
        engine = InferenceEngine(df)
        with patch("source.core.inference_engine.inference_engine.profilingEngine") as mock_profiler:
            engine.inferAnomalies(df)
        mock_profiler.assert_not_called()


class TestInferSchemaUsesSampling(unittest.TestCase):
    """
    Guards §2.3: large datasets are sampled (1000 rows) before type inference
    instead of scanning every row — the sampling design now actually runs.
    """

    def test_large_dataset_is_inferred_on_a_1000_row_sample(self):
        df = pl.DataFrame({"a": list(range(5000))})
        result = InferenceEngine(df).inferSchema(df)
        self.assertEqual(result["a"]["total_count"], 1000)

    def test_small_dataset_is_inferred_in_full(self):
        df = pl.DataFrame({"a": list(range(50))})
        result = InferenceEngine(df).inferSchema(df)
        self.assertEqual(result["a"]["total_count"], 50)

    def test_sampled_inference_still_finds_the_type(self):
        df = pl.DataFrame({"a": [str(i) for i in range(5000)]})
        result = InferenceEngine(df).inferSchema(df)
        self.assertIn("Int64", result["a"]["type"])


class TestInferConstraintsReusesProfile(unittest.TestCase):
    """
    Guards §3.2 wiring: when the pipeline passes its already-computed profile,
    inferConstraints must not re-profile the data.
    """

    def test_given_profile_skips_the_profiler(self):
        df = pl.DataFrame({"a": [1, 2, 3]})
        engine = InferenceEngine(df)
        schema = engine.inferSchema(df)
        profile = profilingEngine().profileData(df)
        with patch("source.core.inference_engine.inference_engine.profilingEngine") as mock_profiler:
            result_profile, constraints = engine.inferConstraints(df, schema, profile=profile)
        mock_profiler.assert_not_called()
        # the given profile is the one extended and returned
        self.assertIs(result_profile, profile)
        self.assertEqual(result_profile.columns["a"].min_value, 1)
        self.assertEqual(result_profile.columns["a"].max_value, 3)
        self.assertIn("a", constraints)

    def test_without_profile_still_profiles_internally(self):
        df = pl.DataFrame({"a": [1, 2, 3]})
        engine = InferenceEngine(df)
        schema = engine.inferSchema(df)
        profile, constraints = engine.inferConstraints(df, schema)
        self.assertEqual(profile.columns["a"].min_value, 1)
        self.assertIn("a", constraints)


class TestInferSemanticTypesUsesSampling(unittest.TestCase):
    """
    Guards §3.2 wiring: the per-format regex scans run on the 1000-row sample,
    consistent with inferSchema's documented sampling.
    """

    def test_scans_run_on_a_sample_of_large_data(self):
        df = pl.DataFrame({"email": [f"user{i}@example.com" for i in range(5000)]})
        engine = InferenceEngine(df)
        schema = {"email": {"type": "String", "confidence": 1.0, "comment": "",
                            "total_count": 1000, "valid_count": 1000}}
        with patch.object(pl.DataFrame, "sample", wraps=df.sample) as mock_sample:
            engine.inferSemanticTypes(df, schema)
        mock_sample.assert_called()

    def test_email_column_gets_email_semantic_type(self):
        df = pl.DataFrame({"email": [f"user{i}@example.com" for i in range(20)]})
        engine = InferenceEngine(df)
        schema = engine.inferSchema(df)
        result = engine.inferSemanticTypes(df, schema)
        self.assertEqual(result["email"]["semantic_type"], "EMAIL")

    def test_numeric_column_gets_no_semantic_type(self):
        df = pl.DataFrame({"n": [1, 2, 3]})
        engine = InferenceEngine(df)
        schema = engine.inferSchema(df)
        result = engine.inferSemanticTypes(df, schema)
        self.assertNotIn("semantic_type", result["n"])


class TestCandidateOrderIsDocumentedBehavior(unittest.TestCase):
    """
    Guards §2.3: candidates are tried in a fixed order (narrower types first),
    so a column of "1"/"0" values is Int64, not Boolean.
    """

    def test_zero_one_strings_infer_as_int64_not_boolean(self):
        df = pl.DataFrame({"a": ["1", "0", "1", "0", "1"]})
        result = InferenceEngine(df).inferSchema(df)
        self.assertIn("Int64", result["a"]["type"])


if __name__ == "__main__":
    unittest.main()
