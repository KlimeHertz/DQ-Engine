from enum import Enum

from source.helpers.db_drivers import driverFor
from source.helpers.db_path import getDatabasePath
from source.helpers.errors import (
    ContextLoadError,
    ContextRegistrationError,
    DQEngineError,
    ErrorLogError,
    ErrorsHistoryError,
    HistoryPruneError,
    ProcessedFileLogError,
    ProcessedFilesHistoryError,
    RunScoreLogError,
    ScoreHistoryError,
)
from source.logger import get_logger

_logger = get_logger("metadata")


class fileStatus(Enum):
    """
    Enum-like class to represent the status of a processed file.
    """
    SUCCESS = "SUCCESS"
    FAILURE = "FAILURE"
    PARTIAL = "PARTIAL"


# The complete schema of the engine metadata database. Every table lives here
# and nowhere else; the repository creates them lazily so no command depends
# on `init` having been run first.
_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS context "
    "(id TEXT PRIMARY KEY, client_name TEXT, project_name TEXT, working_dir TEXT, "
    "input_dir TEXT, output_dir TEXT, rules_config TEXT, run_id TEXT)",

    "CREATE TABLE IF NOT EXISTS processed_files "
    "(id TEXT PRIMARY KEY, run_id TEXT, client_name TEXT, file_path TEXT, sheet_name TEXT, "
    "extension TEXT, file_name TEXT, processed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, "
    "status TEXT, error_code TEXT, error_msg TEXT, rowCount INTEGER, columnCount INTEGER, "
    "execution_time_s REAL)",

    "CREATE TABLE IF NOT EXISTS processed_files_metadata "
    "(id TEXT PRIMARY KEY, run_id TEXT, client_name TEXT, file_path TEXT, sheet_name TEXT, "
    "extension TEXT, file_name TEXT, sheets TEXT, header TEXT, rowCount INTEGER, columnCount INTEGER)",

    "CREATE TABLE IF NOT EXISTS errors "
    "(id TEXT PRIMARY KEY, run_id TEXT, client_name TEXT, error_code TEXT, error_msg TEXT, "
    "occurred_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",

    # added post-0.1.0: additive CREATE TABLE IF NOT EXISTS, so existing user
    # databases absorb it with no migration step. dimension_scores and
    # stage_timings hold JSON text (portable across both drivers, no schema
    # churn when dimensions change).
    "CREATE TABLE IF NOT EXISTS run_scores "
    "(id TEXT PRIMARY KEY, run_id TEXT, client_name TEXT, project_name TEXT, "
    "dataset_name TEXT, overall_score REAL, grade TEXT, dimension_scores TEXT, "
    "stage_timings TEXT, scored_at TEXT)",
)


