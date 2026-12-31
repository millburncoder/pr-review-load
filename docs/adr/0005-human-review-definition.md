# ADR-0005: What counts as a human review

- **Status:** Accepted
- **Date:** 2026-12-30

## Decision

Count a pull request as having a **formal human review** when at least one GitHub pull request review object was submitted by a non-bot account other than the pull request author (including `APPROVED`, `CHANGES_REQUESTED`, and `COMMENTED` review states). Report bot-performed merges separately and compute self-merge rates only among human-performed merges.

## Rationale

- Requiring a non-bot reviewer other than the author isolates independent human review before merge.
- Including `COMMENTED` formal reviews captures reviewers who submit formal GitHub reviews without clicking Approve.
- Separating bot-performed merges (such as Kubernetes' Prow merge bot) avoids misclassifying bot merges as human self-merges.

## Consequences

Formal GitHub review is the primary review metric, complemented by a separate comment-review-signal metric (ADR-0006) for projects whose review workflows do not rely solely on GitHub's formal review object.
