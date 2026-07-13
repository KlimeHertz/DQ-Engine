# Changelog

All notable changes to DQ Engine are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow
[Semantic Versioning](https://semver.org/) (pre-1.0: minor bumps may break).

## [Unreleased]

### Added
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
