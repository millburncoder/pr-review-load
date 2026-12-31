# ADR-0001: Repository selection

- **Status:** Accepted
- **Date:** 2026-12-30

## Decision

Measure five public GitHub repositories: `bitcoin/bitcoin`, `modelcontextprotocol/servers`, `python/cpython`, `kubernetes/kubernetes`, and `cline/cline`.

## Rationale

- Anunay Gupta named Bitcoin Core (`bitcoin/bitcoin`) and MCP.
- `modelcontextprotocol/servers` was selected as the most active MCP repository by merged-PR count on December 29, 2026.
- The remaining three repositories were chosen by the project's research assistant as contrast cases: `python/cpython` (large mainstream project), `kubernetes/kubernetes` (formal review process), and `cline/cline` (coding-agent product that marks its own PRs).

## Consequences

Per-repository results remain primary because the five repositories span very different governance and merge workflows (single-author self-merge, Prow bot auto-merge, maintainer ACK culture, and formal GitHub reviews).
