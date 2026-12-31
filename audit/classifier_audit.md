# Classifier audit

This is an **agent-assisted automated audit**, not a human audit. The inspection ran on the 90-day census snapshots covering merges from `2026-10-01T00:00:00+00:00` to `2026-12-30T00:00:00+00:00` (UTC).

## Sample

The sample is stratified by repository and class, with seed `20261230`:

- up to 8 agent-marked in-scope pull requests
- up to 8 not-agent-marked in-scope pull requests
- up to 6 excluded backports
- up to 6 excluded automation pull requests

If a stratum was smaller than the target, the whole stratum was inspected. Bitcoin Core had 2 agent-marked pull requests, and MCP servers had no not-agent-marked in-scope pull requests. The sample has **101** pull requests. The per-PR sample list with pull request titles is omitted from this public repository to avoid redistributing third-party PR titles.

Each sampled row was checked against the snapshot title, author type, head branch, body, commit messages, and classifier reasons.

## Observed error rates

| Check | Observed errors | Rate |
| --- | ---: | ---: |
| Sample disagreements after inspection | 0 / 101 | 0.0% |
| Agent-marked sample rows without a public signal | 0 / 34 | 0.0% |
| Not-agent-marked sample rows with a leftover public marker or YES disclosure | 0 / 32 | 0.0% |
| Excluded sample rows that were not backports or non-agent automation | 0 / 35 | 0.0% |
| Census-wide leftover Claude/Cursor/Codex markers on unmarked in-scope pull requests | 0 | 0.0% |

These rates describe this automated inspection. They are not a human adjudication, and they do not prove that every unsampled row is correct.

## Limits of this audit

The inspection used public text only. Branch prefixes and bare YES disclosures are public signals with some ambiguity. Cursor screenshots without a Cursor agent body marker were left unmarked. Agent marks remain a floor.
