# DQ Engine — Project Review

**Date:** 2026-07-06
**Scope:** full codebase (`source/` + `tests/`) — CLI, bootstrap (config, connectors), core engines (profiling, inference, validation, scoring, recommendation), reporting, helpers, logger.
**Method:** full read of every source module, plus empirical verification: CLI startup was executed, the test suite was run (453 tests pass), and the polars-related claims below were reproduced against the pinned polars 1.42.0.

Since the previous review (2026-07-03) a lot has been fixed: the error-handling overhaul (exception hierarchy with central logging), `SQLiteConnector` connection handling and `row_factory`, the CSV `separator` parameter, `fileManager` decorators, the `history` command iteration, and the reporting layer are all in good shape now. The scoring, recommendation and reporting engines are well structured and well tested. What remains broken is concentrated in the CLI wiring, the sqlite data source, the semantic-type inference, and several rules that silently misreport.

> **Fix pass — 2026-07-06.** All Section 1 critical bugs except §1.7 (history wiring, which needs the pipeline refactor) have now been fixed and verified, plus §2.2. The whole test suite passes (453) and the CLI now starts (`python -m source.cli.main --help` lists `audit`, `history`, `init`, `profile`). Verification of the items previously tagged `(done)`:
> - **§1.2** — verified: the command is now named `init`, `password` is `Option(None, …)` so the guard works, and the context is created before the encrypt/move. I additionally cleaned up a leftover redundant `os.path.exists` double-check and an invalid `typer.Exit(message=…)` call (that kwarg does not exist) in the encrypt block.
> - **§1.3** — verified: `connectorx==0.4.5` is in `requirements.txt` and installed in the venv (`import connectorx` succeeds).
> - **§1.4 (first item)** — verified: the `DATE` regex no longer uses backreferences; all 20 `schemaFormats` patterns compile in polars' Rust engine.
> - Items fixed this pass: **§1.1, §1.4 (remaining two), §1.5, §1.6, §1.8, §1.9, §2.2** — each marked `(done)` inline below with the applied fix and how it was verified.

---

## 1. Critical bugs (verified broken at runtime)

### 1.1 The CLI cannot start — imports of modules that don't exist
(done) `source/cli/commands/__init__.py:1-9` imports `reports`, `rules` and `validate_config`, but the only modules in `source/cli/commands/` are `audit.py`, `history.py`, `init.py` and `profile.py`. Verified:

```
$ python -m source.cli.main --help
ImportError: cannot import name 'reports' from partially initialized module 'source.cli.commands'
```

Every command is unreachable. **Fix applied:** removed the three names from the import and `__all__`. Verified `python -m source.cli.main --help` now starts and lists all four commands.

### 1.2 `init` command: bad name, dead guard, wrong operation order
(done) - `source/cli/commands/init.py:12` — the command function is named `__init__`, so once 1.1 is fixed the registered CLI command gets a mangled name instead of `init`. Rename the function to `init`.
(done) - `source/cli/commands/init.py:20` — `password: str = typer.Option(...)` makes the password **required always**, so the `if encrypt and password is None` guard at line 32 is dead code and users must pass a password even with `--no-encrypt`. Use `typer.Option(None, hide_input=True, prompt=False)` and prompt only when `--encrypt` is set (passing secrets as CLI arguments also leaks them into shell history).
(done) - `source/cli/commands/init.py:36-43` — the encrypted file is moved into `inputDir` **before** the `context(...)` constructor creates that directory. `fileManager.moveFile` uses `os.rename` (`source/helpers/filemanager.py:29`), which fails if the destination directory does not exist (and also fails across drives — prefer `shutil.move`). Reorder: create the context first, then encrypt/move.

### 1.3 The sqlite data source can never load data
(done)`source/bootstrap/connectors/sqllite.py:32` — `pl.read_database_uri(...)` requires the `connectorx` package, which is **not installed and not in `requirements.txt`** (verified: `import connectorx` → `ModuleNotFoundError`). Every `audit`/`profile` run with `"type": "sqlite"` fails at load time. Additionally, `conn_factory.py:30` builds the connector with `params.get("file_path")`, but sqlite configs are validated to contain `connection_uri`/`query` only (`filemanager.py:164-169`), so `db_path` is always `None` — harmless today because `load()` ignores it, but it shows the class is conflating two roles (see §4.4). **Fix:** add `connectorx` to requirements, or read via `sqlite3` + `pl.DataFrame`.

