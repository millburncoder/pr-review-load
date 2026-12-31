# Agent-marked pull requests and human review before merge

**Window:** `2026-10-01T00:00:00+00:00` to `2026-12-30T00:00:00+00:00` (90 days, UTC, complete census)  
**Collected:** December 30, 2026  
**Repositories:** `bitcoin/bitcoin`, `modelcontextprotocol/servers`, `python/cpython`, `kubernetes/kubernetes`, `cline/cline`  
**Reproducibility:** Every aggregate below recomputes from `data/prs-2026-12-30.csv.gz` via `python scripts/reproduce_from_slim.py --check`.

## Question

Of the pull requests that merged across five active public repositories over 90 days, how many carried a public coding-agent mark, and how often did a human other than the author review them before merge?

Per-repository results are primary. All figures are dated by the snapshot window above. Groups smaller than 20 pull requests are marked `*` and should not be over-read.

## Headline results

| Repository | Collected | Excluded (backports + automation) | In scope | Agent-marked | Agent formal review | Other formal review | Bot-merged |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `bitcoin/bitcoin` | 420 | 32 (32 + 0) | 388 | 0.5% (2/388) | 100.0% (2/2)* | 89.9% (347/386) | 0.0% |
| `modelcontextprotocol/servers` | 490 | 28 (5 + 23) | 462 | 100.0% (462/462) | 0.2% (1/462) | n/a | 0.0% |
| `python/cpython` | 3,849 | 2,202 (2,191 + 11) | 1,647 | 20.3% (334/1,647) | 61.7% (206/334) | 77.1% (1,012/1,313) | 0.0% |
| `kubernetes/kubernetes` | 1,219 | 96 (96 + 0) | 1,123 | 62.4% (701/1,123) | 65.3% (458/701) | 72.7% (307/422) | 100.0% |
| `cline/cline` | 296 | 0 (0 + 0) | 296 | 7.8% (23/296) | 65.2% (15/23) | 76.6% (209/273) | 0.3% |

### Comment review signals, test touches, and settled merge rate

| Repository | Agent comment signal | Other comment signal | Agent test touch | Other test touch | Agent merge rate | Other merge rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `bitcoin/bitcoin` | 100.0% (2/2)* | 99.7% (385/386) | 100.0% (2/2)* | 73.3% (283/386) | 12.5% (2/16)* | 69.3% (386/557) |
| `modelcontextprotocol/servers` | 0.0% (0/462) | n/a | 81.0% (374/462) | n/a | 88.0% (462/525) | 0.0% (0/150) |
| `python/cpython` | 33.2% (111/334) | 42.0% (552/1,313) | 75.1% (251/334) | 53.4% (701/1,313) | 86.8% (334/385) | 74.7% (1,313/1,757) |
| `kubernetes/kubernetes` | 93.0% (652/701) | 90.3% (381/422) | 85.6% (600/701) | 80.3% (339/422) | 81.6% (701/859) | 47.6% (422/886) |
| `cline/cline` | 30.4% (7/23) | 20.5% (56/273) | 82.6% (19/23) | 80.2% (219/273) | 59.0% (23/39) | 74.2% (273/368) |

### Median time to merge (hours), split by formal human review

A short unreviewed median often reflects self-merge or auto-merge rather than faster review.

| Repository | Agent reviewed (h) | Agent unreviewed (h) | Other reviewed (h) | Other unreviewed (h) |
| --- | ---: | ---: | ---: | ---: |
| `bitcoin/bitcoin` | 2,425.95 (n=2)* | n/a (n=0)* | 279.04 (n=347) | 29.68 (n=39) |
| `modelcontextprotocol/servers` | 0.20 (n=1)* | 0.91 (n=461) | n/a (n=0)* | n/a (n=0)* |
| `python/cpython` | 142.60 (n=206) | 104.48 (n=128) | 88.00 (n=1,012) | 14.01 (n=301) |
| `kubernetes/kubernetes` | 145.76 (n=458) | 5.86 (n=243) | 467.60 (n=307) | 20.27 (n=115) |
| `cline/cline` | 16.33 (n=15)* | 3.14 (n=8)* | 44.59 (n=209) | 0.99 (n=64) |

## Repository notes

- **Bitcoin Core (`bitcoin/bitcoin`):** Very few PRs carry a public agent mark (2 of 388, 0.5%). Both merged agent-marked PRs were formally reviewed and touched test files, while only 2 of 16 settled agent-marked PRs merged (12.5%, small group). Comment-based ACK/review culture pushes comment review signals near 100%.
- **MCP servers (`modelcontextprotocol/servers`):** All 462 in-scope merged PRs were opened and self-merged by a single author and carried a public agent mark; 1 of 462 (0.2%) had a formal review by another human. All 150 in-scope closed-unmerged PRs without an agent mark were closed without merging (0.0% merge rate).
- **CPython (`python/cpython`):** 2,191 of 3,849 collected merged PRs were backports and excluded. Among 1,647 in-scope PRs, 334 (20.3%) were agent-marked; formal human review was lower for agent-marked PRs (61.7%) than for other PRs (77.1%), while test-file touches were higher (75.1% vs. 53.4%).
- **Kubernetes (`kubernetes/kubernetes`):** Every in-scope PR was merged by the merge bot (100.0% bot-merged), and Prow `/lgtm`/`/approve` comment signals are above 90% for both cohorts. However, **612 of 701 agent-marked PRs (87.3%) are disclosure-only** (self-reported AI-use disclosure without a bot, branch, body, or commit marker).
- **Cline (`cline/cline`):** 296 in-scope PRs (`cline/cline#15145` returns 404 on GitHub). The 23 agent-marked PRs had 65.2% formal human review vs. 76.6% for other PRs, and a lower settled merge rate (59.0% vs. 74.2%).

## Combined rates

- **Agent-marked formal human review:** **withheld.** 76.4% of agent-marked PRs (1,163 of 1,522) sit in `modelcontextprotocol/servers` (self-merge-heavy, single-author) and `kubernetes/kubernetes` (auto-merge-heavy).
- **Not-agent-marked formal human review:** equal-weight mean **79.1%**; capped pooled rate **79.1%** (cap 200 PRs per repository).

## Caveats

1. **Agent marks are floors:** IDE and local coding-agent use is invisible unless publicly marked or disclosed, and squash merges can strip commit trailers.
2. **Disclosure-only marks dominate Kubernetes:** 612 of 701 Kubernetes agent-marked PRs are self-reported AI-use disclosures only.
3. **Single-author skew in MCP servers:** all 462 in-scope merged PRs in `modelcontextprotocol/servers` are by one author.
4. **Small groups:** Bitcoin Core (2 merged, 16 settled) and Cline (23 merged; 15 reviewed, 8 unreviewed) agent cohorts are small; groups under 20 are marked `*`.
5. **Automated classifier audit:** the 101-PR audit (`audit/classifier_audit.md`) was agent-assisted, not human.
6. **Descriptive, not causal:** these numbers describe public GitHub records in a fixed 90-day window and do not establish causation.
