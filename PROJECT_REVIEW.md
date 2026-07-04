# DQ Engine — Project Review

**Date:** 2026-07-03
**Scope:** full codebase (`source/` + `tests/`) — CLI, bootstrap (config, connectors), core engines (inference, profiling, validation, scoring, recommendation), helpers, logger.

The project has a solid vision — a modular data quality framework with pluggable validation backends, schema inference, profiling, scoring and recommendations — and the core engines are in decent shape with good test coverage (433 tests passing). However, **the CLI layer and persistence layer are currently non-functional**, several silent-failure patterns hide real errors, and a few pieces needed for a complete DQ framework (orchestration, reporting, per-column rule attribution) are missing.

---

## 1. Critical bugs (broken at runtime)

### 1.1 The CLI cannot start at all
- `source/cli/app.py:2` — `from commands import *` is not a valid import path (should be `source.cli.commands`). Even fixed, it is a **circular import**: `app.py` imports the commands at the top, each command module does `from source.cli.app import app`, but `app = typer.Typer()` is defined *after* the import line. Importing `app.py` raises immediately.
- `source/cli/main.py` is **empty** — there is no entry point (`app()` is never invoked anywhere).
- `source/cli/output.py` and `options.py` are empty; `audit`, `connectors`, `profile`, `reports`, `rules`, `validate_config` commands are empty stub classes — the pipeline cannot be run from the CLI.

**Fix:** define `app = typer.Typer()` in `app.py` *before* importing commands (or register commands lazily), fix the import path, and add `if __name__ == "__main__": app()` in `main.py` plus a console-script entry point.

### 1.2 Database is never connected — persistence layer always fails
- `source/helpers/persistance.py:50,89,128,150,171` and `source/cli/commands/init.py:52` — every caller does `SQLiteConnector("DQEngine.db")` then `execute_query(...)` **without calling `connect()`**. `execute_query` returns an `E014` errors object which is then either ignored (`setupDbTables`) or iterated over (raising `TypeError`). Net effect: **no tables are ever created, no history is ever written or read.**
- `source/cli/commands/init.py:55` — SQL syntax error: the `processed_files_metadata` DDL is missing its closing parenthesis (`... columnCount INTEGER"` → needs `)`). Would fail even with a connection.
- `source/helpers/persistance.py:61` — rows are accessed as `row["run_id"]` but `sqlite3` returns plain tuples. Needs `connection.row_factory = sqlite3.Row`.

**Fix:** make `SQLiteConnector` auto-connect (or a context manager), set `row_factory`, and stop ignoring returned error objects.

### 1.3 `history` command would crash even if persistence worked
- `source/cli/commands/history.py:32,44` — `getProcessedFilesHistory` returns a **list** of `{"run_id": ..., "files": [...]}` dicts, but the command calls `history.items()` (dict API) → `AttributeError`.
- `source/cli/commands/history.py:28,40` — `history.message` does not exist on the `errors` class (the attribute is `error_msg`).
- `ctx = context.getContextByClientName(clientName)` result is never used (and its own errors never checked).

### 1.4 CSV connector is broken with the pinned polars version
- `source/bootstrap/connectors/csv.py:21,35` — `pl.read_csv(..., sep=separator)`: polars 1.42 has no `sep` parameter (it is `separator`). **Every CSV read fails** and is swallowed into an `E019` error. There are no CSV tests, which is why this was never caught.

### 1.5 `inferSemanticTypes` is broken twice
- `source/core/inference_engine/inferance_engine.py:96` — inside the format loop, `inferedTypeAccuracy[column] = {schema_type: match_percentage}` **replaces the whole dict on each iteration**, so only the last pattern (`SEPARATED_LIST`) is ever kept and the best-match logic at line 102 is meaningless. It should accumulate: `inferedTypeAccuracy[column][schema_type] = ...`.
- `source/core/inference_engine/inferance_engine.py:98` — the `for schema_type, accuracy in inferedTypeAccuracy[column]` loop runs for **every** column, but non-String columns (and empty ones, due to the `continue` at line 91) were never added to the dict → `KeyError` → the whole method returns `E031` for any dataset containing a single non-string column.

### 1.6 `context.load()` has side effects and duplicates DB rows
- `source/cli/context.py:140-148` — `load()` constructs `context(...)` **without `loaded=True`**, so re-loading an existing context generates a fresh `runId`, recreates directories, overwrites `context.json` and **inserts a duplicate row into the `context` table** — then patches the `runId` afterwards. Loading must be side-effect-free.
- `source/cli/context.py:30-40` — when `loaded=True` is passed, `self.runId` and `self.result` are never initialized → `getResult()` / any `runId` access raises `AttributeError`.

### 1.7 `fileManager` methods are missing `@classmethod`
- `source/helpers/filemanager.py:30,42,55,67,79` — `deleteFile`, `createFile`, `createDirectory`, `deleteDirectory`, `listFiles` all take `cls` but lack the `@classmethod` decorator (only `moveFile` has it). Calling `fileManager.deleteFile(path)` binds `path` to `cls` and raises `TypeError: missing argument`.

