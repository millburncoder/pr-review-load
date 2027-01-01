# pr-review-load

A Python CLI and slim public dataset measuring, from **public GitHub data only**, how often merged pull requests carry a public coding-agent mark and how often a human other than the author reviewed them before merge.

The question is about trust and human review, not agent volume: of the work that landed across five public open-source repositories, how often did another human review it, how often did it touch test files, and how often did closed PRs merge?

## What it measures

For each repository over a 90-day merge-date window (`2026-10-01T00:00:00+00:00` to `2026-12-30T00:00:00+00:00` UTC, collected December 31, 2026; complete census):

- **In-scope merged PRs**: merged PRs excluding backports, cherry-picks, and non-agent automation (coding-agent bots stay included).
- **Agent-marked share**: share of in-scope merged PRs carrying a public coding-agent signal (bot account, branch prefix, body marker, commit trailer, or self-reported AI-use disclosure, including plain sentences such as "This change was written with Claude").
- **Any human review** (headline): share of in-scope merged PRs with a formal review or a comment review signal from another human before the merge.
- **Formal human review**: share of in-scope merged PRs with at least one GitHub pull request review object from a non-bot account other than the author, submitted before the merge (including `COMMENTED`, `APPROVED`, and `CHANGES_REQUESTED`).
- **Comment review signal**: separate secondary measure counting, before the merge, inline review comments from another human or issue comments matching documented review phrases (`/lgtm`, `/approve`, `/hold`, `ACK`, `UTACK`, `NACK`, `Acked-by`, `Reviewed-by`, `Tested-by`, `LGTM`).
- **Test files touched**: share of in-scope merged PRs whose changed file list includes a test file.
- **Settled merge rate**: among in-scope PRs closed in the window (merged by `merged_at`, closed-unmerged by `closed_at` with null `merged_at`, excluding still-open PRs, spam, non-agent bots, backports, and non-agent automation), the share that merged.
- **Median time to merge**: split by whether the PR received a formal human review before merge.
- **Review gap**: agent-marked minus other, with author-clustered intervals, without the top agent-marked author, leaving out each author in turn, and within authors who have both kinds of PR.
- **Agent and signal-reliability breakdown**: counts by agent product and strongest public signal.

## Quick start

Requires Python 3.9 or newer.

```bash
git clone https://github.com/millburncoder/pr-review-load.git
cd pr-review-load
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python -m pytest -q
```

## Reproduce published numbers from the slim dataset

Every aggregate in `outputs/summary.json`, `outputs/summary.csv`, and `outputs/summary.md` recomputes offline from `data/prs-2026-12-31.csv.gz` alone (no GitHub API access required). This checks the arithmetic, not whether each pull request was classified correctly:

```bash
python scripts/reproduce_from_slim.py --check
```

To write a fresh copy of the summaries and charts into a new folder:

```bash
python scripts/reproduce_from_slim.py --out outputs-reproduced
```

## Re-collect fresh data from GitHub

Raw snapshots are not committed because they contain contributor usernames and pull request/comment text. You can re-collect public data directly from GitHub (using `GITHUB_TOKEN` or an authenticated `gh` CLI session):

```bash
pr-review-load collect bitcoin/bitcoin modelcontextprotocol/servers python/cpython kubernetes/kubernetes cline/cline \
  --days 90 --until 2026-12-30T00:00:00Z --snapshots snapshots-local

pr-review-load analyze bitcoin/bitcoin modelcontextprotocol/servers python/cpython kubernetes/kubernetes cline/cline \
  --from-snapshots snapshots-local --out outputs-local --slim-out outputs-local/prs.csv.gz
```

Multi-repo runs apply the significant-repo filter by default (organization-owned or at least `--min-stars 10`; pass `--no-significant-filter` to disable).

## Results (Oct 1 to Dec 30, 2026 UTC, collected Dec 31, 2026)

**There is no clear difference in human review between agent-marked and other pull requests.**

- **CPython:** the 11-point gap comes from one author, who opened 125 of the 383 agent-marked pull requests. Without that author it is +6.6 points, and both intervals include zero.
- **Kubernetes:** every in-scope pull request in both groups was reviewed by another person before merge.
- **Cline:** only 26 pull requests are agent-marked, and the interval includes zero.
- **Bitcoin Core and MCP servers are not compared.** Bitcoin has 16 agent-marked pull requests. MCP servers has no unmarked ones, and one maintainer opened and merged all 462.

Groups smaller than 20 pull requests are marked `*` and should not be over-read. This table covers every in-scope merged pull request. For Kubernetes, the chart and the gap table below use a smaller group: pull requests opened after its template began asking about AI use (733 agent-marked and 307 other, against 756 and 367 here). Any review is 100% in both.

| Repository | In scope | Agent-marked | Agent any review | Other any review | Agent formal review | Other formal review |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `bitcoin/bitcoin` | 388 | 4.1% (16/388) | 100.0% (16/16)* | 99.7% (371/372) | 100.0% (16/16)* | 89.0% (331/372) |
| `modelcontextprotocol/servers` | 462 | 100.0% (462/462) | 0.0% (0/462) | n/a | 0.0% (0/462) | n/a |
| `python/cpython` | 1,647 | 23.3% (383/1,647) | 64.8% (248/383) | 75.9% (960/1,264) | 64.5% (247/383) | 75.9% (960/1,264) |
| `kubernetes/kubernetes` | 1,123 | 67.3% (756/1,123) | 100.0% (756/756) | 100.0% (367/367) | 65.9% (498/756) | 71.7% (263/367) |
| `cline/cline` | 296 | 8.8% (26/296) | 69.2% (18/26) | 75.6% (204/270) | 69.2% (18/26) | 75.6% (204/270) |

