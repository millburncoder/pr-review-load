# pr-review-load

A Python CLI and slim public dataset measuring, from **public GitHub data only**, how often merged pull requests carry a public coding-agent mark and how often a human other than the author reviewed them before merge.

The question is about trust and human review, not agent volume: of the work that landed across five public open-source repositories, how often did another human review it, how often did it touch test files, and how often did closed PRs merge?

## What it measures

For each repository over a 90-day merge-date window (`2026-10-01T00:00:00+00:00` to `2026-12-30T00:00:00+00:00` UTC, collected December 30, 2026; complete census):

- **In-scope merged PRs**: merged PRs excluding backports, cherry-picks, and non-agent automation (coding-agent bots stay included).
- **Agent-marked share**: share of in-scope merged PRs carrying a public coding-agent signal (bot account, branch prefix, body marker, commit trailer, or self-reported AI-use disclosure).
- **Formal human review**: share of in-scope merged PRs with at least one GitHub pull request review object from a non-bot account other than the author (including `COMMENTED`, `APPROVED`, and `CHANGES_REQUESTED`).
- **Comment review signal**: separate secondary measure counting inline review comments from another human, or issue comments matching documented review phrases (`/lgtm`, `/approve`, `/hold`, `ACK`, `UTACK`, `NACK`, `Acked-by`, `Reviewed-by`, `Tested-by`, `LGTM`).
- **Test files touched**: share of in-scope merged PRs whose changed file list includes a test file.
- **Settled merge rate**: among in-scope PRs closed in the window (merged by `merged_at`, closed-unmerged by `closed_at` with null `merged_at`, excluding still-open PRs, spam, non-agent bots, backports, and non-agent automation), the share that merged.
- **Median time to merge**: split by whether the PR received a formal human review before merge.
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

Every aggregate in `outputs/summary.json`, `outputs/summary.csv`, and `outputs/summary.md` recomputes offline from `data/prs-2026-12-30.csv.gz` alone (no GitHub API access required):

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
  --days 90 --snapshots snapshots-local

pr-review-load analyze bitcoin/bitcoin modelcontextprotocol/servers python/cpython kubernetes/kubernetes cline/cline \
  --from-snapshots snapshots-local --out outputs-local
```

Multi-repo runs apply the significant-repo filter by default (organization-owned or at least `--min-stars 10`; pass `--no-significant-filter` to disable).

## Results (Oct 1 to Dec 30, 2026 UTC, collected Dec 30, 2026)

Per-repo results are primary. Groups smaller than 20 pull requests are marked `*` and should not be over-read.

| Repository | Collected | Excluded | In scope | Agent-marked | Agent formal review | Other formal review | Agent comment signal | Other comment signal | Agent test touch | Other test touch | Agent merge rate | Other merge rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `bitcoin/bitcoin` | 420 | 32 | 388 | 0.5% (2/388) | 100.0% (2/2)* | 89.9% (347/386) | 100.0% (2/2)* | 99.7% (385/386) | 100.0% (2/2)* | 73.3% (283/386) | 12.5% (2/16)* | 69.3% (386/557) |
| `modelcontextprotocol/servers` | 490 | 28 | 462 | 100.0% (462/462) | 0.2% (1/462) | n/a | 0.0% (0/462) | n/a | 81.0% (374/462) | n/a | 88.0% (462/525) | 0.0% (0/150) |
| `python/cpython` | 3,849 | 2,202 | 1,647 | 20.3% (334/1,647) | 61.7% (206/334) | 77.1% (1,012/1,313) | 33.2% (111/334) | 42.0% (552/1,313) | 75.1% (251/334) | 53.4% (701/1,313) | 86.8% (334/385) | 74.7% (1,313/1,757) |
| `kubernetes/kubernetes` | 1,219 | 96 | 1,123 | 62.4% (701/1,123) | 65.3% (458/701) | 72.7% (307/422) | 93.0% (652/701) | 90.3% (381/422) | 85.6% (600/701) | 80.3% (339/422) | 81.6% (701/859) | 47.6% (422/886) |
| `cline/cline` | 296 | 0 | 296 | 7.8% (23/296) | 65.2% (15/23) | 76.6% (209/273) | 30.4% (7/23) | 20.5% (56/273) | 82.6% (19/23) | 80.2% (219/273) | 59.0% (23/39) | 74.2% (273/368) |

![Formal human review before merge, by agent mark](outputs/charts/human_review_before_merge.png)

**Combined rates:**

- **Agent-marked formal human review:** **withheld.** 76.4% of agent-marked PRs (1,163 of 1,522) sit in `modelcontextprotocol/servers` (self-merge-heavy, single-author) and `kubernetes/kubernetes` (auto-merge-heavy), exceeding the 50% concentration threshold.
- **Not-agent-marked formal human review:** equal-weight mean **79.1%**; capped pooled rate **79.1%** (cap 200 PRs per repository).

See `WRITEUP.md` for full per-repo breakdowns including median time to merge (reviewed vs. unreviewed) and agent-signal reliability.

## Caveats and limitations

- **Counts are minimums (floors):** IDE-assisted and local coding-agent work leaves no public mark unless the author discloses it, and squash merges can strip commit trailers.
- **Kubernetes marks are mostly disclosures:** 612 of Kubernetes' 701 agent-marked PRs (87.3%) are marked only by a self-reported AI-use disclosure ("YES"), not by an agent bot, branch prefix, body marker, or commit trailer.
- **MCP servers is a single-author repository in this window:** all 462 in-scope merged PRs in `modelcontextprotocol/servers` were opened and self-merged by one author.
- **Small groups:** Bitcoin Core's agent-marked group has only 2 merged PRs (16 settled closed PRs), and Cline's agent-marked group has 23 merged PRs (with 15 reviewed and 8 unreviewed). Groups smaller than 20 are marked `*` and should not be over-read.
- **Combined agent review rate is withheld:** 76.4% of all agent-marked PRs come from Kubernetes and MCP servers, so a single combined agent review rate would mostly reflect those two workflows.
- **Cline count is 296:** `cline/cline#15145` now returns HTTP 404 on GitHub, so the Dec 30 enriched collection has 296 merged PRs for Cline (down from 297 in an earlier pass).
- **Automated audit, not human:** the 101-PR classifier audit (`audit/classifier_audit.md`) was agent-assisted and automated, not a human adjudication.
- **Descriptive, not causal:** differences between agent-marked and other PRs reflect repository workflows, contributor norms, and disclosure habits as much as tool effects.
- **Fixed window:** all figures cover `2026-10-01T00:00:00+00:00` to `2026-12-30T00:00:00+00:00` (UTC), collected December 30, 2026.

## Method, decisions, and data

- **Detection and exclusion rules:** `config/agent_rules.yaml` (packaged at `src/pr_review_load/agent_rules.yaml`).
- **Architecture Decision Records (ADRs):** `docs/adr/` documents the key methodological and publication decisions and states plainly where a reason was not recorded.
- **Data notice:** `DATA.md` explains what was removed from the slim dataset, third-party terms, and how to request removal.
- **License:** MIT for code (`LICENSE`).
