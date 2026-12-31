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

In the Dec 30, 2026 dataset, the combined agent-marked formal review rate is withheld because 76.4% of agent-marked PRs sit in `modelcontextprotocol/servers` and `kubernetes/kubernetes`, while the not-agent-marked combined rate is reported (79.1% equal-weight and capped pooled).
