# Data Notice

The slim dataset (`data/prs-2026-12-31.csv.gz`), aggregate summaries (`outputs/summary.*`), and charts (`outputs/charts/*.png`) in this repository are derived from public GitHub pull requests across five public open-source repositories (`bitcoin/bitcoin`, `modelcontextprotocol/servers`, `python/cpython`, `kubernetes/kubernetes`, and `cline/cline`) covering the window `2026-10-01T00:00:00+00:00` to `2026-12-30T00:00:00+00:00` (UTC), collected on December 31, 2026.

## What is removed

To avoid redistributing personal identifiers or third-party prose, the published slim dataset deliberately omits:

- GitHub usernames, user IDs, names, and email addresses
- Pull request titles, bodies, and branch names
- Review text, issue comments, inline comments, and commit messages
- Raw API snapshots and per-PR author tables

Each row retains only the repository name, pull request number, timestamps, and derived boolean/numeric classification flags needed to recompute every published aggregate in `outputs/`.

## Author keys

`author_cluster` is a pseudonymous key such as `a0001`, numbered by first appearance within each repository. It shows which rows share an author, which the author-clustered intervals need, and it contains no name. It is not anonymous: pull request numbers are included, so anyone can look up an author on GitHub. See ADR-0013.

## Public lookups and third-party rights

Pull request numbers remain in the slim dataset so readers can verify individual rows against the public originals on GitHub.

All third-party pull request metadata and content on GitHub remain subject to their original repositories' licenses and GitHub's terms of service. The MIT license in `LICENSE` covers the code in this repository, not third-party GitHub content.

## Removal requests

If you are a contributor or maintainer and would like a specific pull request row removed from the slim dataset, please open an issue on this repository with the repository name and pull request number.