### 1.4 `inferSemanticTypes` is broken three ways
(done) - `source/core/inference_engine/types.py:21` — the `DATE` regex uses backreferences (`\1`…`\4`). Polars uses Rust's `regex` crate, which does not support backreferences. Verified: `str.contains(schemaFormats["DATE"])` raises `ComputeError: regex parse error`. So the very first format checked blows up the whole method for any dataset with a String column. The same pattern is also handed out by the recommendation engine as a suggested `regex` rule (`recommendation_engine.py:224`), which would crash the `regex` validation rule if a user adopted it.
- (done) `source/core/inference_engine/inferance_engine.py:94` — `inferedTypeAccuracy[column] = {schema_type: match_percentage}` **replaces** the dict on every format iteration, so only the last format (`SEPARATED_LIST`) survives and the best-match logic below is meaningless. It should be `inferedTypeAccuracy[column][schema_type] = ...` on a dict initialized per column.
- (done) `source/core/inference_engine/inferance_engine.py:96` — the `for schema_type, accuracy in inferedTypeAccuracy[column].items()` loop is outside the `if type == "String"` block, so it runs for **every** column; non-String columns (and empty ones skipped via `continue` at line 89) were never added to the dict → `KeyError` → `InferenceError` for any real dataset. The loop body is also wrong: it overwrites `semantic_type` on each iteration, so the *last* format wins rather than the best one above the threshold.

**Fix applied:** rewrote the method to accumulate per-format accuracies into a local dict, skip non-String columns cleanly with `continue`, and assign `semantic_type` only when the best-matching format meets the threshold. Verified: an `email` column resolves to `EMAIL`, a numeric column is left untouched, and no exception is raised. Note this method is still unreachable from the CLI (see §4.2) — wiring it in is a §4.2 feature item — but it is now correct when called.

### 1.5 `type_castable` and `type_check` rules cannot work from a YAML rules file
(done) Rules come from YAML, so `data_type`/`expected_type` arrive as strings (`"Int64"`).
- `source/core/validation_engine/backends/polars_validator.py:114-119` — `pl.col(...).cast("Int64", strict=False)` raises `TypeError: cannot parse input of type 'str' into Polars data type` (verified). Every `type_castable` rule crashes the audit.
- `source/core/validation_engine/backends/polars_validator.py:134-135` — `self.dataSchema[column_id] == expected_type` compares a polars `DataType` to a string, which is **always `False`** (verified). Every `type_check` rule silently reports "Fail".

**Fix applied:** added a `_DTYPE_ALIASES` map and a `_resolve_dtype()` helper in `polars_validator.py` that maps config type names (`"Int64"`, `"string"`, …) to polars dtypes and passes real polars dtypes through unchanged (so the existing tests that pass `pl.Int64` still work). Both `typeCastable` and `typeCheck` now resolve their type argument first. Verified: `type_castable("age","int64")` counts castable values correctly and `type_check("b","int64")` returns `True` while `type_check("b","string")` returns `False`.

### 1.6 Unimplemented rules silently report as failures
(done) `polars_validator.py:143-147` (`crossColumnConsistency`, `crossTableConsistency`) and `:157-158` (`dataLatency`) are `pass` stubs returning `None`. `validate()` records `None` as a scalar result, `scoringEngine.scoreValidation` turns it into `bool(None) → False` (`scoring_engine.py:96`), and the report shows a hard **Fail** with a "check failed" recommendation. A user configuring these rules gets a wrong quality score with no hint the rule was never evaluated. The registry happily accepts all three (`registry.py:36-44`). **Fix applied:** the three stubs now `raise NotImplementedError` with a clear message, so a user who configures one gets a loud failure instead of a silent wrong score. The three tests that asserted the old `return None` behaviour were updated to assert the `NotImplementedError`. (Surfacing this at rule-load time rather than mid-validation is the cleaner long-term home — see the §4.1 rule-model item.)

### 1.7 The history subsystem is dead code — `history` command always shows nothing
(not fixed — deferred to the §4.1 pipeline refactor, which is the right place to record each run once) `HistoryManager.logProcessedFile`, `logProcessedFileMetadata` and `logError` (`source/helpers/persistance.py:129,157,184`) are **never called anywhere** in the codebase (verified by grep). The `processed_files`, `processed_files_metadata` and `errors` tables are created only by `init` and never written, so the `history` command reads empty tables forever. The audit/profile pipelines must record their runs (see §5.2).

