from datetime import datetime, timezone
from typing import Optional, Union

from source.helpers.errors import errors, ErrorSeverity
from source.core.scoring_engine.types import ruleScore, dimensionScore, dataQualityScore

errors.register("E032", "Failed to score data quality", ErrorSeverity.ERROR)


class scoringEngine:
    """
    Class to represent the scoring engine.
    Compiles the results of the validation engine, the profiling engine and,
    when available, the inference engine into a single dataQualityScore object.
    """

    RULE_DIMENSIONS = {
        "not_null": "completeness",
        "regex": "validity",
        "allowed_values": "validity",
        "range": "validity",
        "min_length": "validity",
        "max_length": "validity",
        "parseable_date": "validity",
        "type_castable": "validity",
        "unique": "uniqueness",
        "unique_combination": "uniqueness",
        "duplicate_rate_below": "uniqueness",
        "schema_required_cols": "schema",
        "type_check": "schema",
        "column_not_in_schema": "schema",
        "column_order_check": "schema",
        "cross_column_consistency": "consistency",
        "cross_table_consistency": "consistency",
        "data_freshness": "timeliness",
        "data_latency": "timeliness",
        "custom_rule": "custom",
    }

    DEFAULT_DIMENSION_WEIGHTS = {
        "completeness": 0.20,
        "validity": 0.20,
        "uniqueness": 0.15,
        "schema": 0.15,
        "consistency": 0.10,
        "timeliness": 0.10,
        "custom": 0.10,
    }

    DEFAULT_SOURCE_WEIGHTS = {
        "validation": 0.60,
        "profiling": 0.25,
        "inference": 0.15,
    }

    GRADE_BOUNDARIES = [
        (90.0, "A"),
        (80.0, "B"),
        (70.0, "C"),
        (60.0, "D"),
        (0.0, "F"),
    ]

    def __init__(self,
                 dimension_weights: Optional[dict] = None,
                 source_weights: Optional[dict] = None,
                 confidence_threshold: float = 0.9):
        self.dimension_weights = dimension_weights or dict(self.DEFAULT_DIMENSION_WEIGHTS)
        self.source_weights = source_weights or dict(self.DEFAULT_SOURCE_WEIGHTS)
        self.confidence_threshold = confidence_threshold

    def scoreValidation(self, validation_results: dict) -> Union[dict, errors]:
        """
        Scores the results produced by the validation engine.
        @param validation_results : The dictionary returned by a validator's validate(),
                                    containing "expression_results" and "scalar_results".
        @return : A dictionary with the overall validation score, the per-dimension
                  scores and the per-rule scores.
        """
        try:
            if isinstance(validation_results, errors):
                return validation_results

            rule_scores = []

            for result in validation_results.get("expression_results", []):
                valid_rate = float(result["valid_rate"])
                rule_scores.append(ruleScore(
                    rule_name=result["rule_name"],
                    dimension=self.__ruleDimension(result["rule_name"]),
                    score=valid_rate * 100.0,
                    passed=bool(result["is_valid"]),
                    valid_count=int(result["valid_count"]),
                    invalid_count=int(result["invalid_count"]),
                    valid_rate=valid_rate,
                    threshold=float(result["threshold"]),
                ))

            for result in validation_results.get("scalar_results", []):
                passed = bool(result["result"])
                rule_scores.append(ruleScore(
                    rule_name=result["rule_name"],
                    dimension=self.__ruleDimension(result["rule_name"]),
                    score=100.0 if passed else 0.0,
                    passed=passed,
                ))

            dimension_scores = self.__aggregateDimensions(rule_scores)
            score = self.__weightedDimensionScore(dimension_scores)

            return {
                "score": score,
                "dimension_scores": dimension_scores,
                "rule_scores": rule_scores,
            }
        except Exception as e:
            return errors("E032", f"Failed to score validation results: {e}")

    def scoreProfile(self, profile: dict) -> Union[dict, errors]:
        """
        Scores the results produced by the profiling engine.
        @param profile : The dictionary returned by profilingEngine.profileData().
        @return : A dictionary with the overall profiling score and the per-column scores,
                  derived from null percentages and outlier counts.
        """
        try:
            if isinstance(profile, errors):
                return profile

            statistics = profile["statistic"]
            columns = [col for col in profile if col not in ("statistic", "column_statistics")]
            null_idx = statistics.index("null_percentage")
            count_idx = statistics.index("count")
            outlier_idx = statistics.index("outlier_count") if "outlier_count" in statistics else None

            column_scores = {}
            for col in columns:
                completeness = 100.0 - float(profile[col][null_idx])
                parts = [completeness]

                if outlier_idx is not None and profile[col][outlier_idx] is not None:
                    count = float(profile[col][count_idx])
                    outlier_rate = float(profile[col][outlier_idx]) / count if count > 0 else 0.0
                    parts.append((1.0 - outlier_rate) * 100.0)

                column_scores[col] = sum(parts) / len(parts)

            score = sum(column_scores.values()) / len(column_scores) if column_scores else 0.0

            return {
                "score": score,
                "column_scores": column_scores,
            }
        except Exception as e:
            return errors("E032", f"Failed to score profiling results: {e}")

    def scoreInference(self, inferred_schema: dict) -> Union[dict, errors]:
        """
        Scores the results produced by the inference engine.
        @param inferred_schema : The dictionary returned by InferenceEngine.inferSchema().
        @return : A dictionary with the overall inference score, the per-column confidence
                  scores and the columns whose type confidence is below the threshold.
        """
        try:
            if isinstance(inferred_schema, errors):
                return inferred_schema

            column_scores = {}
            low_confidence_columns = []
            for col, info in inferred_schema.items():
                confidence = float(info["confidence"])
                column_scores[col] = confidence * 100.0
                if confidence < self.confidence_threshold:
                    low_confidence_columns.append(col)

            score = sum(column_scores.values()) / len(column_scores) if column_scores else 0.0

            return {
                "score": score,
                "column_scores": column_scores,
                "low_confidence_columns": low_confidence_columns,
            }
        except Exception as e:
            return errors("E032", f"Failed to score inference results: {e}")

    def compileScore(self,
                     validation_results: Optional[dict] = None,
                     profile: Optional[dict] = None,
                     inferred_schema: Optional[dict] = None) -> Union[dataQualityScore, errors]:
        """
        Compiles the results of the different engines into a single scoring object.
        @param validation_results : The results of the validation engine (optional).
        @param profile : The results of the profiling engine (optional).
        @param inferred_schema : The results of the inference engine (optional).
        @return : A dataQualityScore compiling every provided result, used to
                  produce the data quality report.
        """
        try:
            if validation_results is None and profile is None and inferred_schema is None:
                return errors("E032", "At least one engine result is required to compile a score.")

            validation_score = None
            dimension_scores = {}
            rule_scores = []
            if validation_results is not None:
                scored = self.scoreValidation(validation_results)
                if isinstance(scored, errors):
                    return scored
                validation_score = scored["score"]
                dimension_scores = scored["dimension_scores"]
                rule_scores = scored["rule_scores"]

            profiling_score = None
            profile_column_scores = {}
            if profile is not None:
                scored = self.scoreProfile(profile)
                if isinstance(scored, errors):
                    return scored
                profiling_score = scored["score"]
                profile_column_scores = scored["column_scores"]

            inference_score = None
            inference_column_scores = {}
            low_confidence_columns = []
            if inferred_schema is not None:
                scored = self.scoreInference(inferred_schema)
                if isinstance(scored, errors):
                    return scored
                inference_score = scored["score"]
                inference_column_scores = scored["column_scores"]
                low_confidence_columns = scored["low_confidence_columns"]

            source_scores = {
                "validation": validation_score,
                "profiling": profiling_score,
                "inference": inference_score,
            }
            overall_score = self.__weightedSourceScore(source_scores)

            return dataQualityScore(
                overall_score=overall_score,
                grade=self.__grade(overall_score),
                validation_score=validation_score,
                profiling_score=profiling_score,
                inference_score=inference_score,
                dimension_scores=dimension_scores,
                rule_scores=rule_scores,
                column_scores=self.__mergeColumnScores(profile_column_scores, inference_column_scores),
                failed_rules=[rule.rule_name for rule in rule_scores if not rule.passed],
                low_confidence_columns=low_confidence_columns,
                source_weights=self.source_weights,
                scored_at=datetime.now(timezone.utc).isoformat(),
            )
        except Exception as e:
            return errors("E032", f"Failed to compile data quality score: {e}")

    def __ruleDimension(self, rule_name: str) -> str:
        """
        Resolves the data quality dimension a rule belongs to.
        @param rule_name : The name of the rule.
        @return : The dimension of the rule, defaulting to "custom" for unknown rules.
        """
        return self.RULE_DIMENSIONS.get(rule_name, "custom")

    def __aggregateDimensions(self, rule_scores: list) -> dict:
        """
        Aggregates rule scores into per-dimension scores.
        @param rule_scores : The list of ruleScore to aggregate.
        @return : A dictionary mapping each dimension to its dimensionScore.
        """
        grouped = {}
        for rule in rule_scores:
            grouped.setdefault(rule.dimension, []).append(rule)

        dimension_scores = {}
        for dimension, rules in grouped.items():
            passed = [rule for rule in rules if rule.passed]
            dimension_scores[dimension] = dimensionScore(
                dimension=dimension,
                score=sum(rule.score for rule in rules) / len(rules),
                weight=self.dimension_weights.get(dimension, 0.0),
                rule_count=len(rules),
                passed_count=len(passed),
                failed_count=len(rules) - len(passed),
                rules=rules,
            )
        return dimension_scores

    def __weightedDimensionScore(self, dimension_scores: dict) -> float:
        """
        Computes the weighted average of the dimension scores, renormalizing the
        weights over the dimensions that are actually present.
        @param dimension_scores : A dictionary mapping dimensions to dimensionScore.
        @return : The weighted validation score.
        """
        if not dimension_scores:
            return 0.0
        total_weight = sum(ds.weight for ds in dimension_scores.values())
        if total_weight == 0:
            return sum(ds.score for ds in dimension_scores.values()) / len(dimension_scores)
        return sum(ds.score * ds.weight for ds in dimension_scores.values()) / total_weight

    def __weightedSourceScore(self, source_scores: dict) -> float:
        """
        Computes the weighted average of the engine-level scores, renormalizing the
        weights over the engines whose results were provided.
        @param source_scores : A dictionary mapping engine names to their score (or None).
        @return : The overall data quality score.
        """
        available = {name: score for name, score in source_scores.items() if score is not None}
        if not available:
            return 0.0
        total_weight = sum(self.source_weights.get(name, 0.0) for name in available)
        if total_weight == 0:
            return sum(available.values()) / len(available)
        return sum(score * self.source_weights.get(name, 0.0) for name, score in available.items()) / total_weight

    def __mergeColumnScores(self, *column_score_maps: dict) -> dict:
        """
        Merges several per-column score maps by averaging the scores of columns
        that appear in more than one map.
        @param column_score_maps : The per-column score dictionaries to merge.
        @return : A dictionary mapping each column to its averaged score.
        """
        merged = {}
        for score_map in column_score_maps:
            for col, score in score_map.items():
                merged.setdefault(col, []).append(score)
        return {col: sum(scores) / len(scores) for col, scores in merged.items()}

    def __grade(self, score: float) -> str:
        """
        Maps a numeric score to a letter grade.
        @param score : The score to grade, between 0 and 100.
        @return : The letter grade for the score.
        """
        for boundary, grade in self.GRADE_BOUNDARIES:
            if score >= boundary:
                return grade
        return "F"
