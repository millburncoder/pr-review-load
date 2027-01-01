# ADR-0012: Any human review, counted only before the merge

- **Status:** Accepted
- **Date:** 2026-12-31

## Decision

Use "any human review" as the headline measure: a formal review (ADR-0005) or a comment review signal (ADR-0006) from another human. Count a review or comment only when its timestamp is no later than the merge.

## Rationale

- In Kubernetes, every in-scope pull request was reviewed, but a third were approved only through comments. Formal review alone measured the channel, not whether review happened.
- The first release described reviews as "before merge" but never collected timestamps.
- `DrahtBot`, `k8s-triage-robot` and `bedevere-bot` have ordinary user accounts and were counted as people. They are now listed as bots.

## Consequences

Twenty in-scope pull requests whose only formal review came after the merge no longer count as reviewed. A review or comment without a timestamp does not count either, because it cannot be shown to precede the merge. Snapshots collected before timestamps were stored still load, but `analyze` warns and their review rates will be too low. Every event in the December 31 collection has a timestamp.
