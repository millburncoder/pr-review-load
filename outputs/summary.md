# Combined summary

Run at: 2027-01-01T00:46:11+00:00
Snapshot window: 2026-10-01T00:00:00+00:00 to 2026-12-30T00:00:00+00:00 (merge date, UTC)
Window length: 90 days
Authenticated: True
Selection: Pull requests merged in the window. Complete census. Agent marks are a floor. Backports and non-agent automation are excluded from main metrics.

Main metrics exclude backports and non-agent automation. Any human review counts a formal GitHub review or a comment review signal (inline comment, ACK, LGTM, /lgtm, /approve) from a human other than the author. Formal human review counts GitHub review objects only. Reviews and comments made after the merge are not counted. Self-merge is computed only among pull requests merged by a human; bot-performed merges are reported separately. Minimum-count caveat: groups smaller than 20 pull requests are marked [small group] and should not be over-read. Every figure is dated by the snapshot window above.

Significant-repo filter: org-owned or at least 10 stars. Per-repo results remain primary.

| Repo | Collected | Excluded | In scope | Agent-marked | Agent any review | Other any review | Agent formal review | Other formal review | Bot-merged |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| bitcoin/bitcoin | 420 | 32 | 388 | 4.1% (16/388) | 100.0% (16/16) [small group] | 99.7% (371/372) | 100.0% (16/16) [small group] | 89.0% (331/372) | 0.0% (0/388) |
| modelcontextprotocol/servers | 490 | 28 | 462 | 100.0% (462/462) | 0.0% (0/462) | n/a | 0.0% (0/462) | n/a | 0.0% (0/462) |
| python/cpython | 3849 | 2202 | 1647 | 23.3% (383/1647) | 64.8% (248/383) | 75.9% (960/1264) | 64.5% (247/383) | 75.9% (960/1264) | 0.0% (0/1647) |
| kubernetes/kubernetes | 1219 | 96 | 1123 | 67.3% (756/1123) | 100.0% (756/756) | 100.0% (367/367) | 65.9% (498/756) | 71.7% (263/367) | 100.0% (1123/1123) |
| cline/cline | 296 | 0 | 296 | 8.8% (26/296) | 69.2% (18/26) | 75.6% (204/270) | 69.2% (18/26) | 75.6% (204/270) | 0.3% (1/296) |

## Review gap, agent-marked minus other (percentage points)

Intervals are 95% bootstrap intervals that resample authors, because pull requests by one author are not independent. Only repositories with at least 20 pull requests in both groups are compared.

| Repo | Measure | Marked | Other | Gap | Gap without top marked author | Within-author gap | Top marked author's share |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| python/cpython | any review | 64.8% (n=383) | 75.9% (n=1264) | -11.2 (-32.2 to +16.6) | +6.6 (-8.0 to +19.7) | -3.3 (39 authors) | 32.6% of 383 |
| python/cpython | formal review | 64.5% (n=383) | 75.9% (n=1264) | -11.5 (-32.7 to +16.6) | +6.6 (-8.0 to +19.7) | -3.5 (39 authors) | 32.6% of 383 |
| kubernetes/kubernetes | any review | 100.0% (n=733) | 100.0% (n=307) | 0.0 (+0.0 to +0.0) | 0.0 (+0.0 to +0.0) | 0.0 (46 authors) | 21.3% of 733 |
| kubernetes/kubernetes | formal review | 64.9% (n=733) | 67.1% (n=307) | -2.2 (-17.6 to +15.9) | +9.3 (+0.5 to +17.9) | +7.6 (46 authors) | 21.3% of 733 |
| cline/cline | any review | 69.2% (n=26) | 75.6% (n=270) | -6.3 (-19.3 to +8.3) | -2.6 (-18.1 to +7.3) | -3.4 (3 authors) | 42.3% of 26 |
| cline/cline | formal review | 69.2% (n=26) | 75.6% (n=270) | -6.3 (-19.3 to +8.3) | -2.6 (-18.1 to +7.3) | -3.4 (3 authors) | 42.3% of 26 |

- bitcoin/bitcoin: not compared, one group has fewer than 20 pull requests.
- modelcontextprotocol/servers: not compared, one of the two groups is empty.
- kubernetes/kubernetes: only pull requests opened after 2026-08-12T14:49:40Z, when the template began asking about AI use.

## kubernetes/kubernetes: outcomes by AI-disclosure answer

Pull requests opened after 2026-08-12T14:49:40Z only. 83 in-scope merged pull requests opened earlier are left out.

| Group | Merged | Any review | Formal review | Settled merge rate | Median hours to merge |
| --- | ---: | ---: | ---: | ---: | ---: |
| Answered YES or described AI use | 694 | 100.0% (694/694) | 64.8% (450/694) | 82.4% (694/842) | 57.0 |
| Answered NO | 108 | 100.0% (108/108) | 60.2% (65/108) | 87.1% (108/124) | 33.7 |
| Blank, missing or unclear | 238 | 100.0% (238/238) | 70.2% (167/238) | 64.3% (238/370) | 193.8 |
| All agent-marked | 733 | 100.0% (733/733) | 64.9% (476/733) | 80.1% (733/915) | 66.2 |
| All other | 307 | 100.0% (307/307) | 67.1% (206/307) | 72.9% (307/421) | 120.1 |

## Combined rates

Per-repo results are primary. Combined rates cap each repository's influence at 200 pull requests and also report an equal-weight mean of repo-level rates. Combined rates are withheld when at least half of the cohort sits in self-merge-heavy, auto-merge-heavy, or single-author repositories.

- Agent-marked any human review: withheld. Combined rate withheld: the sample is concentrated in self-merge, auto-merge, or single-author repositories. Per-repo results remain primary.
- Not-agent-marked any human review: 87.8% (equal-weight mean of 4 repositories).
- Agent-marked formal human review: withheld. Combined rate withheld: the sample is concentrated in self-merge, auto-merge, or single-author repositories. Per-repo results remain primary.
- Not-agent-marked formal human review: 78.0% (equal-weight mean of 4 repositories).
- Agent-marked sample concentration: 74.1% of agent-marked PRs sit in modelcontextprotocol/servers (self_merge_heavy, single_author), kubernetes/kubernetes (auto_merge_heavy).

Per-repo results remain primary.
