"""
run_scores round-trip, driver-parametrized: the SQLite cases always run; the
same cases run against Postgres when DQ_ENGINE_TEST_PG_URI is set (CI runs
one job with a postgres service container).
"""
import os
import shutil
import sqlite3
import tempfile
import unittest

from source.helpers.metadata_repository import MetadataRepository

PG_URI = os.environ.get("DQ_ENGINE_TEST_PG_URI")


def score_row(run_id, score, scored_at, project="proj", client="client"):
    return {
        "id": f"id-{run_id}", "run_id": run_id, "client_name": client,
        "project_name": project, "dataset_name": "data.csv",
        "overall_score": score, "grade": "B",
        "dimension_scores": '{"completeness": 90.0}',
        "stage_timings": None, "scored_at": scored_at,
    }


class RunScoresContractMixin:
    """The behavior both drivers must satisfy. Subclasses provide self.repo."""

    def test_round_trip(self):
        self.repo.logRunScore(score_row("r1", 81.5, "2026-07-13T10:00:00"))
        rows = self.repo.getScoreHistory("client")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["run_id"], "r1")
        self.assertAlmostEqual(rows[0]["overall_score"], 81.5)
        self.assertEqual(rows[0]["grade"], "B")
        self.assertIn("completeness", rows[0]["dimension_scores"])

    def test_history_is_chronological(self):
        self.repo.logRunScore(score_row("r2", 70.0, "2026-07-13T11:00:00"))
        self.repo.logRunScore(score_row("r1", 80.0, "2026-07-13T10:00:00"))
        rows = self.repo.getScoreHistory("client")
        self.assertEqual([r["run_id"] for r in rows], ["r1", "r2"])

    def test_history_filters_by_project(self):
        self.repo.logRunScore(score_row("r1", 80.0, "2026-07-13T10:00:00", project="alpha"))
        self.repo.logRunScore(score_row("r2", 70.0, "2026-07-13T11:00:00", project="beta"))
        rows = self.repo.getScoreHistory("client", project_name="alpha")
        self.assertEqual([r["run_id"] for r in rows], ["r1"])

    def test_previous_score_excludes_the_current_run(self):
        self.repo.logRunScore(score_row("r1", 80.0, "2026-07-13T10:00:00"))
        self.repo.logRunScore(score_row("r2", 70.0, "2026-07-13T11:00:00"))
        previous = self.repo.getPreviousScore("client", "proj", before_run_id="r2")
        self.assertEqual(previous["run_id"], "r1")
        self.assertAlmostEqual(previous["overall_score"], 80.0)

    def test_previous_score_none_on_first_run(self):
        self.repo.logRunScore(score_row("r1", 80.0, "2026-07-13T10:00:00"))
        self.assertIsNone(self.repo.getPreviousScore("client", "proj", before_run_id="r1"))


class TestRunScoresSQLite(RunScoresContractMixin, unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.repo = MetadataRepository(db_path=os.path.join(self.tmpdir, "meta.db"))

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)


@unittest.skipUnless(PG_URI, "DQ_ENGINE_TEST_PG_URI not set")
class TestRunScoresPostgres(RunScoresContractMixin, unittest.TestCase):
    TABLES = ("context", "processed_files", "processed_files_metadata", "errors", "run_scores")

    def setUp(self):
        self.repo = MetadataRepository(db_path=PG_URI)
        # a clean slate per test: the schema is recreated lazily
        for table in self.TABLES:
            self.repo._driver.execute(f"DROP TABLE IF EXISTS {table}")
        self.repo._schema_ready = False

    def test_context_round_trip_on_postgres(self):
        self.repo.registerContext("c1", "client", "proj", "/w", "/i", "/o", "/r.yaml", "run-1")
        contexts = self.repo.loadContexts("client")
        self.assertEqual(len(contexts), 1)
        self.assertEqual(contexts[0]["project_name"], "proj")

    def test_processed_files_round_trip_on_postgres(self):
        self.repo.logProcessedFile({
            "id": "p1", "run_id": "r1", "client_name": "client", "file_path": "/d.csv",
            "sheet_name": None, "extension": "csv", "file_name": "d.csv",
            "status": "SUCCESS", "error_code": None, "error_msg": None,
            "rowCount": 10, "columnCount": 2, "execution_time_s": 0.5,
        })
        history = self.repo.getProcessedFilesHistory("client")
        self.assertEqual(history[0]["files"][0]["rowCount"], 10)


class TestExistingDatabaseCompat(unittest.TestCase):
    """A pre-run_scores metadata DB (real 0.1.0 schema, no run_scores table)
    absorbs the new table lazily — no migration step, old rows survive."""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.tmpdir, "meta.db")
        con = sqlite3.connect(self.db_path)
        con.execute("CREATE TABLE context (id TEXT PRIMARY KEY, client_name TEXT, "
                    "project_name TEXT, working_dir TEXT, input_dir TEXT, output_dir TEXT, "
                    "rules_config TEXT, run_id TEXT)")
        con.execute("INSERT INTO context VALUES ('old-id', 'client', 'proj', "
                    "'/w', '/i', '/o', '/r.yaml', 'old-run')")
        con.commit()
        con.close()

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_new_table_appears_and_old_rows_survive(self):
        repo = MetadataRepository(db_path=self.db_path)
        repo.logRunScore(score_row("r1", 80.0, "2026-07-13T10:00:00"))
        self.assertEqual(len(repo.getScoreHistory("client")), 1)
        contexts = repo.loadContexts("client")
        self.assertEqual(contexts[0]["run_id"], "old-run")


if __name__ == "__main__":
    unittest.main()
