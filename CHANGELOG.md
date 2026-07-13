# Changelog

All notable changes to DQ Engine are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow
[Semantic Versioning](https://semver.org/) (pre-1.0: minor bumps may break).

## [Unreleased]

### Changed
- **Lazy/streaming execution.** Connectors now return polars LazyFrames
  (CSV/Parquet/NDJSON as true scans; Excel and SQLite wrap an eager load —
  documented limitation), profiling runs as one streaming aggregation pass,
  and all rate rules evaluate in one streaming pass. Peak memory now scales
  with distinct-value sets and numeric columns instead of dataset size
  (10M-row CSV benchmark: whole-dataset materialization eliminated;
  remaining peak is the exact-statistics floor — see
  `benchmarks/baseline.json`). Wall time on datasets that fit in RAM is
  moderately higher because each stage re-scans the source. **Breaking
  (programmatic API):** `abstractConnector.load()` returns `pl.LazyFrame`;
  `profilingEngine.profileData` and `polars_validator` accept DataFrame or
  LazyFrame. Profile statistic types are normalized (counts are numeric for
  every column dtype — `describe()` used to report strings for String/Date
  columns; temporal/string columns report min/max only). `unique_row_count`
  is computed over 64-bit row hashes (collision probability ~n²/2⁶⁵ —
  negligible for a profile statistic).

### Added
- Operations documentation: `docs/RUNBOOK.md` (exit-code actions, file/DB
  locations, slow-run diagnosis via stage timings, retention, upgrades,
  scheduling) and `docs/notifications.md` (complete bash + PowerShell
  webhook wrappers composing the gate, exit codes, JSON results and rule
  severities — no engine code needed).
- Per-stage timing: every audit records wall seconds per pipeline stage
  (load/profile/infer/validate/score/recommend/report/serialize) — in the
  JSON results, in `run_scores.stage_timings`, and as one INFO line per
  stage in the per-run log — so a slow run is diagnosable without a
  profiler.
- `--redact` on `audit` and `profile`: suppresses literal data values
  (min/quartiles/median/max and inferred value bounds) in the HTML and
  JSON outputs while scoring still uses real statistics; plus a
  `SECURITY.md` documenting the engine's posture (no network calls,
  credential references, PII in reports, safe rule expressions).
- Retention: `prune CLIENT_NAME --keep-days N / --keep-runs N [--dry-run]`
  deletes old runs from the metadata history tables (reports on disk are
  never touched), so scheduled daily audits don't grow the database
  unbounded.
- Score trends: `history --trend [--project NAME]` shows the per-project
  score evolution with deltas; audit reports gain a "vs previous run"
  comparison strip (overall + per-dimension) and the JSON results carry
  `previous_run_id`/`previous_overall_score`/`score_delta`.
- Shared team metadata: `DQ_ENGINE_DB` may be a `postgresql://` DSN
  (optional `postgres` extra) — contexts, run history and score trends are
  then shared across a team. SQLite stays the default; the schema is
  created lazily on either backend.
- Every successful audit records its score (overall, grade, per-dimension)
  in a new `run_scores` table — the substrate for score trends. Added via
  `CREATE TABLE IF NOT EXISTS`: existing metadata databases absorb it with
  no migration step.
- `rules suggest`: profiles the dataset and writes the recommendation
  engine's suggested rules as a ready-to-load starter `rules.yaml`
  (guaranteed to parse; `range` suggestions carry Tukey-fence bounds).
- `cross_column_consistency` is implemented: a safe one-comparison
  expression (`"end_date >= start_date"`, offsets and literals supported)
  compiled to a polars expression — never evaluated as Python — validated at
  load time, evaluated in the same streaming pass as every other rate rule.
- `data_latency` is implemented as a rate rule: a row is valid when
  `now − column ≤ max_age_days` (new required parameter `max_age_days`;
  safe to add since the rule was rejected at load until now).
  `cross_table_consistency` remains deferred: it presupposes a second data
  source, which the single-input `config.json` cannot express. Design
  sketch for later: a `reference` parameter holding a full input-config
  dict, loaded through the connector factory and evaluated as a left-join
  containment rate.
- Per-rule `severity` (`critical`/`high`/`medium`/`low`; presentational —
  report ordering and JSON payload, never part of the score) and `weight`
  (> 0; weighted average within the rule's dimension) as optional keys on
  every rule in `rules.yaml`. Legacy rule files score identically.
- `audit --backend duckdb`: a second validation backend running the rate
  rules as SQL over the loaded data (optional `duckdb` extra), proving the
  multi-backend `supports()/validate()` contract with a parity test suite.
  Warehouse push-down (running the same SQL where the data lives) is the
  natural next step on this seam.
- `--sample-size N` on `audit` and `profile`: profiling statistics computed
  on a deterministic systematic sample (validation always runs on the full
  data); sampled reports carry a banner and approximate-count caveats.
- CI: GitHub Actions test matrix (Linux + Windows × Python 3.10–3.13) with a
  coverage floor, `ruff` linting and a scoped strict `mypy` pass over the
  typed contract modules.
- Quality gate: `audit --fail-under <score>` exits with code 3 when the
  overall score is below the gate, after writing all reports and recording
  the run.
- Distinct exit codes documented in the README: 0 success, 1 engine error,
  2 configuration/usage error, 3 quality gate failed. Every
  `DQEngineError` subclass now carries its exit code.
- Connectors: Parquet (`"type": "parquet"`) and newline-delimited JSON
  (`"type": "ndjson"`, alias `"jsonl"`) sources.
- Credential references: any `connection_uri` in `config.json` may be
  `"env:VAR_NAME"`, resolved from the environment at load time. A missing
  variable fails with `E027` and exit code 2.
- Release process: tagged `v*` pushes build the wheel/sdist and publish a
  GitHub release with the matching CHANGELOG section as notes.

### Fixed
- The reporting module (and therefore the whole CLI) failed to import on
  Python 3.10/3.11 due to a backslash inside an f-string expression.

### Removed
- **Breaking (CLI):** `init --encrypt`, `--password` and
  `--environmentconfig` are gone, together with the Fernet file-encryption
  helper (`source/helpers/secrets.py`) and the `cryptography` dependency.
  The flow was write-only: nothing ever read the encrypted file back.
  Use `"env:VAR_NAME"` credential references instead. Error codes E005 and
  E006 are retired with it.

## [0.1.0] — 2026-07-11

Initial baseline: `init`/`audit`/`profile`/`history` CLI over CSV, Excel and
SQLite sources; profiling, schema/semantic-type/constraint inference, 16
validation rules with load-time config validation, scoring, recommendations;
self-contained HTML reports, machine-readable JSON results
(`schema_version: 1`) and per-run JSON-Lines logs; per-user SQLite metadata
store with run history. 544 tests.
