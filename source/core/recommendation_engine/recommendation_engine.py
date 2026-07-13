from datetime import datetime, timezone

from source.core.inference_engine.types import schemaFormats
from source.core.recommendation_engine.types import (
    recommendation,
    recommendationReport,
    recommendationSeverity,
)
from source.core.scoring_engine.scoring_engine import scoringEngine
from source.core.scoring_engine.types import dataQualityScore
from source.core.validation_engine.rules import RULE_SPECS
from source.helpers.errors import DQEngineError, RecommendationError


class recommendationEngine:
    """
    Class to represent the recommendation engine.
    Uses the results of the scoring engine and of the validation, profiling and
    inference engines to suggest fixes for data quality problems. Recommendations
    are split by column, with a global section grouping the recommendations that
    are not related to any specific column.
    """

    # Derived from the single rule catalogue (validation_engine/rules.py).
    RULE_FIXES = {name: spec.fix for name, spec in RULE_SPECS.items()}

    DIMENSION_FIXES = {
        "completeness": "Reduce missing values by fixing extraction gaps or adding default values.",
        "validity": "Add cleaning and standardization steps so values match the expected formats.",
        "uniqueness": "Deduplicate the data and review the pipeline for repeated loads.",
        "schema": "Align the dataset structure with the expected schema.",
        "consistency": "Review the business rules and fix the records that violate them.",
        "timeliness": "Review the pipeline schedule to deliver fresher data.",
        "custom": "Review the failing custom rules and fix the offending records.",
    }

    def __init__(self,
                 score_threshold: float = 70.0,
                 null_pct_high: float = 20.0,
                 outlier_rate_threshold: float = 0.05,
                 confidence_threshold: float = 0.9):
        self.score_threshold = score_threshold
        self.null_pct_high = null_pct_high
        self.outlier_rate_threshold = outlier_rate_threshold
        self.confidence_threshold = confidence_threshold

    def recommendFromValidation(self, validation_results) -> list:
        """
        Generates recommendations from the results of the validation engine.
        Results carry the column they were evaluated on (when the rule targets
        one), so the recommendations are attributed per column; rules without a
        column (table-level checks) produce global recommendations.
        @param validation_results : The ValidationResults returned by a validator's validate().
        @return : A list of recommendations for the failed rules.
        @raise RecommendationError : If the recommendations cannot be generated.
        """
        try:
            recommendations = []

            for result in validation_results.expression_results:
                if result.is_valid:
                    continue
                valid_rate = float(result.valid_rate)
                severity = recommendationSeverity.HIGH if valid_rate < 0.5 else recommendationSeverity.MEDIUM
                recommendations.append(self.__ruleRecommendation(
                    rule_name=result.rule_name,
                    severity=severity,
                    detail=f"{result.invalid_count} invalid records "
                           f"({valid_rate * 100:.1f}% valid, threshold {result.threshold * 100:.1f}%)",
                    column=result.column_id,
                ))

            for result in validation_results.scalar_results:
                if bool(result.result):
                    continue
                recommendations.append(self.__ruleRecommendation(
                    rule_name=result.rule_name,
                    severity=recommendationSeverity.HIGH,
                    detail="check failed",
                    column=result.column_id,
                ))

            return recommendations
        except Exception as e:
            raise RecommendationError(f"Failed to generate validation recommendations: {e}") from e

    def recommendFromProfile(self, profile: dict) -> dict:
        """
        Generates per-column recommendations from the results of the profiling engine.
        @param profile : The dictionary returned by profilingEngine.profileData().
        @return : A dictionary mapping each column to its list of recommendations.
        @raise RecommendationError : If the recommendations cannot be generated.
        """
        try:
            column_recommendations = {}
            for col, column_profile in profile.columns.items():
                recommendations = []
                null_pct = float(column_profile.null_percentage)
                count = float(column_profile.count)
                distinct = float(column_profile.distinct_count)

                if null_pct >= 100.0:
                    recommendations.append(recommendation(
                        message=f"Column '{col}' is entirely null; consider dropping it or fixing its extraction.",
                        severity=recommendationSeverity.HIGH.value,
                        dimension="completeness",
                        source="profiling",
                        column=col,
                    ))
                elif null_pct > 0.0:
                    severity = (recommendationSeverity.HIGH if null_pct >= self.null_pct_high
                                else recommendationSeverity.MEDIUM)
                    recommendations.append(recommendation(
                        message=f"Column '{col}' has {null_pct:.1f}% missing values; impute them "
                                f"or fix the extraction, and enforce a not_null rule.",
                        severity=severity.value,
                        dimension="completeness",
                        source="profiling",
                        column=col,
                        suggested_rule={"rule_name": "not_null", "column_id": col, "threshold": 0.95},
                    ))

                if column_profile.outlier_count is not None and count > 0:
                    outliers = float(column_profile.outlier_count)
                    if outliers / count > self.outlier_rate_threshold:
                        recommendations.append(recommendation(
                            message=f"Column '{col}' has {int(outliers)} outliers (|z-score| > 3); "
                                    f"review them and consider capping or a range rule.",
                            severity=recommendationSeverity.MEDIUM.value,
                            dimension="validity",
                            source="profiling",
                            column=col,
                            suggested_rule={"rule_name": "range", "column_id": col, "threshold": 0.95},
                        ))

                if count > 1 and distinct == 1:
                    recommendations.append(recommendation(
                        message=f"Column '{col}' contains a single distinct value; "
                                f"consider dropping it or checking its extraction.",
                        severity=recommendationSeverity.LOW.value,
                        dimension="validity",
                        source="profiling",
                        column=col,
                    ))

                if recommendations:
                    column_recommendations[col] = recommendations

            return column_recommendations
        except Exception as e:
            raise RecommendationError(f"Failed to generate profiling recommendations: {e}") from e

    def recommendFromInference(self, inferred_schema: dict) -> dict:
        """
        Generates per-column recommendations from the results of the inference engine.
        @param inferred_schema : The dictionary returned by InferenceEngine.inferSchema(),
                                 optionally enriched by inferSemanticTypes().
        @return : A dictionary mapping each column to its list of recommendations.
        @raise RecommendationError : If the recommendations cannot be generated.
        """
        try:
            column_recommendations = {}
            for col, info in inferred_schema.items():
                recommendations = []
                confidence = float(info.confidence)
                inferred_type = info.type

                if confidence < self.confidence_threshold:
                    recommendations.append(recommendation(
                        message=f"Column '{col}' has mixed content (best type '{inferred_type}' at "
                                f"{confidence * 100:.1f}% confidence); clean the inconsistent values.",
                        severity=recommendationSeverity.HIGH.value,
                        dimension="validity",
                        source="inference",
                        column=col,
                    ))
                elif inferred_type != "String":
                    recommendations.append(recommendation(
                        message=f"Column '{col}' is castable to '{inferred_type}'; store it with "
                                f"that type and enforce it with a type_castable rule.",
                        severity=recommendationSeverity.LOW.value,
                        dimension="validity",
                        source="inference",
                        column=col,
                        suggested_rule={"rule_name": "type_castable", "column_id": col,
                                        "data_type": inferred_type, "threshold": 0.9},
                    ))

                total_count = int(info.total_count or 0)
                valid_count = int(info.valid_count if info.valid_count is not None else total_count)
                if total_count > 0 and valid_count < total_count:
                    recommendations.append(recommendation(
                        message=f"Column '{col}' contains {total_count - valid_count} null-like placeholder "
                                f"values (e.g. 'n/a', 'none', '-'); normalize them to real nulls.",
                        severity=recommendationSeverity.MEDIUM.value,
                        dimension="completeness",
                        source="inference",
                        column=col,
                    ))

                semantic_type = info.semantic_type
                if semantic_type and semantic_type in schemaFormats:
                    recommendations.append(recommendation(
                        message=f"Column '{col}' looks like a {semantic_type}; enforce its format with a regex rule.",
                        severity=recommendationSeverity.LOW.value,
                        dimension="validity",
                        source="inference",
                        column=col,
                        suggested_rule={"rule_name": "regex", "column_id": col,
                                        "regex_pattern": schemaFormats[semantic_type], "threshold": 0.9},
                    ))

                if recommendations:
                    column_recommendations[col] = recommendations

            return column_recommendations
        except Exception as e:
            raise RecommendationError(f"Failed to generate inference recommendations: {e}") from e

    def recommendFromScore(self, score: dataQualityScore) -> dict:
        """
        Generates recommendations from the compiled data quality score: weak
        columns become column recommendations while the overall grade and weak
        dimensions become global recommendations.
        @param score : The dataQualityScore returned by scoringEngine.compileScore().
        @return : A dictionary with "column_recommendations" and "global_recommendations".
        @raise RecommendationError : If the recommendations cannot be generated.
        """
        try:
            column_recommendations = {}
            global_recommendations = []

            if score.grade in ("D", "F"):
                global_recommendations.append(recommendation(
                    message=f"Overall data quality is poor (score {score.overall_score:.1f}, grade "
                            f"{score.grade}); prioritize the failed rules and weakest columns below.",
                    severity=recommendationSeverity.HIGH.value,
                    dimension="overall",
                    source="scoring",
                ))

            for dimension, dim_score in score.dimension_scores.items():
                if dim_score.score < self.score_threshold:
                    global_recommendations.append(recommendation(
                        message=(f"Dimension '{dimension}' is weak (score {dim_score.score:.1f}, "
                                 f"{dim_score.failed_count} failed rules). "
                                 f"{self.DIMENSION_FIXES.get(dimension, '')}").strip(),
                        severity=recommendationSeverity.MEDIUM.value,
                        dimension=dimension,
                        source="scoring",
                    ))

            for col, col_score in score.column_scores.items():
                if col_score < self.score_threshold:
                    column_recommendations[col] = [recommendation(
                        message=f"Column '{col}' has a low quality score ({col_score:.1f}); "
                                f"prioritize it when fixing data quality issues.",
                        severity=recommendationSeverity.MEDIUM.value,
                        dimension="overall",
                        source="scoring",
                        column=col,
                    )]

            return {
                "column_recommendations": column_recommendations,
                "global_recommendations": global_recommendations,
            }
        except Exception as e:
            raise RecommendationError(f"Failed to generate scoring recommendations: {e}") from e

    def compileRecommendations(self,
                               score: dataQualityScore | None = None,
                               validation_results: dict | None = None,
                               profile: dict | None = None,
                               inferred_schema: dict | None = None) -> recommendationReport:
        """
        Compiles the recommendations from every provided engine result into a
        single report, split by column with a global section at the end.
        @param score : The dataQualityScore of the scoring engine (optional).
        @param validation_results : The results of the validation engine (optional).
        @param profile : The results of the profiling engine (optional).
        @param inferred_schema : The results of the inference engine (optional).
        @return : A recommendationReport compiling every suggested fix.
        @raise RecommendationError : If no engine result is provided or the compilation fails.
        """
        try:
            if score is None and validation_results is None and profile is None and inferred_schema is None:
                raise RecommendationError("At least one engine result is required to compile recommendations.")

            column_recommendations = {}
            global_recommendations = []

            def route(recommendations):
                # rules attributed to a column go to its section; table-level
                # rules stay global
                for rec in recommendations:
                    if rec.column:
                        column_recommendations.setdefault(rec.column, []).append(rec)
                    else:
                        global_recommendations.append(rec)

            if validation_results is not None:
                route(self.recommendFromValidation(validation_results))
            elif score is not None:
                # the score's rule scores carry the same failure information
                for rule in score.rule_scores:
                    if rule.passed:
                        continue
                    severity = recommendationSeverity.HIGH if rule.score < 50.0 else recommendationSeverity.MEDIUM
                    route([self.__ruleRecommendation(
                        rule_name=rule.rule_name,
                        severity=severity,
                        detail=f"scored {rule.score:.1f}",
                        column=rule.column_id,
                    )])

            if profile is not None:
                recommendations = self.recommendFromProfile(profile)
                self.__mergeColumnRecommendations(column_recommendations, recommendations)

            if inferred_schema is not None:
                recommendations = self.recommendFromInference(inferred_schema)
                self.__mergeColumnRecommendations(column_recommendations, recommendations)

            if score is not None:
                recommendations = self.recommendFromScore(score)
                self.__mergeColumnRecommendations(column_recommendations, recommendations["column_recommendations"])
                global_recommendations.extend(recommendations["global_recommendations"])

            column_recommendations = {
                col: self.__sortRecommendations(self.__dedupeRecommendations(recs))
                for col, recs in column_recommendations.items()
            }
            global_recommendations = self.__sortRecommendations(self.__dedupeRecommendations(global_recommendations))

            return recommendationReport(
                column_recommendations=column_recommendations,
                global_recommendations=global_recommendations,
                generated_at=datetime.now(timezone.utc).isoformat(),
            )
        except DQEngineError:
            raise
        except Exception as e:
            raise RecommendationError(f"Failed to compile recommendations: {e}") from e

    def __ruleRecommendation(self, rule_name: str, severity: recommendationSeverity, detail: str,
                             column: str = None) -> recommendation:
        """
        Builds a recommendation for a failed validation rule, attributed to the
        column the rule was evaluated on when one is known.
        @param rule_name : The name of the failed rule.
        @param severity : The severity of the recommendation.
        @param detail : Failure details to include in the message.
        @param column : The column the rule targets, or None for table-level rules.
        @return : The recommendation for the failed rule.
        """
        fix = self.RULE_FIXES.get(rule_name, "Review the failing records and fix them at the source.")
        on_column = f" on column '{column}'" if column else ""
        return recommendation(
            message=f"Rule '{rule_name}' failed{on_column} ({detail}). {fix}",
            severity=severity.value,
            dimension=scoringEngine.RULE_DIMENSIONS.get(rule_name, "custom"),
            source="validation",
            column=column,
        )

    def __mergeColumnRecommendations(self, target: dict, source: dict) -> None:
        """
        Merges per-column recommendation lists into the target dictionary.
        @param target : The dictionary to merge into.
        @param source : The dictionary of recommendations to merge.
        """
        for col, recommendations in source.items():
            target.setdefault(col, []).extend(recommendations)

    def __dedupeRecommendations(self, recommendations: list) -> list:
        """
        Removes duplicated recommendations while preserving order.
        @param recommendations : The list of recommendations to dedupe.
        @return : The deduplicated list.
        """
        seen = set()
        deduped = []
        for rec in recommendations:
            if rec.message not in seen:
                seen.add(rec.message)
                deduped.append(rec)
        return deduped

    def __sortRecommendations(self, recommendations: list) -> list:
        """
        Sorts recommendations by severity, from HIGH to LOW.
        @param recommendations : The list of recommendations to sort.
        @return : The sorted list.
        """
        order = {
            recommendationSeverity.HIGH.value: 0,
            recommendationSeverity.MEDIUM.value: 1,
            recommendationSeverity.LOW.value: 2,
        }
        return sorted(recommendations, key=lambda rec: order.get(rec.severity, 3))
