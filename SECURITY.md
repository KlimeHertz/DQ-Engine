# Security

## What leaves the machine

Nothing. DQ Engine makes no network calls: data sources are read locally (or
from the database you point it at), and every artifact — HTML reports, JSON
results, logs — is a local file in the context's output directory. There is
no telemetry.

The one networked component is opt-in: pointing `DQ_ENGINE_DB` at a
`postgresql://` DSN stores *metadata* (contexts, run history, scores — never
your data rows) in that database.

## Where things live

| What | Where |
|---|---|
| Metadata DB (contexts, run history, scores) | `%LOCALAPPDATA%\DQEngine` (Windows), `~/.local/share/DQEngine` (elsewhere), or wherever `DQ_ENGINE_DB` points |
| Reports, JSON results, per-run logs | The context's output directory (chosen at `init`) |

Logs record file paths, rule names, error messages and timings — never data
values.

## Credentials

Connection strings never belong in project files. `config.json` supports
credential references: `"connection_uri": "env:WAREHOUSE_DSN"` resolves the
environment variable at load time, so the file holds only the reference. A
missing variable fails with `E027` naming the variable — its value is never
echoed. Plaintext URIs still work but are discouraged; there are no
password CLI options (shell history is a credential store you don't control).

## Data values in reports

Reports embed statistics, and some statistics *are* data: the minimum of an
email column is a customer email. `audit --redact` / `profile --redact`
suppress every literal data value (min, quartiles, median, max, inferred
value bounds) in the HTML and JSON outputs, keeping aggregates (counts,
null %, mean, std, distinct/outlier counts). Scores are unchanged — scoring
uses the real statistics internally. The default is **unredacted**; use
`--redact` wherever reports leave a trusted boundary or the data is
regulated.

## Rules files are not code

`rules.yaml` is declarative. The `cross_column_consistency` expression is a
deliberately tiny grammar (one comparison) compiled to a query expression —
it is never evaluated as Python, and the parser rejects anything else.
Arbitrary logic requires a programmatic `custom_rule`, which only someone
already running Python against the engine can construct. Column names from
rule files are validated against the dataset schema before being quoted into
SQL on the DuckDB backend.

## Reporting a vulnerability

Open a private security advisory on the repository (GitHub → Security →
Advisories) rather than a public issue. Include the engine version
(`pyproject.toml`), a minimal reproduction, and the impact you see.
