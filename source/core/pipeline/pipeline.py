import json
import os
import time
import uuid

import polars as pl

from source.bootstrap.config.config_manager import config_manager
from source.bootstrap.connectors.conn_factory import connectorFactory
from source.core.inference_engine import InferenceEngine
from source.core.pipeline.types import AuditResult, ProfileResult
from source.core.polars_compat import collectStreaming, toLazy
from source.core.profiling_engine import profilingEngine
from source.core.recommendation_engine import recommendationEngine
from source.core.scoring_engine import scoringEngine
from source.core.validation_engine.backends.factory import validatorFactory
from source.core.validation_engine.rules import parseRules
from source.helpers.errors import DQEngineError, ValidationError
from source.helpers.filemanager import fileManager
from source.helpers.metadata_repository import MetadataRepository, fileStatus
from source.logger import get_logger
from source.reporting.json_report_engine import jsonReportEngine
from source.reporting.profiling_report_engine import profilingReportEngine
from source.reporting.redaction import redactConstraints, redactProfile
from source.reporting.report_engine import reportEngine

_logger = get_logger("pipeline")


class _StageTimer:
    """
    Times the pipeline stages: `with timer.stage("validate"): ...` records
    the stage's wall seconds and logs one INFO line per stage (landing in the
    per-run JSON-Lines log), so a slow run is diagnosable without a profiler.
    """

    def __init__(self):
        self.timings = {}
        self._name = None
        self._started = None

    def stage(self, name: str) -> "_StageTimer":
        self._name = name
        return self

    def __enter__(self):
        self._started = time.perf_counter()
        return self

    def __exit__(self, exc_type, exc, tb):
        elapsed = time.perf_counter() - self._started
        self.timings[self._name] = round(self.timings.get(self._name, 0.0) + elapsed, 6)
        _logger.info(f"stage={self._name} seconds={elapsed:.3f}")
        return False


