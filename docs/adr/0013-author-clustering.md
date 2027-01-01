# ADR-0013: Author-clustered gaps and a pseudonymous author key

- **Status:** Accepted
- **Date:** 2026-12-31

## Decision

Report each review gap with a 95% bootstrap interval that resamples authors, the gap without the author of the most agent-marked pull requests, the range from leaving out each author in turn, and the gap within authors who have both kinds of pull request. Publish `author_cluster`, a pseudonymous per-repository key, so readers can recompute these.

## Rationale

- One author opened 125 of 383 agent-marked pull requests in CPython and 156 of 733 in Kubernetes. Leaving that author out reverses the sign of the formal-review gap in both.
- Without an author key, the intervals could not be reproduced from the slim dataset.
- Pull request numbers were already public, so authors could already be looked up. The key does make grouping by author easier.

## Consequences

No gap is reported as a finding when its interval includes zero. To stop publishing author groupings, remove the `author_cluster` column and accept that the intervals no longer reproduce from the slim file.
