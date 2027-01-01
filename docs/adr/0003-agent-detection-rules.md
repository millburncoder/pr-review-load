# ADR-0003: Agent detection rules and limits

- **Status:** Accepted
- **Date:** 2026-12-30

## Decision

Detect public coding-agent marks using a single YAML configuration file (`config/agent_rules.yaml`, packaged in `src/pr_review_load/agent_rules.yaml`) covering bot logins, branch prefixes, PR body markers, commit trailers, and self-reported AI-use disclosures, and report all agent counts as floors (minimums).

## Rationale

- The project's research assistant's brief asked for transparent, conservative rules in one config file (bot accounts, branch prefixes, trailers, body markers), documented as minimums because IDE-assisted and local agent work is invisible and squash merges can strip commit trailers.
- Why the specific set of logins and marker strings in `agent_rules.yaml` was chosen: Reason not recorded.

## Update, 2026-12-31

`disclosure_text_patterns` now also match plain sentences such as "This change was written with Claude Opus 5.5" or "AI assistance (Codex) was used". They count as self-reported disclosures, the weakest signal. Negated sentences are ignored. The first release missed 121 in-scope merged pull requests of this kind.

## Consequences

Agent-marked shares are lower bounds on actual AI-assisted work. Note also that the GraphQL collector writes `performed_via_github_app: None`, so app-slug matching does not fire on collected snapshots.