![Human review before merge, by agent mark](outputs/charts/human_review_before_merge.png)

### Review gaps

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

![Review gap between agent-marked and other PRs](outputs/charts/review_gap_robustness.png)

**Combined rates:** the agent-marked rate is **withheld**, because 74.1% of agent-marked PRs (1,218 of 1,643) sit in `modelcontextprotocol/servers` and `kubernetes/kubernetes`. For other PRs, the equal-weight mean across four repositories is **87.8%** for any human review and **78.0%** for formal review.

See `WRITEUP.md` for merge rates, time to merge, test touches and signal reliability.

## What changed since the first release

The first release suggested that agent-marked pull requests get less human review. A peer review found that the data does not support that. These figures replace the first release:

- **Review now means any human review.** Formal GitHub reviews alone missed approvals given as `/lgtm`, `/approve` or ACK comments.
- **Reviews after the merge no longer count.** Timestamps are now collected. This removed 20 formal reviews, including the only one in `modelcontextprotocol/servers`.
- **Plain-language disclosures are detected.** 121 more in-scope merged pull requests and 122 more closed ones are now marked. The earlier audit had reported no missed marks.
- **CPython's merge-rate difference disappeared.** It was 86.8% against 74.7%. It is now 77.7% against 76.7%, because many missed marks were on closed pull requests.
- **Three bots with ordinary user accounts no longer count as people:** `DrahtBot`, `k8s-triage-robot` and `bedevere-bot`.
- **Kubernetes is compared only after its template began asking about AI use** (2026-08-12).
- **Gaps come with author-clustered intervals** and are repeated without the most prolific agent-marked author.

## Caveats and limitations

- **Counts are minimums (floors):** IDE-assisted and local coding-agent work leaves no public mark unless the author discloses it, and squash merges can strip commit trailers.
- **Recall is not measured:** the disclosure patterns were written by reading this dataset, so they look better here than they would elsewhere. `audit/recall_sample_to_label.csv` is a blind sample for a person to label.
- **A mark is not authorship:** disclosures range from fully generated PRs to AI used for tests or wording. In Kubernetes, 667 of 756 marks are disclosure-only.
- **One author can move a result:** pull requests by the same author are not independent, so a complete census still leaves wide intervals.
- **MCP servers is a single-author repository in this window.** Read it as a case study, not a comparison.
- **Deleted PRs:** `cline/cline#15145` and `modelcontextprotocol/servers#4831` no longer exist on GitHub and are not in this collection.
- **Automated audit, not human:** see `audit/classifier_audit.md`.
- **Descriptive, not causal:** differences reflect repository workflows, contributor norms and disclosure habits as much as tool effects.

## Weekly scans

Each Sunday at 06:00 UTC, `.github/workflows/weekly-scan.yml` picks five public repositories that have not been scanned yet, runs the same collect and analyze pipeline over the previous 90 days ending at that day's UTC midnight, and saves aggregate results. The scan uses GitHub APIs and plain Python only. It makes no model or AI calls.

Results land on the `weekly-results` branch under `weekly/<YYYY>-W<WW>/`: `summary.md`, `summary.json`, `summary.csv`, charts, a slim `prs.csv.gz` in the same format as `data/`, `run.json`, and a short README with the same caveats as this file. The workflow also uploads that folder as an artifact. Raw snapshots stay in a temporary directory and are never committed.

The picker reads `config/weekly-queue.txt` first. Edit that file to change the curated order: one `owner/name` per line, with an optional `#` comment. Already scanned repositories are listed in `config/scanned-repos.txt` on `weekly-results`. The five repositories in the published census are always skipped. When the queue cannot fill the week, discovery searches for public, non-fork, non-archived, organization-owned repositories with at least 1,000 stars, a push in the last 30 days, and at least 100 merged pull requests in the last 90 days. Those thresholds live in `config/weekly-scan.json`.

To run a scan locally:

```bash
python scripts/pick_weekly_repos.py
python scripts/weekly_scan.py --out weekly-local
```

Pass `--repos owner/name ...` to override the picker, and `--max-prs N` to sample. In GitHub Actions, use **Run workflow** on `weekly-scan` and fill the optional repository list.

The workflow uses `GITHUB_TOKEN` by default. That token can read public repositories, but its GraphQL budget is 1,000 points per hour, so a full five-repo census is often sampled. For a complete census, add a fine-grained personal access token as the repository secret `PR_REVIEW_LOAD_TOKEN` with read-only access to public repositories. The workflow prefers that secret when it is present and never prints token values.

## Method, decisions, and data

- **Detection and exclusion rules:** `config/agent_rules.yaml` (packaged at `src/pr_review_load/agent_rules.yaml`).
- **Architecture Decision Records (ADRs):** `docs/adr/` documents the key methodological and publication decisions and states plainly where a reason was not recorded.
- **Data notice:** `DATA.md` explains what was removed from the slim dataset, third-party terms, and how to request removal.
- **License:** MIT for code (`LICENSE`).
