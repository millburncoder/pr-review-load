# Agent-marked pull requests and human review before merge

**Window:** `2026-10-01T00:00:00+00:00` to `2026-12-30T00:00:00+00:00` (90 days, UTC, complete census)  
**Collected:** December 31, 2026 (replaces the December 30 collection, which had no review timestamps)  
**Repositories:** `bitcoin/bitcoin`, `modelcontextprotocol/servers`, `python/cpython`, `kubernetes/kubernetes`, `cline/cline`  
**Reproducibility:** Every aggregate below recomputes from `data/prs-2026-12-31.csv.gz` via `python scripts/reproduce_from_slim.py --check`.

## Question

Of the pull requests that merged across five active public repositories over 90 days, how many carried a public coding-agent mark, and how often did a human other than the author review them before merge?

## Answer

**There is no clear difference in human review between agent-marked and other pull requests.**

- **CPython:** the 11-point gap comes from one author, who opened 125 of the 383 agent-marked pull requests. Without that author it is +6.6 points, and both intervals include zero.
- **Kubernetes:** every in-scope pull request in both groups was reviewed by another person before merge.
- **Cline:** only 26 pull requests are agent-marked, and the interval includes zero.
- **Bitcoin Core and MCP servers are not compared.** Bitcoin has 16 agent-marked pull requests. MCP servers has no unmarked ones, and one maintainer opened and merged all 462.

## Headline results

Groups smaller than 20 pull requests are marked `*` and should not be over-read.

| Repository | In scope | Agent-marked | Agent any review | Other any review | Agent formal review | Other formal review |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `bitcoin/bitcoin` | 388 | 4.1% (16/388) | 100.0% (16/16)* | 99.7% (371/372) | 100.0% (16/16)* | 89.0% (331/372) |
| `modelcontextprotocol/servers` | 462 | 100.0% (462/462) | 0.0% (0/462) | n/a | 0.0% (0/462) | n/a |
| `python/cpython` | 1,647 | 23.3% (383/1,647) | 64.8% (248/383) | 75.9% (960/1,264) | 64.5% (247/383) | 75.9% (960/1,264) |
| `kubernetes/kubernetes` | 1,123 | 67.3% (756/1,123) | 100.0% (756/756) | 100.0% (367/367) | 65.9% (498/756) | 71.7% (263/367) |
| `cline/cline` | 296 | 8.8% (26/296) | 69.2% (18/26) | 75.6% (204/270) | 69.2% (18/26) | 75.6% (204/270) |

"Any review" counts a formal GitHub review or a comment review signal (inline comment, ACK, LGTM, `/lgtm`, `/approve`) from another human before the merge.

## Review gaps

Gaps are agent-marked minus other, in percentage points, with 95% intervals from resampling authors. Kubernetes covers pull requests opened after 2026-08-12.

One interval excludes zero: Kubernetes formal reviews without the top author (+0.5 to +17.9). Treat it with caution. It is one of several looks at the data, and it reflects which review channel was used, since every pull request was reviewed.

| Repository | Review | Gap | Gap without top marked author | Within-author gap | Top author's marked PRs |
| --- | --- | ---: | ---: | ---: | ---: |
| `python/cpython` | any | -11.2 (-32.2 to +16.6) | +6.6 (-8.0 to +19.7) | -3.3 (39 authors) | 125 of 383 |
| `python/cpython` | formal only | -11.5 (-32.7 to +16.6) | +6.6 (-8.0 to +19.7) | -3.5 (39 authors) | 125 of 383 |
| `kubernetes/kubernetes` | any | 0.0 | 0.0 | 0.0 (46 authors) | 156 of 733 |
| `kubernetes/kubernetes` | formal only | -2.2 (-17.6 to +15.9) | +9.3 (+0.5 to +17.9) | +7.6 (46 authors) | 156 of 733 |
| `cline/cline` | any | -6.3 (-19.3 to +8.3) | -2.6 (-18.1 to +7.3) | -3.4 (3 authors) | 11 of 26 |
| `cline/cline` | formal only | -6.3 (-19.3 to +8.3) | -2.6 (-18.1 to +7.3) | -3.4 (3 authors) | 11 of 26 |

Leaving out each author in turn changes the sign of the formal-review gap for 1 of 387 authors in CPython, 1 of 264 in Kubernetes and none of 41 in Cline.

## Kubernetes by disclosure answer

Kubernetes added an AI-use question to its pull request template on 2026-08-12. Older pull requests were mostly never asked, so counting them as "other" mixed age with AI use. This table covers pull requests opened after the change.

| Group | Merged | Formal review | Settled merge rate | Median hours to merge |
| --- | ---: | ---: | ---: | ---: |
| Answered YES or described AI use | 694 | 64.8% | 82.4% (694/842) | 57.0 |
| Answered NO | 108 | 60.2% | 87.1% (108/124) | 33.7 |
| Blank, missing or unclear | 238 | 70.2% | 64.3% (238/370) | 193.8 |

Pull requests answering NO merged slightly more often and faster than those answering YES. Blank or missing answers are unknown, not NO.

## Scope and exclusions

