# ADR-0010: Automated classifier audit

- **Status:** Superseded in part (see Consequences)
- **Date:** 2026-12-30

## Decision

Run an agent-assisted automated audit on a stratified sample of 101 pull requests (seed `20261230`) plus a census-wide leftover-marker scan, and document it explicitly as an automated inspection rather than a human audit.

## Rationale

- Provides a repeatable sanity check on classifier precision and leftover markers across all five repositories and strata (agent-marked, not-agent-marked, excluded backports, excluded automation), while being candid that it is not a human adjudication.

## Consequences

The first audit reported 0 disagreements in 101 and 0 leftover markers. That was wrong: it looked for the same markers the rules already used, so it could not find disclosures the rules missed. A later reading found 121. `audit/classifier_audit.md` now says so, and `scripts/draw_recall_sample.py` draws a blind sample for a person to label. The per-PR sample list with titles is omitted from the public repository (ADR-0011).