### 1.8 Rule registry can hold only one rule per rule type
- `source/core/validation_engine/registry.py:99` — `self.rule_registry[rule_name] = rule` keys rules by name, so `not_null` on `email` and `not_null` on `id` **overwrite each other**. A real rules file will always have multiple rules of the same type on different columns. Key by a generated unique id (or store a list).
- `__checkRuleValidity` only rejects *unexpected* params; it never checks that **required** params are present (a `not_null` with no `column_id` passes validation and explodes later).

### 1.9 CLI `init` command issues
- `source/cli/commands/init.py:12` — the command function is named `__init__`, so the CLI command is literally called `__init__` (and shadows Python semantics for readers). Name it `init`.
- `source/cli/commands/init.py:19` — `password` is declared `typer.Option(...)` (required), so the `if encrypt and password is None` guard at line 31 is dead code, and users are forced to supply a password even with `--no-encrypt`. Make it `typer.Option(None)` — or better, prompt with `hide_input=True` (passing secrets as CLI args leaks them into shell history / process lists).
- Return values of `secrets.encryptFile` and `fileManager.moveFile` (both can be `errors`) are ignored.

---

## 2. Attention points (works, but fragile or misleading)

### 2.1 Error-handling strategy is easy to get wrong
The errors-as-return-values pattern (`Union[X, errors]`) requires an `isinstance` check at **every** call site. The codebase itself forgets this repeatedly (§1.2, §1.9) — an `errors` object silently flows into code expecting data. Consider either raising exceptions at layer boundaries, or a `Result` wrapper that fails loudly when unwrapped. At minimum: audit all call sites, and make `SQLiteConnector.execute_query` raise instead of returning an error object that gets iterated.

Also:
- `source/cli/context.py:125` returns `E015` (registered by the SQLite module as "Failed to execute database query") and `context.load` returns `E018` ("No record found…") for *any* exception — misleading codes in logs.
- `errors.py`'s docstring says "E2xx — Data quality / rules (reserved)" but the engines use E03x; the code-space convention has drifted.

### 2.2 SQLiteConnector design
`source/bootstrap/connectors/sqllite.py` — commits after every query including `SELECT`s; no `close()` on error paths; no context-manager support; the DB path `"DQEngine.db"` is hardcoded in five different files and resolves relative to the current working directory (running the CLI from a different folder silently creates a second empty database).

### 2.3 Validation engine
- **No per-rule error isolation**: a rule referencing a non-existent column raises `ColumnNotFoundError` inside the single `data.select(exprs)` call (`polars_validator.py:79`) and kills the entire validation run. Wrap each rule and convert failures into failed results instead.
- **Results don't carry `column_id`** (`polars_validator.py:27-34`): downstream, the scoring engine cannot attribute rule failures to columns, and the recommendation engine is forced to classify all validation findings as *global*. Adding `column_id` to the result struct would make per-column scoring/recommendations dramatically more useful — the single highest-leverage improvement in the core.
- `columnOrderCheck` (`polars_validator.py:136`) raises `ValueError` (uncaught) when the column is absent.
- `crossColumnConsistency`, `crossTableConsistency`, `dataLatency` are unimplemented and return `None`, which flows into `scalar_results` where `bool(None)` counts as a **failed** rule — an unimplemented rule silently degrades the score.
- `duckdb_validator.py` and `spark_validator.py` are **empty files**, yet the backend abstraction implies they exist; `requirements.txt` has neither `duckdb` nor `pyspark`.

### 2.4 Inference engine
- `self.samples = self.__sampleData()` (`inferance_engine.py:33`) is computed but **never used** — type inference always scans the full dataset, defeating the sampling optimization.
- `inferSchema` calls `profilingEngine().profileData(data)` (line 55) and **discards the result** — pure wasted computation on every call.
- The candidate priority loop (line 282) returns the *first* candidate above threshold in insertion order, so a `1/0` column is always `Int64`, never `Boolean` — worth documenting or reordering by specificity.

### 2.5 Profiling engine
- `unique_count` (`profiling_engine.py:35-38`) is the count of fully-unique *rows*, duplicated identically into every column — misleading next to per-column `distinct_count`. Either name it `unique_row_count` at table level or drop it.
- The stat-table format mixes types per column (polars `describe()` stringifies stats for non-numeric columns while the appended stats are floats) — every consumer needs defensive `float()` casts (the scoring engine already does). A per-column dict (`{col: {stat: value}}`) would be a friendlier contract.
- `z_scores` cached on the instance makes the engine stateful; `outliersCount` silently depends on `profileData` having been called first.

### 2.6 Secrets
- `source/helpers/secrets.py:17` — hardcoded static salt (the TODO acknowledges it). Generate a random salt per file and prepend it to the ciphertext.
- `encryptFile` overwrites the file in place — an interruption mid-write destroys the plaintext with no backup. Write to a temp file and atomically rename.

---

## 3. Improvements to become a complete DQ framework