| Repository | Collected | Excluded (backports + automation) | In scope | Bot-merged | Formal review only after merge |
| --- | ---: | ---: | ---: | ---: | ---: |
| `bitcoin/bitcoin` | 420 | 32 (32 + 0) | 388 | 0.0% | 2 |
| `modelcontextprotocol/servers` | 490 | 28 (5 + 23) | 462 | 0.0% | 1 |
| `python/cpython` | 3,849 | 2,202 (2,191 + 11) | 1,647 | 0.0% | 11 |
| `kubernetes/kubernetes` | 1,219 | 96 (96 + 0) | 1,123 | 100.0% | 4 |
| `cline/cline` | 296 | 0 (0 + 0) | 296 | 0.3% | 2 |

## Comment signals, test touches, and settled merge rate

| Repository | Agent comment signal | Other comment signal | Agent test touch | Other test touch | Agent merge rate | Other merge rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `bitcoin/bitcoin` | 100.0% (16/16)* | 88.7% (330/372) | 81.2% (13/16)* | 73.1% (272/372) | 38.1% (16/42) | 70.1% (372/531) |
| `modelcontextprotocol/servers` | 0.0% (0/462) | n/a | 81.0% (374/462) | n/a | 87.5% (462/528) | 0.0% (0/146) |
| `python/cpython` | 35.8% (137/383) | 40.3% (509/1,264) | 72.8% (279/383) | 53.2% (673/1,264) | 77.7% (383/493) | 76.7% (1,264/1,649) |
| `kubernetes/kubernetes` | 92.6% (700/756) | 87.7% (322/367) | 86.2% (652/756) | 78.2% (287/367) | 79.0% (756/957) | 46.6% (367/788) |
| `cline/cline` | 26.9% (7/26) | 20.4% (55/270) | 84.6% (22/26) | 80.0% (216/270) | 55.3% (26/47) | 75.0% (270/360) |

The Kubernetes "other" merge rate includes pull requests opened before the template change, many of them old. Use the disclosure-answer table for Kubernetes instead. In MCP servers, no pull request without an agent mark merged, because one maintainer's own pull requests are the only ones that merged.

## Median time to merge (hours), split by formal human review

A short unreviewed median often reflects self-merge or auto-merge rather than faster review.

| Repository | Agent reviewed (h) | Agent unreviewed (h) | Other reviewed (h) | Other unreviewed (h) |
| --- | ---: | ---: | ---: | ---: |
| `bitcoin/bitcoin` | 862.33 (n=16)* | n/a | 261.78 (n=331) | 29.34 (n=41) |
| `modelcontextprotocol/servers` | n/a | 0.91 (n=462) | n/a | n/a |
| `python/cpython` | 118.36 (n=247) | 104.48 (n=136) | 88.89 (n=960) | 13.84 (n=304) |
| `kubernetes/kubernetes` | 164.62 (n=498) | 7.01 (n=258) | 434.43 (n=263) | 20.18 (n=104) |
| `cline/cline` | 25.33 (n=18)* | 3.14 (n=8)* | 44.90 (n=204) | 0.68 (n=66) |

## Strongest signal behind each mark

| Repository | Bot or app | Branch | Body marker | Commit trailer | Disclosure only |
| --- | ---: | ---: | ---: | ---: | ---: |
| `bitcoin/bitcoin` | 0 | 1 | 0 | 1 | 14 |
| `modelcontextprotocol/servers` | 0 | 0 | 460 | 2 | 0 |
| `python/cpython` | 0 | 31 | 173 | 130 | 49 |
| `kubernetes/kubernetes` | 0 | 5 | 84 | 0 | 667 |
| `cline/cline` | 2 | 2 | 16 | 3 | 3 |

## Combined rates

- **Agent-marked:** **withheld.** 74.1% of agent-marked PRs (1,218 of 1,643) sit in `modelcontextprotocol/servers` and `kubernetes/kubernetes`.
- **Not agent-marked:** equal-weight mean of four repositories, **87.8%** for any human review and **78.0%** for formal review. All four exceed the 200-PR cap, so a capped pooled rate would be the same number.

## What changed since the first release

The first release suggested that agent-marked pull requests get less human review. A peer review found that the data does not support that. These figures replace the first release:

- **Review now means any human review.** Formal GitHub reviews alone missed approvals given as `/lgtm`, `/approve` or ACK comments.
- **Reviews after the merge no longer count.** Timestamps are now collected. This removed 20 formal reviews, including the only one in `modelcontextprotocol/servers`.
- **Plain-language disclosures are detected.** 121 more in-scope merged pull requests and 122 more closed ones are now marked. The earlier audit had reported no missed marks.
- **CPython's merge-rate difference disappeared.** It was 86.8% against 74.7%. It is now 77.7% against 76.7%, because many missed marks were on closed pull requests.
- **Three bots with ordinary user accounts no longer count as people:** `DrahtBot`, `k8s-triage-robot` and `bedevere-bot`.
- **Kubernetes is compared only after its template began asking about AI use** (2026-08-12).
- **Gaps come with author-clustered intervals** and are repeated without the most prolific agent-marked author.

## Caveats

1. **Agent marks are floors.** IDE and local coding-agent use is invisible unless marked or disclosed, and squash merges can strip commit trailers.
2. **Recall is not measured.** The disclosure patterns were written by reading this dataset. A blind sample is ready for human labelling in `audit/recall_sample_to_label.csv`.
3. **A mark is not authorship.** Disclosures range from fully generated PRs to AI used only for tests or wording.
4. **Few authors, wide intervals.** Pull requests by one author are not independent.
5. **The robustness checks were chosen after seeing the data.** They test the first release's claim. They are not evidence for the opposite claim.
6. **Descriptive, not causal.** These numbers describe public GitHub records in a fixed window.
