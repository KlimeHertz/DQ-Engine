# Operations runbook

How to run DQ Engine unattended, and what to do when a run misbehaves.

## Exit codes — what to do for each

| Code | Meaning | Action |
|---|---|---|
| 0 | Success | Nothing. Archive/serve the reports if you want them. |
| 1 | Engine/runtime error | Read the per-run log (below). Typical causes: unreadable/corrupt data file, database unreachable, a mid-file format error surfacing at collect time. Fix the source and rerun. If the traceback points into the engine itself, file a bug with the `log_<run-id>.json`. |
| 2 | Configuration / usage error | The message names the problem and, for rule files, the rule index and file. Fix `config.json` / `rules.yaml` / the CLI flags. Nothing ran against the data. |
| 3 | Quality gate failed | The tool worked; the **data** is below `--fail-under`. This is your alert condition — see [notifications.md](notifications.md). The reports were written and the run is in history. |

## Where everything lives

- **Per run**, in the context's output directory (chosen at `init`):
  `data_quality_report_<run-id>.html`, `data_quality_report_<run-id>.json`,
  `log_<run-id>.json` (JSON Lines), plus a rotating `dq_engine.log`.
- **Metadata** (contexts, run history, scores): `%LOCALAPPDATA%\DQEngine`
  on Windows, `~/.local/share/DQEngine` elsewhere — or wherever
  `DQ_ENGINE_DB` points.

## Diagnosing a failed run

1. `dq-engine history --clientname X --historytype ERROR` shows the recorded
   error code and message per run.
2. Open `log_<run-id>.json` in the output directory: one JSON object per log
   record, with the traceback on the error record. Error codes are grouped
   by domain: E00x context/credentials, E01x–E02x connectors/persistence,
   E03x engines/config, E04x validation.
3. Config problems (exit 2) never touch the data — reproduce instantly by
   rerunning the command.

## Diagnosing a slow run

Every audit records per-stage wall seconds — in the JSON results
(`stage_timings`), in the metadata DB (`run_scores.stage_timings`) and as
`stage=<name> seconds=<s>` INFO lines in the per-run log. Interpretation:

- **load / profile / validate dominate** → the dataset is large. Profiling
  cost is bounded by `--sample-size N`; validation always runs full.
  CSV re-parsing is per-stage (lazy scans); Parquet sources scan much faster.
- **infer dominates** → unusual; inference works on a ~1000-row sample.
  Check for extremely wide datasets.
- **report/serialize dominate** → very wide datasets produce large HTML/JSON;
  usually harmless.

## Moving or sharing the metadata database

- Single user, new location: move the `DQEngine.db` file and set
  `DQ_ENGINE_DB=/new/path/DQEngine.db`.
- Team-shared: set `DQ_ENGINE_DB=postgresql://user:pass@host/db` (install
  `dq-engine[postgres]`). The schema is created lazily on first use. History
  does not migrate automatically between backends; start fresh or copy rows
  manually if the old history matters.

## Retention

Scheduled daily audits grow the history tables unbounded. Cron something like:

```
dq-engine prune CLIENT --keep-days 90 --keep-runs 500
```

Metadata rows only — report files on disk are yours to rotate (they are
plain files named by run id; `find -mtime` works fine).

## Upgrading

1. Read `CHANGELOG.md` for the target version (breaking changes are marked).
2. `pip install --upgrade dq-engine==X.Y.Z` (pin deliberately).
3. No metadata migration step exists or is needed: schema changes are
   additive (`CREATE TABLE IF NOT EXISTS`), applied lazily on first use.
4. Rerun one audit against a known dataset before trusting the schedule.

## Scheduling pattern

```
dq-engine audit CLIENT --project PROJ --fail-under 80 [--redact] [--sample-size 1000000]
```

- Selection by `--project`/`--run-id` never prompts — safe for cron/CI.
- Exit 3 is the "page someone" signal; wire it per
  [notifications.md](notifications.md).
- Credentials come from the environment (`"env:VAR"` references in
  `config.json`) — inject them from your scheduler's secret store.
