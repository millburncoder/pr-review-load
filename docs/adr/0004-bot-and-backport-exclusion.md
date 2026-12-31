# ADR-0004: Bot and backport exclusion

- **Status:** Accepted
- **Date:** 2026-12-30

## Decision

Exclude backports, automated cherry-picks, and non-agent automation (such as dependency-bump and release bots) from the main merged-PR metrics, while keeping coding-agent bots included. For the settled merge rate, also exclude spam-labeled PRs, PRs with missing authors, and non-agent bot PRs from both numerator and denominator.

## Rationale

- Backports and non-agent automation dominate raw PR volume in projects like CPython (2,191 backports out of 3,849 merged PRs) without representing new feature or bugfix review load, while coding-agent bots are part of the cohort under study.
- Why the later exclusion rules and the specific automation login list were chosen: Reason not recorded.

## Consequences

Both collected counts and excluded counts (broken down into backports vs. non-agent automation) are reported alongside in-scope counts so readers can see how much volume was filtered out.
