"""
Times the engine's heavy paths against the generated benchmark dataset and
records one JSON line per scenario, so scale work never silently regresses.

    python benchmarks/generate_dataset.py --rows 10000000
    python benchmarks/run_benchmarks.py --rows 10000000
    python benchmarks/run_benchmarks.py --rows 10000000 --check

Scenarios (each run in its own subprocess so peak RSS is per-scenario):
  full_audit_csv   — AuditPipeline.run over the CSV
  profile_only     — profilingEngine.profileData over the loaded frame
  validate_only    — polars_validator.validate with the benchmark rule set

Results append to benchmarks/results.ndjson (gitignored):
  {"scenario", "rows", "seconds", "peak_mb", "git_sha", "date"}

--check compares seconds against benchmarks/baseline.json and fails (exit 1)
when any scenario exceeds baseline * 1.5 — generous, because CI runners are
noisy; the point is catching structural regressions, not 5% jitter.
"""
import argparse
import datetime
import json
import os
import resource
import subprocess
import sys
import tempfile
import time

BENCH_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(BENCH_DIR)
BASELINE_PATH = os.path.join(BENCH_DIR, "baseline.json")
RESULTS_PATH = os.path.join(BENCH_DIR, "results.ndjson")
SCENARIOS = ("full_audit_csv", "profile_only", "validate_only")

BENCH_RULES = [
    {"rule_name": "not_null", "column_id": "amount", "threshold": 0.95},
    {"rule_name": "not_null", "column_id": "email", "threshold": 0.95},
    {"rule_name": "unique", "column_id": "order_id", "threshold": 0.99},
    {"rule_name": "allowed_values", "column_id": "status", "threshold": 1.0,
     "allowed_values": ["new", "paid", "shipped", "returned", "cancelled"]},
    {"rule_name": "range", "column_id": "amount", "threshold": 0.99,
     "min_value": 0, "max_value": 1000},
    {"rule_name": "regex", "column_id": "email", "threshold": 0.95,
     "regex_pattern": r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$"},
    {"rule_name": "parseable_date", "column_id": "order_date", "threshold": 0.99,
     "date_format": "%Y-%m-%d"},
]


def _load_frame(csv_path: str):
    from source.bootstrap.connectors.conn_factory import connectorFactory
    return connectorFactory.get_connector("csv", {"file_path": csv_path}).load(
        {"file_path": csv_path})


def run_scenario(scenario: str, csv_path: str) -> float:
    """
    Executes one scenario in-process and returns its wall time in seconds.
    @param scenario : One of SCENARIOS.
    @param csv_path : Path of the benchmark CSV.
    @return : Elapsed seconds.
    """
    import yaml

    if scenario == "full_audit_csv":
        from types import SimpleNamespace

        from source.core.pipeline import AuditPipeline
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["DQ_ENGINE_DB"] = os.path.join(tmp, "meta.db")
            rules_file = os.path.join(tmp, "rules.yaml")
            with open(rules_file, "w") as f:
                yaml.dump({"rules": BENCH_RULES}, f)
            ctx = SimpleNamespace(
                runId="bench", clientName="bench", projectName="bench",
                workingDir=tmp, inputDir=tmp, outputDir=tmp, rulesConfig=rules_file,
            )
            started = time.perf_counter()
            AuditPipeline().run(ctx, {"type": "csv", "file_path": csv_path})
            return time.perf_counter() - started

    if scenario == "profile_only":
        from source.core.profiling_engine.profiling_engine import profilingEngine
        data = _load_frame(csv_path)
        started = time.perf_counter()
        profilingEngine().profileData(data)
        return time.perf_counter() - started

    if scenario == "validate_only":
        from source.core.validation_engine.backends.polars_validator import polars_validator
        from source.core.validation_engine.rules import parseRules
        rules = parseRules(BENCH_RULES, source="benchmarks")
        data = _load_frame(csv_path)
        started = time.perf_counter()
        polars_validator(data).validate(rules)
        return time.perf_counter() - started

    raise ValueError(f"unknown scenario '{scenario}'")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=10_000_000)
    parser.add_argument("--data-dir", default=os.path.join(BENCH_DIR, "data"))
    parser.add_argument("--check", action="store_true",
                        help="fail when a scenario exceeds baseline * 1.5")
    parser.add_argument("--results", default=RESULTS_PATH)
    parser.add_argument("--run-one", choices=SCENARIOS, help=argparse.SUPPRESS)
    args = parser.parse_args()

    csv_path = os.path.join(args.data_dir, f"bench_{args.rows}.csv")

    if args.run_one:
        # child mode: one scenario, emit a single JSON object on stdout
        seconds = run_scenario(args.run_one, csv_path)
        peak_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
        print(json.dumps({"scenario": args.run_one, "seconds": round(seconds, 3),
                          "peak_mb": round(peak_mb, 1)}))
        return 0

    if not os.path.isfile(csv_path):
        print(f"benchmark data not found: {csv_path}\n"
              f"generate it first: python benchmarks/generate_dataset.py --rows {args.rows}")
        return 2

    git_sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO_ROOT,
                             capture_output=True, text=True).stdout.strip() or "unknown"
    today = datetime.date.today().isoformat()

    results = []
    for scenario in SCENARIOS:
        completed = subprocess.run(
            [sys.executable, os.path.abspath(__file__), "--run-one", scenario,
             "--rows", str(args.rows), "--data-dir", args.data_dir],
            capture_output=True, text=True, cwd=REPO_ROOT,
        )
        if completed.returncode != 0:
            print(f"{scenario}: FAILED\n{completed.stderr}", file=sys.stderr)
            return 1
        record = json.loads(completed.stdout.strip().splitlines()[-1])
        record.update(rows=args.rows, git_sha=git_sha, date=today)
        results.append(record)
        print(f"{scenario:<18} {record['seconds']:>9.3f} s   peak {record['peak_mb']:>8.1f} MB")

    with open(args.results, "a") as f:
        for record in results:
            f.write(json.dumps(record) + "\n")

    if args.check:
        with open(BASELINE_PATH) as f:
            baseline = json.load(f)
        if baseline["rows"] != args.rows:
            print(f"baseline is for {baseline['rows']} rows, run used {args.rows} — not comparable")
            return 2
        failed = False
        for record in results:
            allowed = baseline["scenarios"][record["scenario"]]["seconds"] * 1.5
            if record["seconds"] > allowed:
                print(f"REGRESSION: {record['scenario']} took {record['seconds']:.1f}s "
                      f"(allowed {allowed:.1f}s = baseline * 1.5)")
                failed = True
        if failed:
            return 1
        print("--check passed: every scenario within baseline * 1.5")
    return 0


if __name__ == "__main__":
    sys.exit(main())
