# DQ Engine

[![CI](../../actions/workflows/ci.yml/badge.svg)](../../actions/workflows/ci.yml)

A modular data quality framework for tabular data: profile a dataset, infer
its schema, validate it against a rule set, score the result, generate
actionable recommendations, and produce a self-contained HTML report — from
the command line, against CSV, Parquet, NDJSON, Excel or SQLite sources.

```
dq-engine audit acme --project demo
```

produces `data_quality_report_<run-id>.html` with a completeness/validity/
uniqueness/schema/consistency/timeliness breakdown, per-rule and per-column
results, and prioritized fix recommendations.

## Contents

- [Installation](#installation)
- [Core concepts](#core-concepts)
- [Quick start](#quick-start)
- [CLI reference](#cli-reference)
- [Exit codes](#exit-codes)
- [Configuring input data (`config.json`)](#configuring-input-data-configjson)
- [Configuring rules (`rules.yaml`)](#configuring-rules-rulesyaml)
- [What each report contains](#what-each-report-contains)
- [Architecture](#architecture)
- [Development](#development)

Operating it unattended? See the [operations runbook](docs/RUNBOOK.md) and
the [notification patterns](docs/notifications.md); the security posture is
in [SECURITY.md](SECURITY.md).

## Installation

Requires Python ≥ 3.10.

```
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -e .
```

This installs the pinned runtime dependencies (`polars`, `typer`, `openpyxl`,
`PyYAML`, `connectorx`, `pyarrow`, `fastexcel`) and registers
the `dq-engine` console script. For development, also install the test
dependencies:

```
pip install -e ".[dev]"
```

You can then run the CLI either as `dq-engine <command>` or as
`python -m source.cli.main <command>`.

## Core concepts

| Concept | What it is |
|---|---|
| **Context** | A registered project: client name, project name, working/input/output directories, and the path to its rules file. Created once with `init`, then selected by every later command. |
| **Run** | Each `audit`/`profile` invocation gets a fresh run id and its own report file; every run (success or failure) is recorded in the metadata database and visible via `history`. |
| **Metadata database** | A small SQLite database, separate from your data, holding contexts and run history. Lives in a stable per-user location and is created automatically — no need to run anything before `init`. |
| **Pipeline** | The engine sequence — load → profile → infer schema → infer semantic types & constraints → validate → score → recommend → report — implemented once in `AuditPipeline` and reused by both `audit` and `profile`. |

## Quick start

**1. Initialize a project.** This registers a context and creates the
working/input/output directories.

```
dq-engine init ^
    --clientname acme --projectname demo ^
    --workingdir C:\dq\demo --inputdir C:\dq\demo\input --outputdir C:\dq\demo\output ^
    --rulesconfig C:\dq\demo\rules.yaml
```

**2. Describe your data.** Put a `config.json` in the input directory (see
[Configuring input data](#configuring-input-data-configjson)):

```json
{ "type": "csv", "file_path": "C:/dq/demo/input/customers.csv" }
```

**3. Write your rules.** Put `rules.yaml` at the path passed to `--rulesconfig`
(see [Configuring rules](#configuring-rules-rulesyaml)):

```yaml
rules:
  - rule_name: not_null
    column_id: email
    threshold: 0.99
```

**4. Run it.**

```
dq-engine audit acme --project demo
dq-engine profile acme --project demo
dq-engine rules suggest acme --project demo    # bootstrap a rules.yaml
dq-engine history --clientname acme --historytype PROCESSED_FILE
```

The [`examples/`](examples/) folder has ready-to-copy config and rules files,
kept in sync with the engine by the test suite.

## CLI reference

### `init` — register a project

```
dq-engine init --clientname NAME --projectname NAME
                --workingdir PATH --inputdir PATH --outputdir PATH
                --rulesconfig PATH
```

- Creates the working, input and output directories (if missing).
- Verifies `--rulesconfig` parses as YAML.
- Registers the context in the metadata database.
- Every project name can be reused under the same client: `audit`/`profile`
  select which context to use by `--project` or `--run-id`.

Credentials never belong in project files: reference them from `config.json`
as `"env:VAR_NAME"` instead (see the sqlite row below and `SECURITY.md`).

### `audit CLIENT_NAME` — run the full pipeline

```
dq-engine audit CLIENT_NAME [--config-file PATH | -cf PATH]
                             [--project NAME | -p NAME] [--run-id ID]
                             [--fail-under SCORE] [--sample-size N]
                             [--backend polars|duckdb] [--redact]
```

Runs load → profile → schema/semantic-type/constraint inference → rule
validation → scoring → recommendations → HTML report. Each run writes three
files into the context's output directory, all named by its run id:

- `data_quality_report_<run-id>.html` — the human-readable report.
- `data_quality_report_<run-id>.json` — the same results machine-readable:
  the full audit result (scores, per-rule outcomes with their columns,
  recommendations, profile, inferred schema, constraints) plus a
  `schema_version` field, for dashboards and pipeline consumers.
- `log_<run-id>.json` — every log record of the run as JSON Lines (one JSON
  object per line: timestamp, level, logger, run id, message, and the
  traceback when an error was logged). A shared rotating `dq_engine.log`
  holds the same records in plain text across runs.

`--config-file` defaults to `config.json`, resolved relative to the context's
input directory unless given as an absolute/existing path.

Context selection: `--run-id` (exact match) takes precedence, then
`--project` (must match exactly one context), and if neither is given you get
an interactive numbered prompt — so the command is scriptable without a TTY.

`--sample-size N` computes the profiling statistics on a deterministic
systematic sample of ~N rows (every k-th row) — useful when exact statistics
aren't needed on a very large dataset. Validation always runs on the full
data. Sampled reports carry a banner and mark distinct/unique counts as
approximate; rates (null %, outlier rate) transfer to the full dataset.

`--backend duckdb` runs the validation stage on DuckDB (SQL over the loaded
data) instead of polars — it supports the rate rules only (`not_null`,
`regex`, `allowed_values`, `range`, `min_length`, `max_length`, `unique`,
`unique_combination`, `duplicate_rate_below`) and requires the optional
dependency (`pip install "dq-engine[duckdb]"`). A rules file using anything
else is rejected up front with a clear message. Note the regex dialect
differs (DuckDB uses RE2, polars uses Rust's regex crate); the common subset
behaves identically. Both backends are verified to produce identical rule
outcomes by the test suite.

`--redact` suppresses raw data values in the report and JSON outputs — a
min on an email column *is* a customer email. Aggregates (counts, null %,
mean, std) stay; scores are computed from the real statistics either way.
See `SECURITY.md` for the full posture.

`--fail-under SCORE` turns the audit into a quality gate: when the overall
score (0–100) is below the gate, the command exits with code 3 *after*
writing all reports and recording the run — so a scheduler or CI job can
fail the pipeline on bad data while the artifacts remain available for
diagnosis. See [Exit codes](#exit-codes).

### `profile CLIENT_NAME` — profiling only

```
dq-engine profile CLIENT_NAME [--config-file PATH | -cf PATH]
                               [--project NAME | -p NAME] [--run-id ID]
                               [--sample-size N] [--redact]
```

Same context/config resolution as `audit`, but only loads and profiles the
data (no rule validation), writing `data_profiling_report_<run-id>.html` and
the same per-run `log_<run-id>.json`. Useful for exploring a new dataset
before writing rules for it.

### `rules suggest CLIENT_NAME` — bootstrap a rules file

```
dq-engine rules suggest CLIENT_NAME [--config-file PATH | -cf PATH]
                                     [--project NAME | -p NAME] [--run-id ID]
                                     [--output PATH | -o PATH] [--force]
```

Profiles the dataset, infers its schema and semantic types, and writes the
recommendation engine's suggested rules (`not_null` for gappy columns,
`range` with Tukey-fence bounds for outlier-prone numerics, `type_castable`
for stringly-typed columns, `regex` for detected semantic types like emails)
as a ready-to-load `rules.suggested.yaml` in the context's input directory.
Every emitted rule is guaranteed to parse; a header comment reminds you to
review thresholds before adopting. This is the onboarding path: suggest,
review, then point `--rulesconfig` at the file.

### `history` — inspect past runs

```
dq-engine history --clientname NAME --historytype PROCESSED_FILE|ERROR
dq-engine history --clientname NAME --trend [--project NAME]
```

`PROCESSED_FILE` lists every `audit`/`profile` run (file, status, error code,
row/column counts, duration), grouped by run id. `ERROR` lists the errors
recorded for failed runs. Every `audit`/`profile` invocation — success or
failure — is recorded automatically; there is nothing extra to enable.

`--trend` shows the score evolution per project instead: one line per
successful audit (timestamp, run id, score, grade) with the delta against
the previous audit. The audit report itself also shows a "vs previous run"
comparison (overall and per-dimension deltas), and the JSON results carry
`previous_run_id`/`previous_overall_score`/`score_delta`.

### `prune CLIENT_NAME` — retention for the metadata database

```
dq-engine prune CLIENT_NAME [--keep-days N] [--keep-runs N] [--dry-run]
```

Under scheduled daily audits the history tables grow unbounded; `prune`
deletes old runs from the metadata database (at least one criterion is
required — a run is kept when it satisfies every given one). Only metadata
rows are deleted (`processed_files`, `errors`, `run_scores`, …); report and
log files in the output directories are never touched. `--dry-run` reports
what would go without deleting.

### Metadata database location

Contexts and history live in `DQEngine.db`, at a stable per-user location
(`%LOCALAPPDATA%\DQEngine` on Windows, `~/.local/share/DQEngine` elsewhere),
independent of the current working directory. Override it with the
`DQ_ENGINE_DB` environment variable (handy for tests or per-environment
isolation).

**Shared team metadata:** point `DQ_ENGINE_DB` at a PostgreSQL DSN
(`postgresql://user:pass@host/db`) and install the extra
(`pip install "dq-engine[postgres]"`) — every analyst and every scheduled
run then shares one set of contexts, run history and score trends. The
schema is created lazily on first use, same as SQLite; the repository suite
runs against a real Postgres in CI.

### Exit codes

Every command follows one exit-code contract, so schedulers and CI jobs can
react without parsing output:

| Code | Meaning | Typical causes |
|---|---|---|
| 0 | Success | Audit/profile completed; gate passed or not set |
| 1 | Engine/runtime error | Unreadable data file, connector failure, unexpected exception |
| 2 | Configuration / usage error | Bad or missing `config.json`/`rules.yaml`, unknown context, invalid CLI flags |
| 3 | Quality gate failed | `audit --fail-under` was set and the overall score is below it |

Codes 1 and 2 separate "the tool broke" from "the invocation is fixable by
the user"; code 3 means the audit itself worked and the *data* is the
problem — reports and history are written as usual. The
[runbook](docs/RUNBOOK.md) maps each code to an operator action, and
[notifications.md](docs/notifications.md) shows complete webhook wrappers
keyed on them.

## Configuring input data (`config.json`)

One JSON object, `type` plus the fields for that type:

| `type` | Required fields | Optional fields |
|---|---|---|
| `csv` | `file_path` | `separator` (default `,`), `hasheader` (default `true`) |
| `parquet` | `file_path` | — |
| `ndjson` (alias `jsonl`) | `file_path` | — |
| `excel` | `file_path` | `sheet_name` (defaults to the first sheet), `hasheader`, `cell_range` (e.g. `"A1:D100"`) |
| `sqlite` | `connection_uri`, `query` | — |

For `sqlite`, `connection_uri` is a `sqlite://` URI, e.g.
`sqlite://C:/data/sales.db` on Windows; `query` is the `SELECT` that produces
the dataset to audit.

Any `connection_uri` may be a **credential reference** of the form
`"env:VAR_NAME"`: the value is read from that environment variable when the
data is loaded, so real connection strings never sit in `config.json`. A
missing variable fails immediately with `E027` (exit code 2), naming the
variable and never echoing any value.

The legacy field names `delimiter` and `has_header` are still accepted and
silently remapped to `separator`/`hasheader`. Config problems (missing file,
wrong type, missing required field) fail immediately with a clear
`ConfigLoadError`, before any data is loaded.

See [`examples/config.csv.json`](examples/config.csv.json) and
[`examples/config.sqlite.json`](examples/config.sqlite.json) for full
examples.

## Configuring rules (`rules.yaml`)

A single top-level `rules` list. Each entry has a `rule_name` and exactly that
rule's parameters — nothing more, nothing less. Rules are parsed and
validated **when the config is loaded**, so an unknown rule name, a
missing/extra parameter, or a rule that isn't implemented fails immediately
with a message naming the rule, its index and the file — never mid-audit.

Rate-based rules take a `threshold` between 0 and 1: the rule passes when at
least that share of rows is valid.

Every rule additionally accepts two optional keys: `severity`
(`critical`/`high`/`medium`/`low`, default `medium`) — presentational only
(report ordering and the JSON payload, so wrappers can page on failed
critical rules), never part of the score — and `weight` (a number > 0,
default `1.0`), which scales the rule's contribution to its dimension's
score as a weighted average.

| Rule | Dimension | Parameters |
|---|---|---|
| `not_null` | completeness | `column_id`, `threshold` |
| `regex` | validity | `column_id`, `regex_pattern`, `threshold` |
| `allowed_values` | validity | `column_id`, `allowed_values`, `threshold` |
| `range` | validity | `column_id`, `min_value`, `max_value`, `threshold` |
| `min_length` | validity | `column_id`, `min_length`, `threshold` |
| `max_length` | validity | `column_id`, `max_length`, `threshold` |
| `parseable_date` | validity | `column_id`, `date_format`, `threshold` |
| `type_castable` | validity | `column_id`, `data_type`, `threshold` |
| `unique` | uniqueness | `column_id`, `threshold` |
| `unique_combination` | uniqueness | `column_ids`, `threshold` |
| `duplicate_rate_below` | uniqueness | `column_id`, `threshold` |
| `schema_required_cols` | schema | `column_ids` |
| `type_check` | schema | `column_id`, `expected_type` |
| `column_not_in_schema` | schema | `column_id` |
| `column_order_check` | schema | `column_id`, `expected_order` |
| `cross_column_consistency` | consistency | `column_ids`, `threshold`, `consistency_rule` |
| `data_freshness` | timeliness | `column_id`, `threshold` |
| `data_latency` | timeliness | `column_id`, `max_age_days`, `threshold` |

`cross_column_consistency` takes a safe one-comparison expression, e.g.
`"end_date >= start_date"`, `"total >= subtotal"`, `"ship_date <= order_date
+ 30"`, `"status != 'unknown'"` — column vs column/number/quoted-string with
an optional numeric offset, operators `>= <= > < == !=`. Every referenced
column must be listed in `column_ids`; bad grammar fails at load time, and a
row with a null on either side counts as a failure. Arbitrary Python is
deliberately not accepted.

`data_latency` counts a row valid when `now − column ≤ max_age_days`
(unparseable timestamps are invalid); `threshold` keeps its usual meaning.
Contrast with `data_freshness`, which checks only the newest row's age.

Not yet implemented (rejected at load time, so you find out immediately if
you write one): `cross_table_consistency` — planned; it requires multi-source
configuration that `config.json` cannot express yet. `custom_rule` takes a
Python callable and can only be used programmatically against
`AuditPipeline`/`polars_validator` directly, not from a YAML file.

Example:

```yaml
rules:
  - rule_name: not_null
    column_id: customer_email
    threshold: 0.99

  - rule_name: regex
    column_id: customer_email
    regex_pattern: "^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}$"
    threshold: 0.95

  - rule_name: unique
    column_id: order_id
    threshold: 1.0

  - rule_name: schema_required_cols
    column_ids: [order_id, customer_email, amount, order_date]
```

See [`examples/rules.yaml`](examples/rules.yaml) for a fully annotated file.

## What each report contains

**`audit` report** (`data_quality_report_<run-id>.html`):
- Overall data quality score and letter grade, weighted across validation
  (60%), profiling (25%) and inference (15%) by default.
- Per-dimension scores (completeness, validity, uniqueness, schema,
  consistency, timeliness, custom).
- Per-rule results table, with the column each rule was evaluated on.
- Column quality: inferred type, confidence, semantic type (e.g. EMAIL, URL,
  IPV4, UUID, PHONE) when detected, and null-like-value flags.
- Profiling statistics per column (nulls, distinct count, mean/std/quantiles
  for numeric columns, outlier counts via z-score).
- Prioritized recommendations, grouped by column where applicable, each with
  severity and — where relevant — a suggested rule you could add.

**`profile` report** (`data_profiling_report_<run-id>.html`): the profiling
statistics and completeness sections only — no rules or scoring, so it works
before you've written a single rule.

Both reports are self-contained HTML (no external requests, no build step) —
open the file directly in a browser.

## Architecture

```
source/
  cli/            Typer commands (audit, profile, init, history) — thin
                   wrappers around the pipeline; context loading & selection.
  core/
    pipeline/      AuditPipeline: owns the load -> profile -> infer ->
                   validate -> score -> recommend -> report sequence and
                   records every run in the metadata database.
    profiling_engine/      Column/dataset statistics -> DatasetProfile.
    inference_engine/      Schema, semantic type & constraint inference
                            -> InferredColumn.
    validation_engine/     Rule model (RuleSpec/Rule/parseRules) and the
                            polars validation backend -> ValidationResults.
    scoring_engine/        Compiles validation/profiling/inference results
                            into a single weighted score -> dataQualityScore.
    recommendation_engine/ Turns failed rules / profile anomalies / low
                            inference confidence into prioritized fixes.
  reporting/       Self-contained HTML report generators.
  bootstrap/
    connectors/     CSV / Excel / SQLite data loaders behind one interface.
    config/         Rules-file loading and context lookup.
  helpers/          MetadataRepository (contexts + run history, one SQLite
                    db), file manager, secrets, centralized error hierarchy.
```

Every stage returns a typed dataclass (`DatasetProfile`, `InferredColumn`,
`ValidationResults`, `dataQualityScore`, `recommendationReport`, ...), so the
pipeline can be driven headlessly — outside the CLI — for programmatic use,
scheduling, or tests.

`PROJECT_REVIEW.md` documents the design review this codebase went through
and the fixes applied at each pass, if you want the detailed history behind
these choices.

## Development

Tests are `unittest.TestCase`s named `*_utest.py`, mirroring `source/` under
`tests/`; `pyproject.toml` configures plain `pytest` to discover them.

```
pip install -e ".[dev]"
pytest -q
```

The suite (500+ tests) runs in a few seconds and covers every engine, the
CLI wiring, and the example config/rules files.

CI (GitHub Actions) runs the suite on Linux and Windows across Python
3.10–3.13 with a coverage floor, plus `ruff check .` and `mypy` (scoped to
the typed contract modules — see `[tool.mypy]` in `pyproject.toml`). Run all
three locally before pushing:

```
pytest --cov=source --cov-fail-under=86
ruff check .
mypy
```

Useful environment variable while testing or exploring: set `DQ_ENGINE_DB` to
a temp path so the metadata database used by `init`/`audit`/`history` doesn't
touch your real per-user database.

### Releasing

1. Bump `version` in `pyproject.toml` and move the `Unreleased` section of
   `CHANGELOG.md` under the new version heading (with the date).
2. Commit, then tag and push: `git tag vX.Y.Z && git push origin vX.Y.Z`.
3. The `Release` workflow verifies the tag matches the pyproject version,
   runs the suite, builds the wheel + sdist and publishes a GitHub release
   with that CHANGELOG section as its notes. (PyPI publishing is a commented
   one-step addition in `.github/workflows/release.yml`.)
