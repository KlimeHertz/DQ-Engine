# DQ Engine configuration

The engine reads three configuration sources:

| Source | Where it lives | What it holds |
|---|---|---|
| **Context** | the engine metadata database (created by `dq-engine init`) | client/project names, working/input/output directories, the path of the rules file, the run id |
| **Input config** (`config.json`) | the context's input directory (or any path passed with `--config-file`) | how to load the dataset (type, path/URI, format options) |
| **Rules** (`rules.yaml`) | the path registered at `init` time | the validation rules to evaluate during `audit` |

## Getting started

```
dq-engine init --clientname acme --projectname demo ^
    --workingdir C:\dq\demo --inputdir C:\dq\demo\input --outputdir C:\dq\demo\output ^
    --rulesconfig C:\dq\demo\rules.yaml

dq-engine audit acme --project demo      # data quality report (HTML) in the output dir
dq-engine profile acme --project demo    # profiling-only report
dq-engine history --clientname acme --historytype PROCESSED_FILE
```

The metadata database lives in a stable per-user location (`%LOCALAPPDATA%\DQEngine`
on Windows) and can be overridden with the `DQ_ENGINE_DB` environment variable.

## `config.json` — input description

JSON cannot carry comments, so the fields are documented here; see
`config.csv.json`, `config.parquet.json`, `config.ndjson.json` and
`config.sqlite.json` for working examples.

Common field:

- `type` (required) — `"csv"`, `"excel"`, `"parquet"`, `"ndjson"` (alias
  `"jsonl"`) or `"sqlite"`.

### type: csv

- `file_path` (required) — path of the CSV file.
- `separator` (optional, default `","`) — field separator.
- `hasheader` (optional, default `true`) — whether the first row is a header.

### type: excel

- `file_path` (required) — path of the workbook.
- `sheet_name` (optional) — sheet to read; defaults to the first sheet.
- `hasheader` (optional, default `true`).
- `cell_range` (optional) — e.g. `"A1:D100"`.

### type: parquet

- `file_path` (required) — path of the Parquet file. No format options:
  Parquet files are self-describing.

### type: ndjson (alias: jsonl)

- `file_path` (required) — path of the newline-delimited JSON file
  (one JSON object per line).

### type: sqlite

- `connection_uri` (required) — e.g. `sqlite:///path/to/database.db`
  (on Windows: `sqlite://C:/path/to/database.db`), or a credential reference
  `"env:VAR_NAME"` resolved from the environment at load time — the
  recommended form, so no connection string sits in the file (this is what
  `config.sqlite.json` demonstrates).
- `query` (required) — the SELECT that produces the dataset to audit.

Legacy aliases `delimiter` (→ `separator`) and `has_header` (→ `hasheader`)
are still accepted and remapped at load time.

## `rules.yaml` — validation rules

A single top-level `rules` list; each entry has a `rule_name` plus that rule's
parameters — exactly the parameters listed below, nothing more, nothing less.
Rules are parsed and validated when the config is loaded, so a typo'd rule
name, a missing parameter or an unimplemented rule fails immediately with a
message naming the rule, before any data is read. See `rules.yaml` in this
folder for an annotated working example.

Rate-based rules take a `threshold` between 0 and 1: the rule passes when the
share of valid rows is at least the threshold.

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
| `data_freshness` | timeliness | `column_id`, `threshold` |

Not yet available (rejected at load time): `cross_column_consistency`,
`cross_table_consistency`, `data_latency`. `custom_rule` takes a Python
callable and can only be used programmatically, not from a rules file.

The catalogue above mirrors `source/core/validation_engine/rules.py`
(`RULE_SPECS`), which is the single source of truth; `tests/examples_utest.py`
keeps these examples parsing against it.