class AuditPipeline:
    """
    Core orchestrator of the audit flow (load -> profile -> infer -> validate ->
    score -> recommend -> report) and of the profiling-only flow. CLI commands
    are thin argument parsers around this class, so the same pipeline can be
    driven headlessly (tests, schedulers, future APIs).

    Every run is recorded in the metadata database (processed_files / errors),
    which is what the `history` command reads.

    @param repository : Optional MetadataRepository (injectable for tests).
    """

    def __init__(self, repository: MetadataRepository = None):
        self._repository = repository or MetadataRepository()

    @staticmethod
    def loadInputConfig(ctx, config_file: str) -> dict:
        """
        Resolves and validates the input-data configuration file.
        @param ctx : The execution context (provides the input directory).
        @param config_file : Config path, absolute or relative to the input dir.
        @return : The validated configuration dictionary.
        """
        config_path = fileManager.resolveConfigPath(config_file, ctx.inputDir)
        return fileManager.validateJsonFile(config_path)

    def run(self, ctx, input_config: dict, sample_size: int = None,
            backend: str = "polars", redact: bool = False) -> AuditResult:
        """
        Runs the full audit pipeline and writes the data quality report into
        the context's output directory.
        @param ctx : The execution context.
        @param input_config : The validated input-data configuration.
        @param sample_size : When set, profiling statistics are computed on a
                             deterministic systematic sample of ~this many
                             rows; validation always runs on the full data.
        @param backend : The validation backend ("polars" default, "duckdb").
        @param redact : When True, raw data values (min/quartiles/max and
                        inferred value bounds) are suppressed in the report
                        and JSON outputs; scoring still uses real statistics.
        @return : An AuditResult with the report path and every intermediate result.
        @raise DQEngineError : Re-raised from any failing stage after the
                               failure is recorded in the run history.
        """
        started = time.perf_counter()
        timer = _StageTimer()
        row_count = column_count = None
        try:
            with timer.stage("load"):
                data = self.__loadData(input_config)

            with timer.stage("profile"):
                profile, row_count = self.__profileStage(data, sample_size)
            column_count = len(profile.columns)

            # schema and semantic-type inference sample anyway (documented
            # 1000 rows), so they work on an eager systematic sample instead
            # of forcing the full dataset into memory
            with timer.stage("infer"):
                sample = self.__sampleForInference(data, row_count)
                inference_engine = InferenceEngine(sample)
                inferred_schema = inference_engine.inferSchema(sample)
                inferred_schema = inference_engine.inferSemanticTypes(sample, inferred_schema)
                # constraint inference streams over the full dataset, reusing
                # the profile computed above (no re-profiling)
                profile, constraints = inference_engine.inferConstraints(
                    data, inferred_schema, profile=profile, row_count=row_count)

            with timer.stage("validate"):
                rules = config_manager(ctx).loadRulesConfig()
                validator = validatorFactory.get(backend, data)
                unsupported = [rule.name for rule in rules if not validator.supports(rule)]
                if unsupported:
                    raise ValidationError(f"Rule(s) not supported by the validation backend: {unsupported}")
                validation_results = validator.validate(rules)

            with timer.stage("score"):
                score = scoringEngine().compileScore(
                    validation_results=validation_results,
                    profile=profile,
                    inferred_schema=inferred_schema,
                )
            with timer.stage("recommend"):
                recommendations = recommendationEngine().compileRecommendations(
                    score=score,
                    validation_results=validation_results,
                    profile=profile,
                    inferred_schema=inferred_schema,
                )

            if redact:
                # scoring above used the real statistics; everything from
                # here on (report, JSON, returned result) sees the redacted copy
                profile = redactProfile(profile)
                constraints = redactConstraints(constraints)

            dataset_name = self.__datasetName(ctx, input_config)
            previous = self.__previousScore(ctx)
            with timer.stage("report"):
                report_path = reportEngine().saveReport(
                    os.path.join(ctx.outputDir, f"data_quality_report_{ctx.runId}.html"),
                    score=score,
                    recommendations=recommendations,
                    profile=profile,
                    inferred_schema=inferred_schema,
                    dataset_name=dataset_name,
                    previous=previous,
                    redacted=redact,
                )

            duration_s = time.perf_counter() - started
            result = AuditResult(
                run_id=ctx.runId,
                dataset_name=dataset_name,
                report_path=report_path,
                score=score,
                recommendations=recommendations,
                profile=profile,
                inferred_schema=inferred_schema,
                validation_results=validation_results,
                row_count=row_count,
                column_count=column_count,
                duration_s=duration_s,
                constraints=constraints,
                previous_run_id=previous["run_id"] if previous else None,
                previous_overall_score=previous["overall_score"] if previous else None,
                score_delta=(score.overall_score - previous["overall_score"]) if previous else None,
                redacted=redact,
                stage_timings=timer.timings,
            )
            # machine-readable counterpart of the HTML report; written before
            # the run is recorded so a serialization failure counts as FAILURE
            with timer.stage("serialize"):
                result.json_report_path = jsonReportEngine().saveResults(
                    os.path.join(ctx.outputDir, f"data_quality_report_{ctx.runId}.json"),
                    result,
                )

            self.__recordRun(ctx, input_config, fileStatus.SUCCESS,
                             row_count=row_count, column_count=column_count, duration_s=duration_s)
            self.__recordScore(ctx, dataset_name, score, stage_timings=timer.timings)
            return result
        except DQEngineError as e:
            self.__recordFailure(ctx, input_config, e, row_count=row_count, column_count=column_count,
                                 duration_s=time.perf_counter() - started)
            raise

    def profile(self, ctx, input_config: dict, sample_size: int = None,
                redact: bool = False) -> ProfileResult:
        """
        Runs the profiling-only pipeline and writes the profiling report into
        the context's output directory.
        @param ctx : The execution context.
        @param input_config : The validated input-data configuration.
        @param sample_size : When set, profiling statistics are computed on a
                             deterministic systematic sample of ~this many rows.
        @return : A ProfileResult with the report path and the profile.
        @raise DQEngineError : Re-raised from any failing stage after the
                               failure is recorded in the run history.
        """
        started = time.perf_counter()
        row_count = column_count = None
        try:
            data = self.__loadData(input_config)
            profile, row_count = self.__profileStage(data, sample_size)
            column_count = len(profile.columns)
            if redact:
                profile = redactProfile(profile)

            dataset_name = self.__datasetName(ctx, input_config)
            report_path = profilingReportEngine().saveReport(
                os.path.join(ctx.outputDir, f"data_profiling_report_{ctx.runId}.html"),
                profile,
                dataset_name=dataset_name,
                redacted=redact,
            )

            duration_s = time.perf_counter() - started
            self.__recordRun(ctx, input_config, fileStatus.SUCCESS,
                             row_count=row_count, column_count=column_count, duration_s=duration_s)

            return ProfileResult(
                run_id=ctx.runId,
                dataset_name=dataset_name,
                report_path=report_path,
                profile=profile,
                row_count=row_count,
                column_count=column_count,
                duration_s=duration_s,
            )
        except DQEngineError as e:
            self.__recordFailure(ctx, input_config, e, row_count=row_count, column_count=column_count,
                                 duration_s=time.perf_counter() - started)
            raise

    def suggestRules(self, ctx, input_config: dict) -> list:
        """
        Profiles the dataset, infers its schema and semantic types, and turns
        the recommendation engine's suggested_rule payloads into a starter
        rule list — the onboarding path from "no rules yet" to a reviewed
        rules.yaml. Every suggestion is guaranteed to round-trip through
        parseRules (validated here before returning).

        @param ctx : The execution context.
        @param input_config : The validated input-data configuration.
        @return : A list of rule dictionaries, sorted by column then rule name.
        @raise DQEngineError : Re-raised from any failing stage.
        """
        data = self.__loadData(input_config)
        profile, row_count = self.__profileStage(data, None)

        sample = self.__sampleForInference(data, row_count)
        inference_engine = InferenceEngine(sample)
        inferred_schema = inference_engine.inferSchema(sample)
        inferred_schema = inference_engine.inferSemanticTypes(sample, inferred_schema)

        engine = recommendationEngine()
        suggestions = {}
        for per_column in (engine.recommendFromProfile(profile),
                           engine.recommendFromInference(inferred_schema)):
            for recs in per_column.values():
                for rec in recs:
                    if rec.suggested_rule is None:
                        continue
                    payload = dict(rec.suggested_rule)
                    key = (payload.get("rule_name"), payload.get("column_id"))
                    # first source wins: profile-derived before inference-derived
                    suggestions.setdefault(key, payload)

        rules = []
        for (rule_name, column), payload in suggestions.items():
            if rule_name == "range":
                payload = self.__enrichRangePayload(payload, profile.columns.get(column))
                if payload is None:
                    continue
            rules.append(payload)
        rules.sort(key=lambda r: (str(r.get("column_id", "")), str(r["rule_name"])))

        # the emitted file must load through the same path a user's file does
        parseRules(rules, source="suggested rules")
        return rules

    @staticmethod
    def __enrichRangePayload(payload: dict, column_profile) -> dict:
        """
        private
        The range suggestion needs min/max bounds parseRules requires: the
        Tukey fences (quartiles ± 1.5·IQR) when the profile has quartiles,
        the observed min/max otherwise, or no suggestion at all.
        """
        if column_profile is None:
            return None
        q25, q75 = column_profile.q25, column_profile.q75
        if isinstance(q25, (int, float)) and isinstance(q75, (int, float)):
            iqr = q75 - q25
            payload.setdefault("min_value", q25 - 1.5 * iqr)
            payload.setdefault("max_value", q75 + 1.5 * iqr)
            return payload
        if isinstance(column_profile.min, (int, float)) and isinstance(column_profile.max, (int, float)):
            payload.setdefault("min_value", column_profile.min)
            payload.setdefault("max_value", column_profile.max)
            return payload
        return None

    # ------------------------------------------------------------------ private

    def __loadData(self, input_config: dict) -> pl.LazyFrame:
        """
        private
        Loads the input data through the connector factory as a LazyFrame
        (eager frames from stubbed/legacy connectors are normalized).
        """
        connector = connectorFactory.get_connector(input_config["type"], input_config)
        return toLazy(connector.load(input_config))

    @staticmethod
    def __profileStage(lf, sample_size):
        """
        private
        Runs the profiling stage, on a deterministic systematic sample when
        sample_size is set and the dataset is larger. Returns the profile and
        the FULL dataset row count (the profile's own row_count counts the
        rows the statistics describe).
        """
        if sample_size is None:
            profile = profilingEngine().profileData(lf)
            return profile, profile.row_count

        total_rows = collectStreaming(lf.select(pl.len())).item()
        if total_rows <= sample_size:
            profile = profilingEngine().profileData(lf)
            return profile, profile.row_count

        stride = -(-total_rows // sample_size)          # ceil division
        profile = profilingEngine().profileData(lf.gather_every(stride))
        profile.sampled = True
        profile.sample_size = profile.row_count
        profile.total_row_count = total_rows
        return profile, total_rows

    @staticmethod
    def __sampleForInference(lf: pl.LazyFrame, row_count: int, sample_size: int = 1000) -> pl.DataFrame:
        """
        private
        Collects a deterministic systematic sample (every k-th row) for the
        inference stages, which are documented to work on ~1000 sampled rows.
        """
        stride = max(row_count // sample_size, 1) if row_count else 1
        return collectStreaming(lf.gather_every(stride).limit(sample_size))

    @staticmethod
    def __datasetName(ctx, input_config: dict) -> str:
        """
        private
        Derives a display name for the dataset: the input file's base name, or
        the project name for non-file sources.
        """
        return os.path.basename(input_config.get("file_path") or "") or ctx.projectName

    def __recordRun(self, ctx, input_config: dict, status: fileStatus,
                    row_count: int = None, column_count: int = None,
                    duration_s: float = None, error: DQEngineError = None) -> None:
        """
        private
        Writes the run into the processed_files history. A failure while
        recording must never mask the pipeline outcome, so it is logged at
        WARNING and swallowed.
        """
        source_path = input_config.get("file_path") or input_config.get("connection_uri") or ""
        file_name = os.path.basename(source_path) or None
        extension = (os.path.splitext(file_name)[1].lstrip(".") or None) if file_name else None
        try:
            self._repository.logProcessedFile({
                "id": str(uuid.uuid4()),
                "run_id": ctx.runId,
                "client_name": ctx.clientName,
                "file_path": source_path or None,
                "sheet_name": input_config.get("sheet_name"),
                "extension": extension,
                "file_name": file_name,
                "status": status.value,
                "error_code": error.error_code if error is not None else None,
                "error_msg": str(error) if error is not None else None,
                "rowCount": row_count,
                "columnCount": column_count,
                "execution_time_s": duration_s,
            })
        except Exception as e:
            _logger.warning(f"Failed to record the run in the history database: {e}")

    def __previousScore(self, ctx) -> dict:
        """
        private
        Fetches the project's most recent recorded score for the "vs previous
        run" comparison. Trend lookups are a nicety: a broken metadata DB
        logs a WARNING and the audit renders without the comparison.
        """
        try:
            return self._repository.getPreviousScore(ctx.clientName, ctx.projectName, ctx.runId)
        except Exception as e:
            _logger.warning(f"Failed to look up the previous score: {e}")
            return None

    def __recordScore(self, ctx, dataset_name: str, score, stage_timings: dict = None) -> None:
        """
        private
        Records the audit's score in run_scores for trend analysis. Same
        posture as run recording: a broken metadata DB logs a WARNING and
        never masks the pipeline outcome.
        """
        try:
            self._repository.logRunScore({
                "id": str(uuid.uuid4()),
                "run_id": ctx.runId,
                "client_name": ctx.clientName,
                "project_name": ctx.projectName,
                "dataset_name": dataset_name,
                "overall_score": float(score.overall_score),
                "grade": score.grade,
                "dimension_scores": json.dumps({
                    dimension: ds.score for dimension, ds in score.dimension_scores.items()
                }),
                "stage_timings": json.dumps(stage_timings) if stage_timings else None,
                "scored_at": score.scored_at,
            })
        except Exception as e:
            _logger.warning(f"Failed to record the run score in the history database: {e}")

    def __recordFailure(self, ctx, input_config: dict, error: DQEngineError,
                        row_count: int = None, column_count: int = None,
                        duration_s: float = None) -> None:
        """
        private
        Records a failed run: one row in the errors table and one FAILURE row
        in the processed_files table. Recording problems are logged and
        swallowed — the original pipeline error is what surfaces.
        """
        try:
            self._repository.logError({
                "id": str(uuid.uuid4()),
                "run_id": ctx.runId,
                "client_name": ctx.clientName,
                "error_code": error.error_code,
                "error_msg": str(error),
            })
        except Exception as e:
            _logger.warning(f"Failed to record the error in the history database: {e}")
        self.__recordRun(ctx, input_config, fileStatus.FAILURE,
                         row_count=row_count, column_count=column_count,
                         duration_s=duration_s, error=error)
