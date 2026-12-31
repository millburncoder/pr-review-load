# ADR-0002: 90-day window and snapshot dating

- **Status:** Accepted
- **Date:** 2026-12-30

## Decision

1. Collect a complete census of pull requests over a 90-day merge-date window (`2026-10-01T00:00:00+00:00` to `2026-12-30T00:00:00+00:00` UTC).
2. Date all generated summaries and charts by the snapshot window rather than the analyze run time, and flag groups smaller than 20 pull requests as small groups.

## Rationale

- **90-day window:** The project's research assistant's initial brief gave "last 90 days or last N merged PRs, configurable" as an example of a recent window, with no deeper rationale recorded.
- **Snapshot dating and minimum-count caveat:** Dating outputs by the snapshot window prevents regenerated summaries from appearing newer than the underlying GitHub census, and marking groups with fewer than 20 pull requests warns readers not to over-read tiny cohorts such as Bitcoin Core's 2 agent-marked PRs.

## Consequences

All published numbers are explicitly tied to the Oct 1 to Dec 30, 2026 UTC window, and every cohort with `n < 20` is marked `[small group]` in markdown and `*` on charts.
