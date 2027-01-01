# ADR-0014: Compare Kubernetes only after its template asked about AI use

- **Status:** Accepted
- **Date:** 2026-12-31

## Decision

For repositories listed in `disclosure_prompt_since`, compare agent-marked and other pull requests only among those opened after the template began asking. Report outcomes by answer: YES, NO, and unknown.

## Rationale

Kubernetes added the question on 2026-08-12 (commit `daca3675b`). Most of its marks are answers to that question. Older pull requests were mostly never asked, and they are also slower and less likely to merge, so they made the unmarked group look worse.

## Consequences

83 older in-scope merged pull requests are left out of the Kubernetes comparison. They stay in the repository totals. Only Kubernetes is listed: the other four repositories' templates had no such question when checked on 2026-12-31.
