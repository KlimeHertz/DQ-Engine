# Notifications

DQ Engine deliberately ships no webhook code: the quality gate (exit code 3),
the machine-readable JSON results and per-rule severities compose into any
alerting stack with a few lines of wrapper. Two complete patterns:

## Bash (Slack/Teams incoming webhook)

```bash
#!/usr/bin/env bash
# audit-and-alert.sh CLIENT PROJECT OUTPUT_DIR
set -u
CLIENT="$1"; PROJECT="$2"; OUT="$3"
WEBHOOK_URL="${DQ_WEBHOOK_URL:?set DQ_WEBHOOK_URL}"

dq-engine audit "$CLIENT" --project "$PROJECT" --fail-under 80
code=$?

if [ "$code" -eq 3 ]; then
    results=$(ls -t "$OUT"/data_quality_report_*.json | head -1)
    score=$(jq -r '.score.overall_score' "$results")
    grade=$(jq -r '.score.grade' "$results")
    run=$(jq -r '.run_id' "$results")
    # failed rules configured as critical — the page-worthy ones
    critical=$(jq -r '[.score.rule_scores[]
        | select(.passed == false and .severity == "critical")
        | "\(.rule_name) on \(.column_id // "table")"] | join(", ")' "$results")

    curl -sS -X POST -H 'Content-Type: application/json' "$WEBHOOK_URL" -d "$(jq -n \
        --arg text "Quality gate failed for $CLIENT/$PROJECT: score $score (grade $grade), run $run. Critical failures: ${critical:-none}" \
        '{text: $text}')"
elif [ "$code" -ne 0 ]; then
    curl -sS -X POST -H 'Content-Type: application/json' "$WEBHOOK_URL" \
        -d "{\"text\": \"DQ Engine run for $CLIENT/$PROJECT errored (exit $code) — see the run log.\"}"
fi
exit "$code"
```

## PowerShell

```powershell
# audit-and-alert.ps1 -Client CLIENT -Project PROJECT -OutDir OUTPUT_DIR
param([string]$Client, [string]$Project, [string]$OutDir)

dq-engine audit $Client --project $Project --fail-under 80
$code = $LASTEXITCODE

if ($code -eq 3) {
    $results = Get-ChildItem "$OutDir\data_quality_report_*.json" |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1
    $payload = Get-Content $results.FullName | ConvertFrom-Json
    $critical = ($payload.score.rule_scores |
        Where-Object { -not $_.passed -and $_.severity -eq "critical" } |
        ForEach-Object { "$($_.rule_name) on $($_.column_id)" }) -join ", "
    if (-not $critical) { $critical = "none" }

    $text = "Quality gate failed for $Client/${Project}: score " +
        "$($payload.score.overall_score) (grade $($payload.score.grade)), " +
        "run $($payload.run_id). Critical failures: $critical"
    Invoke-RestMethod -Uri $env:DQ_WEBHOOK_URL -Method Post `
        -ContentType 'application/json' -Body (@{ text = $text } | ConvertTo-Json)
}
elseif ($code -ne 0) {
    Invoke-RestMethod -Uri $env:DQ_WEBHOOK_URL -Method Post `
        -ContentType 'application/json' `
        -Body (@{ text = "DQ Engine run for $Client/$Project errored (exit $code)." } | ConvertTo-Json)
}
exit $code
```

## What the wrappers rely on

- **Exit codes** (`README.md` → Exit codes): 3 = gate failed, 1/2 = broken
  run vs broken config — alert differently.
- **JSON results** (`data_quality_report_<run-id>.json`, `schema_version` 1,
  additive changes keep the version): `score.overall_score`, `score.grade`,
  `run_id`, `score_delta` vs the previous run, and per-rule
  `score.rule_scores[]` with `passed`, `severity`, `column_id`.
- **Severities** are configured per rule in `rules.yaml` — mark the rules
  that should page as `severity: critical` and filter on exactly that, as
  above.

Test the wrapper by pointing `DQ_WEBHOOK_URL` at
[a request bin](https://requestbin.com) or `curl`-compatible echo server and
running an audit with `--fail-under 101` (guaranteed gate failure).