### 1.8 Rule registry: overwrites, unused output, no required-param check
(done) - `source/core/validation_engine/registry.py:99` — `self.rule_registry[rule_name] = rule` keys by rule name, so two `not_null` rules on different columns overwrite each other. It doesn't corrupt today's pipeline only because `rule_registry` (and `getRuleFunction`, `__catalogueRules`) are **never consumed** — `audit.py` calls `registerRules()` purely for its validation side effect and then passes the raw list to `validator.validate()`.
(done) - `registry.py:102-125` — `__checkRuleValidity` rejects unexpected params but never checks that **required** params are present. A `not_null` rule missing `column_id` passes registry validation and then explodes as a `TypeError` inside `validate()`'s `dispatch[rule_name](**params)` (`polars_validator.py:75`), surfacing to the user as "Unexpected error — see the log".

**Fix applied:** `registerRules` now keys `rule_registry` by `f"{rule_name}#{index}"` so repeated rule types are retained, and `__checkRuleValidity` now also rejects **missing** required params with a clear message (all validator methods take every listed param positionally, so all are required). Verified: a `not_null` rule missing `threshold` raises `ValueError("Missing required parameter(s) ['threshold'] …")`, and two `not_null` rules on different columns both survive in `rule_registry`.

### 1.9 Audit/profile runs never write to the run log file
(done) `configure_run()` (which attaches the rotating file handler) is called only in `init` (`init.py:45`) and in the dead `context.load()` path (`context.py:168`). The `contextLoader.loadContext()` path actually used by `audit`/`profile` never calls it, so those runs log to console only — `dq_engine.log` never gets the run's records, defeating the run-id log design. **Fix applied:** both `audit` and `profile` now call `configure_run(ctx.outputDir, ctx.runId)` immediately after the context is selected.

---

## 2. Attention points (works, but fragile or misleading)

> **Fix pass — 2026-07-06 (second pass).** All ten items in this section have now been fixed, each with dedicated regression tests (suite: 497 tests, all passing, discoverable with plain `pytest`). Each item below is tagged `(done)` with what was applied.

### 2.1 Validation results carry no column information
(done) `applyRateRule` (`polars_validator.py:32-39`) stores `rule_name` but not `column_id`, and `validate()` discards the params. Two `not_null` rules on different columns produce indistinguishable rows in the report, and `recommendFromValidation` explicitly documents that it can only emit *global* recommendations because the column is lost (`recommendation_engine.py:70-71`). This is the single highest-value small fix in the project: include `column_id` (and the rule params) in `RuleResult` and propagate it through `ruleScore` to the report.

**Fix applied:** `column_id` now flows through the whole chain — `RuleResult` and the evaluated result struct carry it (multi-column rules join their columns with commas), scalar results include it, `ruleScore` gained a `column_id` field, the report's "Rule results" table has a Column column, and failed-rule recommendations are attributed to their column (routed into the per-column sections; table-level rules stay global) with the column named in the message. Tests: `TestColumnAttribution` (validator), `TestRuleScoreColumnAttribution` (scoring), `TestValidationRecommendationColumnAttribution` (recommendations), `TestRuleSectionColumnAttribution` (report).

### 2.2 Profiling output is a fragile, stringly-typed contract
(done — the two concrete defects; the typed-model migration remains a §4.1 roadmap item) `profileData` returns `describe()`'s dict-of-lists shape, and both the scoring engine (`scoring_engine.py:124-128`) and the recommendation engine (`recommendation_engine.py:111-116`) re-derive positions via `statistics.index("null_percentage")` etc. Any change to the profile shape breaks two consumers at a distance. Also inside the profile:
- (done) `"unique_count"` (`profiling_engine.py:35-38`) is the **row-level** `data.is_unique().sum()` repeated identically for every column — misleading next to the per-column `distinct_count`. **Fix applied:** renamed to `unique_row_count` with an explaining comment; its one consumer (`profiling_report_engine.py`, which already read it as "unique rows") was updated, and a test asserts the misleading name is gone.
- (done) `z_score` (`profiling_engine.py:71`) divides by `std_dev` without a zero guard; a constant column yields inf/NaN z-scores and a meaningless outlier count. **Fix applied:** `z_score` now returns an all-zero series when `std_dev` is 0 or `None`, so a constant column reports zero outliers instead of NaN. The test that asserted the old NaN behaviour was updated accordingly.

