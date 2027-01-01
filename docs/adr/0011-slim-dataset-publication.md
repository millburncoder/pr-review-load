# ADR-0011: Publishing a slim dataset only

- **Status:** Accepted
- **Date:** 2026-12-31

## Decision

Publish only a slim per-PR dataset (`data/prs-2026-12-31.csv.gz`), aggregate summaries (`outputs/summary.*`), charts (`outputs/charts/*.png`), and a reproducible verification script (`scripts/reproduce_from_slim.py`). Do not commit raw GitHub snapshots, per-PR author tables, or the classifier audit sample containing PR titles.

## Rationale

- Raw GitHub snapshots contain contributor usernames, PR titles, PR bodies, review text, and comments across thousands of pull requests, and earlier private-repo history contained unredacted email addresses and per-PR author tables.
- Publishing only the derived boolean and numeric columns needed to recompute every published aggregate lets readers independently verify the numbers and run their own slices without redistributing contributor logins or third-party prose, while keeping `pr-review-load collect` working so anyone can re-collect public GitHub data themselves.

## Consequences

`tests/test_slim_reproduce.py` verifies both that no disallowed identifier or free-text columns appear in `data/prs-2026-12-31.csv.gz` and that every published aggregate in `outputs/` recomputes identically from the slim file alone.

ADR-0013 later added a pseudonymous author key.
