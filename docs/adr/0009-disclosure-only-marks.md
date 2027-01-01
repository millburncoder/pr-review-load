# ADR-0009: Disclosure-only marks counted as agent-marked

- **Status:** Accepted
- **Date:** 2026-12-30

## Decision

Count pull requests with a bare self-reported AI-use disclosure (such as answering "YES" to an AI-assistance prompt in a PR template, without naming a tool or carrying a bot, branch, body, or commit marker) as `agent_marked`, and classify them as `other/unspecified AI disclosure` with signal reliability `self_reported_disclosure` in the agent breakdown.

## Rationale

- Breaking down agent marks by strongest public signal makes disclosure-only marks visible separately from exact bot accounts, branch prefixes, body markers, and commit trailers.
- Why disclosure-only marks are counted inside `agent_marked` rather than kept in a separate non-agent cohort: Reason not recorded.

## Consequences

In `kubernetes/kubernetes`, 667 of 756 agent-marked PRs (88.2%) are disclosure-only. Because `disclosure_only` and `signal_reliability` are included in `data/prs-2026-12-31.csv.gz`, readers can filter out disclosure-only rows if they prefer a stricter definition.
