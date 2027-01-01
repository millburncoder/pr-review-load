# ADR-0008: Repo weight cap and combined rate withholding

- **Status:** Accepted
- **Date:** 2026-12-30

## Decision

Keep per-repository results primary. For secondary combined rates across repositories, report both an equal-weight mean of repo-level rates and a pooled rate that caps each repository at `--combine-cap` pull requests (default `200`). Withhold a combined rate whenever at least 50% of that cohort sits in self-merge-heavy (`>= 80%` self-merged), auto-merge-heavy (`>= 80%` bot-merged), or single-author (`>= 90%` from one author) repositories.

## Rationale

- Capping each repository at 200 PRs prevents a single high-volume census from dominating a pooled cross-repo rate.
- Withholding combined rates under heavy concentration avoids presenting a misleading headline average when one or two atypical workflows dominate the cohort. `modelcontextprotocol/servers` (single author, 100% self-merge, 0.2% formal review) was the motivating case.
- Adapted from public coding-agent review methodology.

## Consequences

The combined agent-marked rate is withheld because 74.1% of agent-marked PRs sit in `modelcontextprotocol/servers` and `kubernetes/kubernetes`. The not-agent-marked rate is reported.

Two corrections, 2026-12-31:

- A withheld rate is now also removed from `uncapped_pooled_pct` in `summary.json`. The first release published it there (44.8%).
- When every repository reaches the cap, the capped pooled rate equals the equal-weight mean by construction. Only one figure is then reported.
