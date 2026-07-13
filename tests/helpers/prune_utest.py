import os
import shutil
import tempfile
import unittest
from unittest.mock import patch

from source.helpers.db_drivers import SQLiteDriver
from source.helpers.errors import HistoryPruneError
from source.helpers.metadata_repository import MetadataRepository


class PruneTestCase(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.repo = MetadataRepository(db_path=os.path.join(self.tmpdir, "meta.db"))
        self.repo.ensureSchema()
        self.driver = SQLiteDriver(self.repo.db_path)

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def seed_run(self, run_id, processed_at, client="client", with_error=True, with_score=True):
        self.driver.execute(
            "INSERT INTO processed_files (id, run_id, client_name, file_name, status, processed_at) "
            "VALUES (:id, :run_id, :client, :f, 'SUCCESS', :at)",
            {"id": f"pf-{run_id}", "run_id": run_id, "client": client,
             "f": "d.csv", "at": processed_at})
        if with_error:
            self.driver.execute(
                "INSERT INTO errors (id, run_id, client_name, error_code, error_msg) "
                "VALUES (:id, :run_id, :client, 'E000', 'x')",
                {"id": f"er-{run_id}", "run_id": run_id, "client": client})
        if with_score:
            self.driver.execute(
                "INSERT INTO run_scores (id, run_id, client_name, project_name, overall_score, "
                "grade, scored_at) VALUES (:id, :run_id, :client, 'proj', 80.0, 'B', :at)",
                {"id": f"sc-{run_id}", "run_id": run_id, "client": client, "at": processed_at})

    def remaining_run_ids(self, table="processed_files"):
        rows = self.driver.execute(f"SELECT run_id FROM {table} ORDER BY run_id")
        return [row["run_id"] for row in rows]


class TestPruneByCount(PruneTestCase):
    def test_keeps_the_newest_n_runs(self):
        for i, at in enumerate(["2026-07-01 10:00:00", "2026-07-02 10:00:00", "2026-07-03 10:00:00"]):
            self.seed_run(f"run-{i}", at)
        counts = self.repo.pruneHistory("client", keep_runs=2)
        self.assertEqual(counts["runs"], 1)
        self.assertEqual(self.remaining_run_ids(), ["run-1", "run-2"])

    def test_no_orphans_in_any_history_table(self):
        for i, at in enumerate(["2026-07-01 10:00:00", "2026-07-02 10:00:00"]):
            self.seed_run(f"run-{i}", at)
        self.repo.pruneHistory("client", keep_runs=1)
        for table in ("processed_files", "errors", "run_scores"):
            self.assertEqual(self.remaining_run_ids(table), ["run-1"], table)

    def test_other_clients_are_untouched(self):
        self.seed_run("mine", "2026-07-01 10:00:00")
        self.seed_run("theirs", "2026-07-01 10:00:00", client="other")
        self.repo.pruneHistory("client", keep_runs=0)
        self.assertEqual(self.remaining_run_ids(), ["theirs"])


class TestPruneByAge(PruneTestCase):
    def test_prunes_runs_older_than_keep_days(self):
        self.seed_run("ancient", "2020-01-01 10:00:00")
        self.seed_run("recent", "2099-01-01 10:00:00")
        counts = self.repo.pruneHistory("client", keep_days=30)
        self.assertEqual(counts["runs"], 1)
        self.assertEqual(self.remaining_run_ids(), ["recent"])

    def test_both_criteria_combine(self):
        # 3 recent runs + keep_runs=2 → the oldest recent one goes too
        self.seed_run("ancient", "2020-01-01 10:00:00")
        for i in range(3):
            self.seed_run(f"recent-{i}", f"2099-01-0{i + 1} 10:00:00")
        counts = self.repo.pruneHistory("client", keep_days=30, keep_runs=2)
        self.assertEqual(counts["runs"], 2)
        self.assertEqual(self.remaining_run_ids(), ["recent-1", "recent-2"])


class TestDryRunAndValidation(PruneTestCase):
    def test_dry_run_deletes_nothing_but_reports_counts(self):
        self.seed_run("run-0", "2026-07-01 10:00:00")
        self.seed_run("run-1", "2026-07-02 10:00:00")
        counts = self.repo.pruneHistory("client", keep_runs=1, dry_run=True)
        self.assertEqual(counts["runs"], 1)
        self.assertEqual(counts["processed_files"], 1)
        self.assertEqual(len(self.remaining_run_ids()), 2)

    def test_no_criterion_is_rejected(self):
        with self.assertRaises(HistoryPruneError):
            self.repo.pruneHistory("client")


class TestPruneCommand(PruneTestCase):
    def invoke(self, *args):
        from typer.testing import CliRunner

        import source.cli.commands  # noqa: F401
        from source.cli.app import app
        with patch.dict(os.environ, {"DQ_ENGINE_DB": self.repo.db_path}):
            return CliRunner().invoke(app, ["prune", "client", *args])

    def test_prune_via_cli(self):
        self.seed_run("run-0", "2026-07-01 10:00:00")
        self.seed_run("run-1", "2026-07-02 10:00:00")
        result = self.invoke("--keep-runs", "1")
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("1 run(s) deleted", result.output)
        self.assertEqual(self.remaining_run_ids(), ["run-1"])

    def test_dry_run_via_cli(self):
        self.seed_run("run-0", "2026-07-01 10:00:00")
        result = self.invoke("--keep-runs", "0", "--dry-run")
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("Dry run", result.output)
        self.assertEqual(len(self.remaining_run_ids()), 1)

    def test_missing_criteria_exits_2(self):
        result = self.invoke()
        self.assertEqual(result.exit_code, 2, result.output)


if __name__ == "__main__":
    unittest.main()
