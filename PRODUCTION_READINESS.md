# DQ Engine — Production Readiness for Large Datasets & Mid-to-Large Company Auditing

*Written 2026-07-11, after the Section 1–3 fix passes of `PROJECT_REVIEW.md` (532 tests passing).
This document answers one question: what separates the engine as it exists today from a tool a
mid-to-large company could run unattended against big datasets.*

---

## 1. Where the project stands today

The baseline is solid and should not be redone:

- Every critical bug from the review is fixed with regression tests; the suite (532 tests, ~3 s)
  exercises the real code paths including CLI wiring, the pipeline, and the example configs.
- Configuration fails at **load time** with precise messages (unknown rule, missing/extra
  parameter, unimplemented rule — each naming the rule, its index and the file).
- The pipeline is a single typed sequence (`AuditPipeline`: load → profile → infer → validate →
  score → recommend → report) with dataclass contracts between every stage, so it can already be
  driven headlessly.
- Operationally sane for a single user: installable package with pinned deps, scriptable context
  selection (`--project`/`--run-id`), stable per-user metadata DB with `DQ_ENGINE_DB` override,
  automatic run history, self-contained HTML reports.

**Current ceiling:** a locally-run CLI for one analyst or a small team, on datasets that fit
comfortably in memory, with a human reading the HTML output. Everything below is about raising
that ceiling.

---

## 2. Gap analysis

### 2.1 Scale: big datasets (the hard one)

**Today:** every connector loads the *full* dataset eagerly into memory —
`pl.read_csv` (`csv_connector.py:34`), `pl.read_excel` (`excel.py:102`),
`pl.read_database_uri` (`sqlite_connector.py:36`). Profiling (`describe()`, z-scores) and every
validation rule then run on the full in-memory DataFrame. Only inference samples (1000 rows,
`inference_engine.py:37-45`). Practical limit: low tens of millions of rows on a typical
workstation; beyond that, OOM.

**Needed:**

1. **Lazy/streaming execution.** Switch the CSV/Parquet path to `pl.scan_csv`/`pl.scan_parquet`
   and make the profiling and validation engines operate on `LazyFrame` with
   `collect(engine="streaming")`. Most rate-based rules are already single-column boolean
   expressions (`applyRateRule`), which translate to lazy aggregations almost mechanically.
   This is the single highest-leverage change: it turns "fits in RAM" into "fits on disk".
2. **Parquet connector.** Nearly free with polars and *the* format big datasets actually arrive
   in. (JSON/NDJSON similarly cheap; both already noted in review §4.2.)
3. **Warehouse push-down backend.** For data living in Snowflake/BigQuery/Postgres, moving the
   data is the wrong architecture — the rules should run *where the data is*. The validator
   contract was already slimmed to `supports(rule)` + `validate(rules)` precisely to allow a
   second backend; a DuckDB backend (SQL over local files) is the cheap first step and proves
   the abstraction before a warehouse backend.
4. **Configurable sampling for profiling.** A `--sample-size` option so profiling statistics and
   outlier detection can run on a sample when exactness isn't required (inference already does
   this internally). Report must state clearly when statistics are sampled.
5. **Performance regression tests / benchmarks.** A benchmark script over a generated 10M-row
   dataset, tracked run-to-run, so scale work doesn't silently regress.

### 2.2 Unattended operation: exit codes and machine-readable output

**Today:** an audit that finds catastrophic data quality still writes its HTML report and exits 0.
Nothing downstream can react without a human opening the file.

**Needed:**

1. **`--fail-under <score>`** on `audit`: non-zero exit when the overall score is below the gate.
   This is the feature that makes the tool usable as a CI/pipeline quality gate at all.
2. ~~JSON results output~~ *(done 2026-07-11)* — every audit writes
   `data_quality_report_<run-id>.json`: the full `AuditResult` (scores, per-rule outcomes with
   columns, recommendations, profile, inferred schema, constraints) with a `schema_version`
   field, alongside the HTML.
3. ~~Structured logging~~ *(done 2026-07-11)* — every audit/profile run writes
   `log_<run-id>.json` (JSON Lines: timestamp, level, logger, run id, message, traceback), and
   each invocation now gets a genuinely fresh run id, so history, reports and logs are per-run
   instead of overwriting per-context.
4. **Distinct exit codes** for "gate failed" vs "engine error" vs "config error", documented.

### 2.3 Engineering infrastructure: CI, platforms, releases

**Today:** no `.github/` — the 532 tests run only when someone runs them, and the code has never
executed on Linux even though `db_path.py` handles POSIX paths. No linter, no type checker, no
release process (version is a static `0.1.0`).

**Needed:**

1. **GitHub Actions**: test matrix over Linux + Windows and Python 3.10–3.13, on every push/PR.
   This is a day of work and is a hard prerequisite for everything else — mid-size companies
   will not run un-CI'd tools in their pipelines.
2. **Lint + type checking** (`ruff`, `mypy` on the typed contracts) wired into CI. The dataclass
   contracts from review §3.5 only stay honest if a type checker enforces them.
3. **Coverage reporting** with a floor, so the untested-wiring problem that caused the original
   Section 1 bugs cannot re-accumulate.
4. **Release process**: tagged versions, a CHANGELOG, wheels published to an internal index or
   PyPI. Companies need to pin *and upgrade deliberately*.

