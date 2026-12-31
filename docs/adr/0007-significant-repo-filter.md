# ADR-0007: Significant-repo filter

- **Status:** Accepted
- **Date:** 2026-12-30

## Decision

For multi-repository `collect` and `analyze` runs, keep a repository only when it is organization-owned or has at least `--min-stars` stars (default `10`). Always keep a single explicitly named repository, and allow disabling the check with `--no-significant-filter`.

## Rationale

- Drops low-star personal repositories from multi-repo runs so personal self-merge workflows do not dominate aggregate comparisons.
- Adapted from public coding-agent review methodology.
- All five portfolio repositories are organization-owned and pass the default filter.

## Consequences

Multi-repo runs automatically skip small personal repositories unless `--no-significant-filter` is passed, while single-repo exploratory runs still work without extra flags.