### 2.3 Inference engine oddities
(done)
- `self.samples = self.__sampleData()` (`inferance_engine.py:31`) is computed and **never used** — inference always scans the full dataset, so the sampling design exists in name only. **Fix applied:** `inferSchema` now samples its input (1000 rows) before per-column inference; counts refer to the sampled rows (documented). Tests: `TestInferSchemaUsesSampling`.
- `inferSchema` calls `profiler.profileData(data)` and throws the result away (`inferance_engine.py:53-54`) — pure wasted work, duplicated again by `audit.py:58`. Same pattern in `inferAnomalies`. **Fix applied:** both discarded profiling calls removed; an explicit empty-data guard replaces the accidental empty-check side effect (now raising `InferenceError`/E031 instead of `ProfilingError`/E030). Tests: `TestInferSchemaDoesNotProfile`.
- Type candidates are checked in fixed order, so a column of `"1"`/`"0"` is typed `Int64` before `Boolean` is ever considered; acceptable, but worth documenting. **Fix applied:** the order and its consequence are documented on `inferanceCandidates`, and `TestCandidateOrderIsDocumentedBehavior` pins the behavior.

### 2.4 Metadata DB path depends on the current working directory
(done) `SQLiteConnector("DQEngine.db")` appears in `context.py:107,139`, `config_manager.py:52`, `persistance.py` (×5) and `init.py:53`. Run the CLI from a different folder and you get a fresh, empty DB — contexts and history silently "disappear". Centralize the path (env var or `%APPDATA%/dq_engine/`), in one module.

**Fix applied:** new `source/helpers/db_path.py` with `getDatabasePath()` — `DQ_ENGINE_DB` env override, otherwise a stable per-user location (`%LOCALAPPDATA%/DQEngine` on Windows, `~/.local/share/DQEngine` elsewhere) — used by every former `SQLiteConnector("DQEngine.db")` call site. Tests: `db_path_utest.py`, including a regression test that the path does not change with the CWD.

### 2.5 Dead / duplicated context-loading code
(done) `context.getContextByClientName()` and `context.load()` (`context.py:128-184`) are never called — `contextLoader.loadContext()` (`config_manager.py:44`) duplicates them. The dead path also carries a latent trap: `_DB_COLUMNS` (`context.py:23`) is zipped against `SELECT *` output, so any column reorder in the DDL silently mislabels every field. Delete one of the two implementations.

**Fix applied:** both dead classmethods, `_DB_COLUMNS` and the now-unused imports were deleted; `contextLoader.loadContext()` is the single loading path. `TestDeadContextApiRemoved` guards against re-introduction.

### 2.6 Exceptions that log themselves in the constructor
(done) `DQEngineError.__init__` logs every instance at creation (`errors.py:44`). This is convenient, but it means (a) constructing an exception you intend to catch-and-handle still emits an ERROR log line, (b) a retried operation logs a false alarm per attempt, and (c) errors also echoed by `cli_guard` appear twice from the user's perspective. Prefer logging at the boundary (`cli_guard` already does this) and dropping the constructor side effect.

**Fix applied:** the constructor no longer logs; `cli_guard` is the single logging boundary and logs a `DQEngineError` once with its traceback before echoing the clean message. Tests: `TestDQEngineErrorHasNoLoggingSideEffect` (construction, wrapping and catch-and-handle produce no log) and `tests/cli/app_utest.py` (logged exactly once at the boundary, with error code, details and traceback).

### 2.7 Secrets: fixed salt, in-place overwrite, unused feature
(done — first two items; the unused-feature decision remains a §4.2 item)
- `secrets.py:15` — a hard-coded salt (already flagged by the `todo`) means identical passwords always derive identical keys; store a random salt alongside the ciphertext. **Fix applied:** every encryption now generates a random 16-byte salt stored as a prefix of the ciphertext; decryption reads it back, so any `Secrets` instance can decrypt any payload. `generateKeyFromPassword` keeps its deterministic no-salt behavior for compatibility. Tests: `TestRandomSalt`.
- `encryptFile` (`secrets.py:130-150`) overwrites the plaintext file in place; an interruption between read and write can destroy the only copy. Write to a temp file and rename. **Fix applied:** all file writes go through a temp sibling + `os.replace`; a test simulates a failed replace and asserts the plaintext survives. Tests: `TestAtomicEncryptFile`.
- Nothing in the codebase ever **decrypts** the environment config after `init` encrypts it — the whole feature is half-built (see §5).

