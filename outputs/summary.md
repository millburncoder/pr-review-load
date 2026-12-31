# Combined summary

Run at: 2026-12-30T17:28:24+00:00
Snapshot window: 2026-10-01T00:00:00+00:00 to 2026-12-30T00:00:00+00:00 (merge date, UTC)
Window length: 90 days
Authenticated: False
Selection: Pull requests merged in the window. Complete census. Agent marks are a floor. Backports and non-agent automation are excluded from main metrics.

Main metrics exclude backports and non-agent automation. Formal human review is a GitHub review object from a human other than the author. Comment review signals are a separate measure. Self-merge is computed only among pull requests merged by a human; bot-performed merges are reported separately. Minimum-count caveat: groups smaller than 20 pull requests are marked [small group] and should not be over-read. Every figure is dated by the snapshot window above.

Significant-repo filter: org-owned or at least 10 stars. Per-repo results remain primary.

| Repo | Collected | Excluded | In scope | Agent-marked | Agent formal review | Other formal review | Agent comment signal | Other comment signal | Bot-merged |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| bitcoin/bitcoin | 420 | 32 | 388 | 0.5% (2/388) | 100.0% (2/2) [small group] | 89.9% (347/386) | 100.0% (2/2) [small group] | 99.7% (385/386) | 0.0% (0/388) |
| modelcontextprotocol/servers | 490 | 28 | 462 | 100.0% (462/462) | 0.2% (1/462) | n/a | 0.0% (0/462) | n/a | 0.0% (0/462) |
| python/cpython | 3849 | 2202 | 1647 | 20.3% (334/1647) | 61.7% (206/334) | 77.1% (1012/1313) | 33.2% (111/334) | 42.0% (552/1313) | 0.0% (0/1647) |
| kubernetes/kubernetes | 1219 | 96 | 1123 | 62.4% (701/1123) | 65.3% (458/701) | 72.7% (307/422) | 93.0% (652/701) | 90.3% (381/422) | 100.0% (1123/1123) |
| cline/cline | 296 | 0 | 296 | 7.8% (23/296) | 65.2% (15/23) | 76.6% (209/273) | 30.4% (7/23) | 20.5% (56/273) | 0.3% (1/296) |

## Combined rates

Per-repo results are primary. Combined rates cap each repository's influence at 200 pull requests and also report an equal-weight mean of repo-level rates. Combined rates are withheld when at least half of the cohort sits in self-merge-heavy, auto-merge-heavy, or single-author repositories.

- Agent-marked formal human review: withheld. Combined rate withheld: the sample is concentrated in self-merge, auto-merge, or single-author repositories. Per-repo results remain primary.
- Not-agent-marked formal human review: equal-weight 79.1%; capped pool 79.1% (cap 200 PRs per repo).
- Agent-marked sample concentration: 76.4% of agent-marked PRs sit in modelcontextprotocol/servers (self_merge_heavy, single_author), kubernetes/kubernetes (auto_merge_heavy).

Per-repo results remain primary.