### 3.1 Missing pieces (roadmap order)
1. **Orchestration** — there is no code path that runs the actual pipeline. An `audit` command should tie it together: connector → inference (optional) → profiling → validation → scoring → recommendations → report → history persistence. Every engine exists; nothing calls them in sequence.
2. **Report engine** — the scoring object was explicitly designed "to produce a data quality report", and the recommendation report complements it, but no module renders them (JSON export, HTML report, console summary). This is the natural next engine (`report_engine/`), consuming `dataQualityScore.toDict()` + `recommendationReport.toDict()`.
3. **Column attribution in validation results** (see §2.3) — prerequisite for column-level scoring/recommendations to reach their potential.
4. **Config-to-execution wiring** — `config_manager.loadRulesConfig()` returns rules, `registry.registerRules()` validates them, `validator.validate()` executes them, but nothing connects YAML → registry → validator. Also define and document the rules YAML schema (an example rules file in the repo would help users and tests).
5. **Score history & trends** — persist `dataQualityScore` per run (tables exist conceptually in `DQEngine.db`); expose "quality over time" per client/dataset. This is a key differentiator of DQ frameworks (like Great Expectations' data docs / Soda's checks history).
6. **More connectors** — Parquet and JSON are nearly free with polars; database sources beyond SQLite matter for real use. The `connectorFactory` returns objects with **incompatible interfaces** (loaders vs a DB connector) — define a common `read() -> pl.DataFrame` protocol.
7. **Lazy/large-data support** — validators materialize eagerly; polars `LazyFrame` scanning would let the framework handle files larger than memory.

### 3.2 Engineering hygiene
- **Packaging**: no `pyproject.toml`, no console-script entry point, imports assume running from repo root. `pip install -e .` should work and provide a `dqengine` command.
- **CI & tooling**: no linting (ruff would flag several of the bugs above, e.g. the missing `@classmethod`s and unused variables), no type checking (mypy would catch `history.items()` and `history.message`), no CI workflow, no coverage tracking.
- **Test gaps**: no tests for `csv.py` (§1.4 proves the cost), `conn_factory`, `registry`, the CLI commands (`init`, `history`, `app` wiring — §1.1–§1.3 would all have been caught), `inferSemanticTypes`/`inferConstraints` (§1.5), or `context.load` round-trips.
- **Naming consistency**: class names mix four styles (`config_manager`, `ExcelLoader`, `profilingEngine`, `InferenceEngine`, `polars_validator`); typos in module names will calcify into the public API — `persistance` → `persistence`, `sqllite` → `sqlite`, `inferance_engine` → `inference_engine`, `infered*` → `inferred*`. Rename now while nothing external depends on them.
- **Dead/empty files**: `main.py`, `output.py`, `options.py`, `validate_config.py`-style stubs, `validation_engine/__init__.py` (empty — should export the registry/backends like the other engines), `CLAUDE.md` (empty — fill with build/test commands and conventions), no `README.md`.
- **requirements.txt**: missing test/dev deps and the promised backend engines; consider splitting runtime vs dev requirements.

---

## 4. Quick-reference summary

| # | Severity | Where | Issue |
|---|----------|-------|-------|
| 1 | Critical | `cli/app.py`, `cli/main.py` | Broken/circular imports, no entry point — CLI cannot start |
| 2 | Critical | `helpers/persistance.py`, `cli/commands/init.py` | DB never connected; DDL syntax error; errors ignored — persistence dead |
| 3 | Critical | `cli/commands/history.py` | `.items()` on a list, non-existent `.message` attribute |
| 4 | Critical | `bootstrap/connectors/csv.py` | `sep=` kwarg doesn't exist in polars 1.42 — CSV reads always fail |
| 5 | Critical | `core/inference_engine/inferance_engine.py:96-102` | Semantic-type dict overwritten per pattern; KeyError on non-string columns |
| 6 | High | `cli/context.py` | `load()` re-creates context (new runId, duplicate DB row); `loaded=True` leaves object half-initialized |
| 7 | High | `helpers/filemanager.py` | Five methods take `cls` without `@classmethod` |
| 8 | High | `core/validation_engine/registry.py` | Rules keyed by name — one rule per type max; required params never checked |
| 9 | High | `backends/polars_validator.py` | No per-rule error isolation; no `column_id` in results; unimplemented rules count as failures |
| 10 | Medium | `bootstrap/connectors/sqllite.py` | No auto-connect/row_factory/context-manager; hardcoded relative DB path |
| 11 | Medium | `helpers/secrets.py` | Static salt; in-place file encryption; password on CLI |
| 12 | Medium | `core/inference_engine` | Sampling computed but unused; discarded profiling call |
| 13 | Medium | `core/profiling_engine` | Misleading `unique_count`; mixed-type stat table; stateful z-scores |
| 14 | Medium | project-wide | Errors-as-values silently ignored at multiple call sites |
| 15 | Low | project-wide | Naming inconsistencies & typos; empty stub files; no packaging/CI/README |

**Overall:** the engine core (profiling → inference → validation → scoring → recommendation) is architecturally sound and well-tested; the priority is fixing the CLI/persistence layer (items 1–3), the CSV and semantic-type bugs (4–5), then building the orchestration + report layer that turns these engines into an end-to-end framework.