### 2.8 Interactive prompts block scripting
(done) `audit` and `profile` (`audit.py:43`, `profile.py:22`) list contexts and `typer.prompt` for an index. The index is ephemeral (its order depends on the DB), and the prompt makes the commands unusable in CI/cron. Add `--project`/`--run-id` selectors and prompt only as a fallback.

**Fix applied:** both commands now take `--project`/`-p` and `--run-id`; selection goes through the pure helper `source/cli/selection.py::pickContext` (run-id precedence, unique-project match, explicit error listing run ids on ambiguity) and the prompt remains only as the no-selector fallback. Tests: `tests/cli/selection_utest.py`.

### 2.9 Packaging, dependencies and test discovery
(done)
- `requirements.txt` misses `fastexcel` (needed by `readExcel`/`readExcelAllSheets`; it happens to be installed in the venv but is unpinned) and `connectorx` (§1.3). There is no `pyproject.toml`, no console-script entry point, and no dev requirements. **Fix applied:** `pyproject.toml` added with pinned runtime dependencies (including `fastexcel==0.20.2`, now also in `requirements.txt`), a `dq-engine` console script, and a `[dev]` extra with pytest.
- Tests are named `*_utest.py`, which pytest does not discover: plain `pytest tests` runs **0 tests**. **Fix applied:** `[tool.pytest.ini_options]` sets `python_files = "*_utest.py"` and `testpaths = ["tests"]`; verified that a plain `pytest` run now discovers and passes the whole suite (497 tests).

### 2.10 Naming and conventions
(done — module renames and docstrings; class/method renames deferred to the §4.1 roadmap item 8, as they would touch every file for purely cosmetic gain) Typos baked into module names: `sqllite.py`, `inferance_engine.py`, `persistance.py`. Class names are lowercase (`context`, `registry`, `fileManager`, `polars_validator`) and methods mix camelCase with snake_case, against PEP 8. `csv.py` shadows a stdlib module name (safe with absolute imports, but confusing). Several docstrings say "This class ..." on functions (`init.py:23`, `history.py:11`).

**Fix applied:** renamed via `git mv` — `sqllite.py` → `sqlite_connector.py`, `csv.py` → `csv_connector.py`, `inferance_engine.py` → `inference_engine.py`, `persistance.py` → `persistence.py` (test files renamed to match) — with every import updated; the "This class" docstrings on the `init` and `history` command functions were rewritten. `tests/conventions_utest.py` asserts the new modules import, the typo'd names are gone, and stdlib `csv` is not shadowed.

---

## 3. Architecture problems