### 2.4 Security and credentials

**Today:** the secrets flow is half-finished — `init --encrypt` encrypts the environment config
(Fernet, PBKDF2, per-file salt) but **nothing ever reads it back** (`Secrets.decryptJsonFile` has
no callers). Meanwhile the sqlite connector takes `connection_uri` from plaintext `config.json`;
a warehouse connector would inherit that pattern, putting real credentials in a plaintext file.

**Needed:**

1. **Finish or delete the secrets flow** (review §4.2). Recommended: connectors resolve
   credentials from environment variables / the encrypted environment config at load time, and
   `config.json` holds only references (`"connection": "env:WAREHOUSE_DSN"`). Never accept
   passwords as CLI arguments (shell history).
2. **PII posture in reports.** Reports embed statistics, but `min`/`max` *are* real data values
   (a min on an email column prints a customer email). Add a `--redact` option that suppresses
   raw values in reports, and document the default. For regulated industries this is a
   checklist item, not a nicety.
3. **A short `SECURITY.md`**: what leaves the machine (nothing — reports are self-contained,
   no network calls), where the metadata DB lives, how credentials are expected to be handled.

### 2.5 Shared operation: metadata, concurrency, multi-user

**Today:** contexts and history live in a per-user SQLite file (`%LOCALAPPDATA%\DQEngine`).
Two analysts auditing the same project have two disjoint histories; a scheduler's service
account has a third. SQLite tolerates the concurrency of one machine, not of a team.

**Needed:**

1. **Shared metadata backend option.** Keep SQLite as the default; add a Postgres (or similar)
   option behind the existing `MetadataRepository` interface so a team shares contexts and run
   history. `DQ_ENGINE_DB` already proves the "configurable location" seam.
2. **Score trends** (review §4.2): `history` showing score evolution per project and a
   "vs previous run" delta in the report. For a company, the *trend* is the product — a single
   audit is a snapshot, a trend is monitoring.
3. **Retention policy** for history (age/count-based pruning) so the metadata DB doesn't grow
   unbounded under daily scheduled runs.

### 2.6 Rule coverage and extensibility

**Today:** 16 rules implemented; `cross_column_consistency`, `cross_table_consistency` and
`data_latency` are catalogued but rejected at load time; `custom_rule` is programmatic-only.
Rule weights/severity are engine defaults, not user-configurable.

**Needed:**

1. **Implement the consistency rules** with a small safe expression form
   (`consistency_rule: "end_date >= start_date"` parsed into polars expressions — review §4.2),
   plus `data_latency`. Cross-column consistency is one of the most-requested checks in real
   audits (order dates vs ship dates, totals vs line items).
2. **Configurable severity/weight per rule** in `rules.yaml`, so companies can encode "this rule
   failing is a page, that one is a note" — the scoring engine already renormalizes weights.
3. **`rules suggest` command** (review §4.2): profile + infer, then emit a starter `rules.yaml`
   from the recommendation engine's `suggested_rule` payloads. This is the onboarding feature —
   the difference between "adopt in an afternoon" and "adopt after a rules-writing project".
4. **Safe custom rules from config** (longer term): a restricted expression language, *not*
   arbitrary Python from YAML.

### 2.7 Observability and operations

**Today:** per-run log file in the output directory; history tables record run/status/duration.
No metrics, no alerting, no runbook.

**Needed:**

1. **Per-stage timing** in the run record and JSON output (load vs profile vs validate), so a
   slow run can be diagnosed without a profiler.
2. **Notification hook**: a webhook (generic → Slack/Teams/email) fired on gate failure. With
   `--fail-under` + JSON output this can start as documentation of a wrapper pattern rather
   than code.
3. **An operations runbook**: what to do when a run fails, where logs/DB live, how to move the
   metadata DB, how to upgrade.

---

## 3. Phased roadmap

**Phase 1 — trustworthy in a pipeline (≈ 1–2 weeks).** CI matrix (Linux/Windows, lint, types,
coverage) · `--fail-under` + distinct exit codes · `--output json` · finish-or-delete decision
on the secrets flow · Parquet connector. *After this, a scheduler can run it and act on the
result.*

**Phase 2 — big datasets (≈ 2–4 weeks).** Lazy/streaming profiling and validation ·
`--sample-size` for profiling · benchmark suite · DuckDB backend proving the multi-backend
contract. *After this, "big" means "fits on disk", not "fits in RAM".*

**Phase 3 — team & company scale (≈ 3–5 weeks).** Shared metadata backend · score trends +
report deltas · retention · consistency rules + configurable severities · `rules suggest` ·
`--redact` and `SECURITY.md` · notification hook · runbook. *After this, it is a data-quality
monitoring product, not a power tool.*

Phases 1 and 2 are independent enough to interleave; Phase 3 builds on both.

---

## 4. Explicit non-goals (for now)

- **Spark-scale distributed execution.** The deleted empty Spark backend was the honest call;
  warehouse push-down (§2.1.3) covers the same need with a fraction of the surface.
- **A web UI / service deployment.** The headless pipeline + JSON output lets other tools own
  the screen; a service wrapper can come later without reworking the engine.
- **Arbitrary user Python in rules files** — a security decision, not a missing feature.
