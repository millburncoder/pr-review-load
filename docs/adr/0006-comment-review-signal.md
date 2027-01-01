# ADR-0006: Comment-review signal

- **Status:** Accepted
- **Date:** 2026-12-30

## Decision

Report a **comment review signal** alongside formal human review, counting any inline review comment from a human other than the author plus any issue comment from another human matching documented review-signal patterns in `agent_rules.yaml` (`/lgtm`, `/approve`, `/hold`, `ACK`, `UTACK`, `NACK`, `Acked-by`, `Reviewed-by`, `Tested-by`, `LGTM`).

## Rationale

- Repositories such as Bitcoin Core (ACK/NACK comments) and Kubernetes (Prow `/lgtm` and `/approve` commands) perform substantial human review through issue comments rather than GitHub's formal review object alone.
- Reporting comment signals as a separate measure preserves the strictness of formal review while showing where comment-based review happens.

## Consequences

Readers can compare formal GitHub review and comment review signals side by side per repository (for example, Kubernetes shows 65.9% formal review vs. 92.6% comment review signal on agent-marked PRs).