> **Fix pass — 2026-07-08.** All six problems in this section have been addressed, one commit per stage, with the whole suite green (532 tests) and a CLI smoke run (init → audit → profile → history, plus failure paths) after every stage:
> - **§3.1 (done)** — the orchestration was extracted into `source/core/pipeline/AuditPipeline` (`run()` for audits, `profile()` for profiling-only), returning typed `AuditResult`/`ProfileResult` objects; `audit.py`/`profile.py` are now thin wrappers and the shared interactive selection lives in `selection.resolveContext`. The pipeline also records every run through the repository (fixing §1.7 — `history` finally shows data) with a deliberate rule: a broken metadata DB logs a WARNING but never masks the pipeline outcome.
> - **§3.2 (done)** — `inferSemanticTypes` and `inferConstraints` are wired into the audit pipeline; the report's Semantic type column is populated and `AuditResult.constraints` carries the inferred constraints (feeding a future `rules suggest`). `inferConstraints` reuses the pipeline's profile instead of re-profiling; `inferSemanticTypes` scans the documented 1000-row sample. `inferAnomalies` (empty stub) stays unwired.
> - **§3.3 (done)** — `RULE_SPECS` in `validation_engine/rules.py` is the single rule catalogue (name, dimension, required params, validator method, fix message, implemented flag) replacing the four drifting copies; `scoringEngine.RULE_DIMENSIONS` and `recommendationEngine.RULE_FIXES` are derived views, and a drift-guard test asserts every spec method exists on the polars backend. `AValidator` shrank from 22 abstract methods to `supports(rule)` + `validate(rules)`; `registry.py` (one caller, zero tests) and the 0-byte duckdb/spark files were deleted.
> - **§3.4 (done)** — `source/helpers/metadata_repository.py` owns every metadata table and all its SQL (context + history), creates the schema lazily (no more "must run init first"), and returns name-keyed rows (killing the positional `row[0..5]` trap); `SQLiteConnector` is purely a source connector. While splitting it, the sqlite *source* path turned out to be still broken despite §1.3: `pl.read_database_uri` was called with its arguments swapped, `pyarrow` (required by connectorx ≥ 0.4.2) was missing from the dependencies, and Windows drive colons in sqlite URIs need percent-encoding — all three fixed, with real end-to-end `load()` tests.
> - **§3.5 (done)** — the three loose contracts are dataclasses now: `DatasetProfile`/`ColumnProfile` (describe() is internal to the profiling engine; `unique_row_count` is dataset-level; constraint inference fills typed optional fields instead of a nested dict), `InferredColumn`, and `ValidationResults` (`RuleOutcome`/`ScalarOutcome`). Every consumer reads attributes; the `statistics.index(...)` gymnastics are gone.
> - **§3.6 (done, minimal scope)** — rules fail at **load time** via `parseRules` (unknown rule, missing/unexpected params, unimplemented rule — each error names the rule, its index and the file), and `examples/` documents all three config sources with a working `config.csv.json`, `config.sqlite.json` and annotated `rules.yaml`; `tests/examples_utest.py` keeps the examples loading through the real code paths and the README catalogue complete.

### 3.1 The CLI layer is the orchestrator
`audit.py` hand-wires the whole pipeline (load → profile → infer → validate → score → recommend → report). There is no core "pipeline"/"orchestrator" object, so the flow cannot be reused headlessly (API, scheduler, notebooks, tests), cannot persist intermediate results, and every new command re-implements context selection, config resolution and connector setup (audit and profile already duplicate ~20 lines).

### 3.2 Half the inference engine is unreachable
The audit pipeline calls only `inferSchema`. `inferSemanticTypes`, `inferConstraints` and `inferAnomalies` are never invoked from any command, so semantic types, inferred constraints and the report's "Semantic type" column are permanently empty. This is why §1.4's breakage went unnoticed: the code path has no consumer.

