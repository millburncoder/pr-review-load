# ADR-0010: Automated classifier audit

- **Status:** Accepted
- **Date:** 2026-12-30

## Decision

Run an agent-assisted automated audit on a stratified sample of 101 pull requests (seed `20261230`) plus a census-wide leftover-marker scan, and document it explicitly as an automated inspection rather than a human audit.

## Rationale

- Provides a repeatable sanity check on classifier precision and leftover markers across all five repositories and strata (agent-marked, not-agent-marked, excluded backports, excluded automation), while being candid that it is not a human adjudication.

## Consequences

Observed sample disagreements were 0/101 and census-wide leftover markers were 0 (`audit/classifier_audit.md`). The per-PR sample list with titles is omitted from the public repository (ADR-0011).