class MetadataRepository:
    """
    Single owner of the engine's metadata database: contexts and run history.
    All SQL against the metadata tables lives in this class; the
    SQLiteConnector in bootstrap/connectors is only a user-data source connector.

    The storage is a per-user SQLite file by default; pointing DQ_ENGINE_DB
    (or db_path) at a postgresql:// DSN selects the shared Postgres backend,
    so a team shares contexts and run history. Every statement is
    dialect-neutral; the drivers only adapt connections, paramstyle and row
    shape.

    @param db_path : Optional location — a metadata database file path or a
                     postgresql:// DSN; defaults to getDatabasePath().
    """

    def __init__(self, db_path: str = None):
        self.db_path = db_path or getDatabasePath()
        self._driver = driverFor(self.db_path)
        self._schema_ready = False

    def ensureSchema(self) -> None:
        """
        Creates every metadata table if it does not exist yet. Called lazily by
        every public method, so commands work against a fresh database without
        requiring `init` to have been run first.
        @raise DatabaseConnectionError : If the database cannot be opened.
        """
        for statement in _SCHEMA:
            self._driver.execute(statement)
        self._schema_ready = True

    def __execute(self, query: str, params=None) -> list:
        """
        private
        Ensures the schema, then runs one statement through the driver
        (fresh connection, commit + close per operation).
        @param query : The SQL query with :name placeholders.
        @param params : Optional named parameters.
        @return : The fetched rows as name-keyed dictionaries.
        """
        if not self._schema_ready:
            self.ensureSchema()
        return self._driver.execute(query, params)

    # ------------------------------------------------------------------ context

    def registerContext(self, id: str, client_name: str, project_name: str, working_dir: str,
                        input_dir: str, output_dir: str, rules_config: str, run_id: str) -> bool:
        """
        Registers a context in the database.
        @return : True if the registration succeeded.
        @raise ContextRegistrationError : If the insert fails.
        """
        try:
            self.__execute(
                "INSERT INTO context (id, client_name, project_name, working_dir, "
                "input_dir, output_dir, rules_config, run_id) "
                "VALUES (:id, :client_name, :project_name, :working_dir, "
                ":input_dir, :output_dir, :rules_config, :run_id)",
                {
                    "id": id, "client_name": client_name, "project_name": project_name,
                    "working_dir": working_dir, "input_dir": input_dir, "output_dir": output_dir,
                    "rules_config": rules_config, "run_id": run_id,
                },
            )
            return True
        except DQEngineError:
            raise
        except Exception as e:
            raise ContextRegistrationError(str(e)) from e

    def loadContexts(self, client_name: str) -> list[dict]:
        """
        Loads every stored context for a client.
        @param client_name : The name of the project owner.
        @return : A list of name-keyed row dictionaries (possibly empty).
        @raise ContextLoadError : If the query fails.
        """
        try:
            rows = self.__execute(
                "SELECT project_name, working_dir, input_dir, output_dir, rules_config, run_id "
                "FROM context WHERE client_name = :client_name",
                {"client_name": client_name},
            )
            return [dict(row) for row in rows]
        except DQEngineError:
            raise
        except Exception as e:
            raise ContextLoadError(str(e)) from e

    # ------------------------------------------------------------------ history writes

    def logProcessedFile(self, params: dict) -> bool:
        """
        Logs a processed file into the database.
        @param params : A dictionary containing details of the processed file.
        @return : True if the log was successful.
        @raise ProcessedFileLogError : If the insert fails.
        """
        try:
            self.__execute(
                "INSERT INTO processed_files (id, run_id, client_name, file_path, sheet_name, extension, file_name, "
                "status, error_code, error_msg, rowCount, columnCount, execution_time_s) "
                "VALUES (:id, :run_id, :client_name, :file_path, :sheet_name, :extension, :file_name, "
                ":status, :error_code, :error_msg, :rowCount, :columnCount, :execution_time_s)",
                params,
            )
            _logger.info(f"Logged processed file: {params.get('file_name')} with status: {params.get('status')}")
            return True
        except DQEngineError:
            raise
        except Exception as e:
            raise ProcessedFileLogError(str(e)) from e

    def logProcessedFileMetadata(self, params: dict) -> bool:
        """
        Logs metadata of a processed file into the database.
        @param params : A dictionary containing metadata details of the processed file.
        @return : True if the log was successful.
        @raise ProcessedFileLogError : If the insert fails.
        """
        try:
            self.__execute(
                "INSERT INTO processed_files_metadata (id, run_id, client_name, file_path, sheet_name, extension, "
                "file_name, sheets, header, rowCount, columnCount) "
                "VALUES (:id, :run_id, :client_name, :file_path, :sheet_name, :extension, :file_name, "
                ":sheets, :header, :rowCount, :columnCount)",
                params,
            )
            _logger.info(f"Logged metadata for processed file: {params.get('file_name')}")
            return True
        except DQEngineError:
            raise
        except Exception as e:
            raise ProcessedFileLogError(f"Failed to log processed file metadata: {e}") from e

    def logError(self, params: dict) -> bool:
        """
        Logs an error into the database.
        @param params : A dictionary containing details of the error.
        @return : True if the log was successful.
        @raise ErrorLogError : If the insert fails.
        """
        try:
            self.__execute(
                "INSERT INTO errors (id, run_id, client_name, error_code, error_msg) "
                "VALUES (:id, :run_id, :client_name, :error_code, :error_msg)",
                params,
            )
            _logger.info(f"Logged error: {params.get('error_code')} with message: {params.get('error_msg')}")
            return True
        except DQEngineError:
            raise
        except Exception as e:
            raise ErrorLogError(str(e)) from e

    def logRunScore(self, params: dict) -> bool:
        """
        Records one audit's score for trend analysis.
        @param params : id, run_id, client_name, project_name, dataset_name,
                        overall_score, grade, dimension_scores (JSON text),
                        stage_timings (JSON text or None), scored_at.
        @return : True if the insert succeeded.
        @raise RunScoreLogError : If the insert fails.
        """
        try:
            self.__execute(
                "INSERT INTO run_scores (id, run_id, client_name, project_name, dataset_name, "
                "overall_score, grade, dimension_scores, stage_timings, scored_at) "
                "VALUES (:id, :run_id, :client_name, :project_name, :dataset_name, "
                ":overall_score, :grade, :dimension_scores, :stage_timings, :scored_at)",
                params,
            )
            return True
        except DQEngineError:
            raise
        except Exception as e:
            raise RunScoreLogError(str(e)) from e

    def getScoreHistory(self, client_name: str, project_name: str = None) -> list[dict]:
        """
        Retrieves the score history of a client, chronological (oldest first).
        @param client_name : The name of the project owner.
        @param project_name : Optional project filter.
        @return : A list of name-keyed rows.
        @raise ScoreHistoryError : If the query fails.
        """
        try:
            if project_name is not None:
                return self.__execute(
                    "SELECT run_id, project_name, dataset_name, overall_score, grade, "
                    "dimension_scores, stage_timings, scored_at FROM run_scores "
                    "WHERE client_name = :client_name AND project_name = :project_name "
                    "ORDER BY scored_at ASC",
                    {"client_name": client_name, "project_name": project_name},
                )
            return self.__execute(
                "SELECT run_id, project_name, dataset_name, overall_score, grade, "
                "dimension_scores, stage_timings, scored_at FROM run_scores "
                "WHERE client_name = :client_name ORDER BY scored_at ASC",
                {"client_name": client_name},
            )
        except DQEngineError:
            raise
        except Exception as e:
            raise ScoreHistoryError(str(e)) from e

    def getPreviousScore(self, client_name: str, project_name: str, before_run_id: str) -> dict:
        """
        Retrieves the most recent recorded score of a project, excluding the
        given run — the comparison point for "vs previous run" deltas. Scores
        are only recorded for successful audits, so this is inherently the
        last SUCCESS.
        @param client_name : The name of the project owner.
        @param project_name : The project name.
        @param before_run_id : The current run to exclude.
        @return : The row dictionary, or None when there is no previous score.
        @raise ScoreHistoryError : If the query fails.
        """
        try:
            rows = self.__execute(
                "SELECT run_id, overall_score, grade, dimension_scores, scored_at "
                "FROM run_scores WHERE client_name = :client_name "
                "AND project_name = :project_name AND run_id != :before_run_id "
                "ORDER BY scored_at DESC LIMIT 1",
                {"client_name": client_name, "project_name": project_name,
                 "before_run_id": before_run_id},
            )
            return rows[0] if rows else None
        except DQEngineError:
            raise
        except Exception as e:
            raise ScoreHistoryError(str(e)) from e

    # tables holding per-run history; contexts are configuration, never pruned
    HISTORY_TABLES = ("processed_files", "processed_files_metadata", "errors", "run_scores")

    def pruneHistory(self, client_name: str, keep_days: int = None, keep_runs: int = None,
                     dry_run: bool = False) -> dict:
        """
        Deletes old run history for a client — metadata rows only, never
        report files on disk. A run is kept when it satisfies EVERY given
        retention criterion: newer than keep_days (last activity), and among
        the newest keep_runs runs. Contexts are configuration and are never
        pruned.

        @param client_name : The name of the project owner.
        @param keep_days : Keep runs whose last activity is at most this many
                           days old.
        @param keep_runs : Keep at most this many most-recent runs.
        @param dry_run : When True, nothing is deleted; the counts report
                         what would be.
        @return : {"runs": n, "<table>": rows_deleted_per_table...}.
        @raise HistoryPruneError : If no criterion is given or the pruning fails.
        """
        import datetime as _datetime

        if keep_days is None and keep_runs is None:
            raise HistoryPruneError("at least one of keep_days / keep_runs is required")
        try:
            # last activity per run, dialect-free: decided in Python
            activity = {}
            for row in self.__execute(
                    "SELECT run_id, MAX(processed_at) AS last_at FROM processed_files "
                    "WHERE client_name = :client_name GROUP BY run_id",
                    {"client_name": client_name}):
                activity[row["run_id"]] = str(row["last_at"])
            for row in self.__execute(
                    "SELECT run_id, MAX(scored_at) AS last_at FROM run_scores "
                    "WHERE client_name = :client_name GROUP BY run_id",
                    {"client_name": client_name}):
                last = str(row["last_at"])
                if row["run_id"] not in activity or last > activity[row["run_id"]]:
                    activity[row["run_id"]] = last

            ordered = sorted(activity, key=lambda run_id: activity[run_id], reverse=True)
            keep = set(ordered)
            if keep_runs is not None:
                keep &= set(ordered[:keep_runs])
            if keep_days is not None:
                cutoff = (_datetime.datetime.now() - _datetime.timedelta(days=keep_days)
                          ).strftime("%Y-%m-%d %H:%M:%S")
                keep &= {run_id for run_id in ordered if activity[run_id] >= cutoff}
            prune = [run_id for run_id in ordered if run_id not in keep]

            counts = {"runs": len(prune)}
            for table in self.HISTORY_TABLES:
                counts[table] = 0
            if not prune:
                return counts

            placeholders = ", ".join(f":r{i}" for i in range(len(prune)))
            params = {"client_name": client_name}
            params.update({f"r{i}": run_id for i, run_id in enumerate(prune)})
            for table in self.HISTORY_TABLES:
                rows = self.__execute(
                    f"SELECT COUNT(*) AS n FROM {table} "
                    f"WHERE client_name = :client_name AND run_id IN ({placeholders})",
                    params)
                counts[table] = rows[0]["n"]
                if not dry_run and counts[table]:
                    self.__execute(
                        f"DELETE FROM {table} "
                        f"WHERE client_name = :client_name AND run_id IN ({placeholders})",
                        params)
            return counts
        except DQEngineError:
            raise
        except Exception as e:
            raise HistoryPruneError(str(e)) from e

    # ------------------------------------------------------------------ history reads

    def getProcessedFilesHistory(self, client_name: str) -> list[dict]:
        """
        Retrieves the history of processed files for a client, grouped by run.
        @param client_name : The name of the project owner.
        @return : A list of {"run_id": ..., "files": [...]} dictionaries.
        @raise ProcessedFilesHistoryError : If the retrieval fails.
        """
        try:
            rows = self.__execute(
                "SELECT run_id, file_name, status, error_code, error_msg, "
                'rowCount AS "rowCount", columnCount AS "columnCount", execution_time_s '
                "FROM processed_files WHERE client_name = :client_name ORDER BY processed_at DESC",
                {"client_name": client_name},
            )
            history = {}
            for row in rows:
                history.setdefault(row["run_id"], []).append({
                    "file_name": row["file_name"],
                    "status": row["status"],
                    "error_code": row["error_code"],
                    "error_msg": row["error_msg"],
                    "rowCount": row["rowCount"],
                    "columnCount": row["columnCount"],
                    "execution_time_s": row["execution_time_s"],
                })
            return [{"run_id": run_id, "files": files} for run_id, files in history.items()]
        except DQEngineError:
            raise
        except Exception as e:
            raise ProcessedFilesHistoryError(str(e)) from e

    def getErrorsHistory(self, client_name: str) -> list[dict]:
        """
        Retrieves the history of errors for a client, grouped by run.
        @param client_name : The name of the project owner.
        @return : A list of {"run_id": ..., "errors": [...]} dictionaries.
        @raise ErrorsHistoryError : If the retrieval fails.
        """
        try:
            rows = self.__execute(
                "SELECT run_id, error_code, error_msg, occurred_at "
                "FROM errors WHERE client_name = :client_name ORDER BY occurred_at DESC",
                {"client_name": client_name},
            )
            history = {}
            for row in rows:
                history.setdefault(row["run_id"], []).append({
                    "error_code": row["error_code"],
                    "error_msg": row["error_msg"],
                    "occurred_at": row["occurred_at"],
                })
            return [{"run_id": run_id, "errors": run_errors} for run_id, run_errors in history.items()]
        except DQEngineError:
            raise
        except Exception as e:
            raise ErrorsHistoryError(str(e)) from e
