"""
Keeps the benchmark harness from rotting: generates a tiny dataset and runs
every scenario through the real harness scripts. The 10M-row runs live in
benchmarks/ and CI's scheduled workflow, not here — this is only a smoke.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BENCH_DIR = os.path.join(REPO_ROOT, "benchmarks")
ROWS = 10_000


class TestBenchmarkHarness(unittest.TestCase):
    def test_generate_and_run_all_scenarios(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = os.path.join(tmp, "data")
            results = os.path.join(tmp, "results.ndjson")

            generated = subprocess.run(
                [sys.executable, os.path.join(BENCH_DIR, "generate_dataset.py"),
                 "--rows", str(ROWS), "--out-dir", data_dir],
                capture_output=True, text=True, timeout=300, cwd=REPO_ROOT,
            )
            self.assertEqual(generated.returncode, 0, generated.stderr)
            self.assertTrue(os.path.isfile(os.path.join(data_dir, f"bench_{ROWS}.csv")))
            self.assertTrue(os.path.isfile(os.path.join(data_dir, f"bench_{ROWS}.parquet")))

            ran = subprocess.run(
                [sys.executable, os.path.join(BENCH_DIR, "run_benchmarks.py"),
                 "--rows", str(ROWS), "--data-dir", data_dir, "--results", results],
                capture_output=True, text=True, timeout=600, cwd=REPO_ROOT,
            )
            self.assertEqual(ran.returncode, 0, ran.stderr + ran.stdout)

            with open(results) as f:
                records = [json.loads(line) for line in f if line.strip()]
            scenarios = {r["scenario"] for r in records}
            self.assertEqual(scenarios, {"full_audit_csv", "profile_only", "validate_only"})
            for record in records:
                self.assertGreater(record["seconds"], 0)
                self.assertGreater(record["peak_mb"], 0)
                self.assertEqual(record["rows"], ROWS)


if __name__ == "__main__":
    unittest.main()