### 3.3 Fat validator interface, duplicated dispatch, empty backends
`AValidator` forces 20 abstract methods on every backend; `duckdb_validator.py` and `spark_validator.py` are **empty files** (not even stub classes), so the "pluggable backends" promise is currently one backend. The rule-name→method mapping is maintained twice (`registry.__catalogueRules` and `polars_validator.validate`'s `dispatch`), which will drift. A rule-spec model with per-backend expression builders (and per-backend capability declaration) would shrink the interface and remove the duplication.

### 3.4 Two unrelated responsibilities in `SQLiteConnector`
The same class is (a) the engine's internal metadata store (contexts, history) and (b) a user-data source connector implementing `abstractConnector`. The two have different lifecycles, error domains and configuration. Split it: a `MetadataRepository` (single connection manager, schema migrations, all SQL in one place — today raw SQL for the same tables is scattered across 4 modules) and a thin `SqlSourceConnector`.

### 3.5 Untyped dict contracts between engines
Except for the scoring types, every engine consumes and produces loosely-shaped dicts (profile = describe()-shape, inferred schema = nested dicts, validation = `{"expression_results": [...], "scalar_results": [...]}`). The consumers re-parse these by string keys and list indexes (§2.2), and nothing catches drift until runtime. Dataclasses already work well in `scoring_engine/types.py` — extend the pattern to `DatasetProfile`, `ColumnProfile`, `InferredColumn` and `RuleResult`.

### 3.6 Configuration is split across three loosely-validated sources
Context (SQLite) + `config.json` (input description) + `rules.yaml` (rules), each validated ad hoc (`validateJsonFile` checks presence, the registry checks param names, YAML is only checked to parse). There is no documented schema for any of them, and no example files in the repo.

---

## 4. Proposed improvements

### 4.1 Architecture roadmap (ordered by leverage)

1. **Make the CLI start and add real packaging.** Fix §1.1/§1.2, add `pyproject.toml` with a `dq-engine` console script, pinned runtime deps (including `fastexcel`, `connectorx`), a `[dev]` extra with pytest, and pytest configuration for `*_utest.py`. This is a day of work and turns the project from "library with tests" into "installable tool".
2. **Extract an `AuditPipeline` into `source/core`.** One class with `run(context, input_config) -> AuditResult` that owns the load→profile→infer→validate→score→recommend sequence. The CLI commands become thin argument parsers. This unlocks: history recording (§1.7) in one place, timing/metrics per stage, partial pipelines (`profile` = same pipeline with fewer stages), and future non-CLI frontends.
3. **Typed results with column attribution.** Introduce dataclasses for profile/inference/validation outputs, and thread `column_id` + rule params through `RuleResult` → `ruleScore` → report (§2.1). The report's "Rule results" table gains a Column column; recommendations from validation become per-column.
4. **A real rule model.** Parse `rules.yaml` into a `Rule` dataclass at load time: required-param validation (with helpful messages), string→polars dtype mapping (fixes §1.5), stable rule ids (fixes §1.8), and a declared severity/weight per rule. Unknown or unimplemented rules fail at load, not mid-audit (fixes §1.6).
5. **A `MetadataRepository`** wrapping the DQEngine.db: single connection, schema creation/migration on first use (removes the "must run init first" trap), configurable location, and all SQL centralized (§3.4, §2.4, §2.5).
6. **Slim the backend contract.** Replace the 20-method ABC with `supports(rule) -> bool` + `build(rule) -> Expr/Result`; delete the empty duckdb/spark files until a real second backend lands (an honest roadmap beats empty files).
7. **Error-handling polish.** Keep the exception hierarchy (it's good); move logging out of the constructor to the `cli_guard`/pipeline boundary (§2.6).
8. **One naming-convention pass** (PEP 8 modules/classes/methods, fix the `sqllite`/`inferance`/`persistance` typos) while the codebase is still small.

### 4.2 Feature proposals

- **Wire semantic types and constraint inference into `audit`** (after fixing §1.4, with backreference-free regexes): the report's semantic-type column starts working, and inferred constraints become actionable.
- **`rules suggest` command**: run profiling + inference + constraint inference and emit a starter `rules.yaml` from the recommendation engine's `suggested_rule` payloads — closing the loop the recommendation engine already half-implements. This would also justify finally creating the `rules.py` command module that `__init__.py` imports.
- **Run history and trends**: record every audit (score, grade, per-dimension scores, report path) via the pipeline; extend `history` to show score evolution per project, and add a "vs previous run" delta section to the HTML report.
- **CI-friendly quality gate**: `--fail-under <score>` (non-zero exit when the overall score is below the gate) and `--output json` alongside the HTML report, so audits can run in pipelines.
- **Implement the consistency rules** with a small, safe expression form (e.g. `consistency_rule: "end_date >= start_date"` parsed into polars expressions) instead of accepting a raw `pl.Expr` through YAML, and implement `data_latency`.
- **More connectors**: Parquet and JSON are nearly free with polars; a DuckDB *source* connector would cover "SQL over files" without the Spark-sized ambition of the empty backend files.
- **Use the sampling that already exists**: make inference (and optionally profiling) run on `self.samples` with a `--sample-size` option, for large datasets.
- **Finish or remove the secrets feature**: if environment configs are to hold DB credentials, the sqlite/DB connectors must decrypt and use them (`Secrets.decryptJsonFile` exists and is never called); add random per-file salt while touching it. Otherwise delete the flow from `init`.
- **Config schema and examples**: document `config.json` and `rules.yaml` (one annotated example of each in an `examples/` folder), and validate configs against the documented schema so users get load-time errors instead of mid-run crashes.

---

## 5. What is in good shape

Worth stating so it doesn't get refactored away: the **scoring engine** (weight renormalization, dataclass results), the **recommendation engine** (dedup/severity sorting, per-column merge), and the **reporting layer** (self-contained escaped HTML, sensible components) are cleanly designed and thoroughly tested; the **exception hierarchy with error codes** is consistent and applied at every boundary; the **connector `load(params)` contract** with the factory is simple and easy to extend; and the test suite (453 tests, fast) gives real cover for the engine layer — the gaps are almost entirely in the un-tested wiring above it (CLI, pipeline, persistence usage), which is exactly where the critical bugs live.
