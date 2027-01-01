# Architecture Decision Records

Short records of the key methodological and publication decisions in `pr-review-load`. Each record states only the rationale actually documented in project notes, code, or pull request descriptions; where a reason was not recorded at the time of the decision, the record says `Reason not recorded.`

| ADR | Decision | Status |
| --- | --- | --- |
| [0001](0001-repo-selection.md) | Repository selection | Accepted |
| [0002](0002-window-and-snapshot-dating.md) | 90-day window and snapshot dating | Accepted |
| [0003](0003-agent-detection-rules.md) | Agent detection rules and limits | Accepted |
| [0004](0004-bot-and-backport-exclusion.md) | Bot and backport exclusion | Accepted |
| [0005](0005-human-review-definition.md) | What counts as a human review | Accepted |
| [0006](0006-comment-review-signal.md) | Comment-review signal | Accepted |
| [0007](0007-significant-repo-filter.md) | Significant-repo filter | Accepted |
| [0008](0008-repo-weight-cap-and-withholding.md) | Repo weight cap and combined rate withholding | Accepted |
| [0009](0009-disclosure-only-marks.md) | Disclosure-only marks counted as agent-marked | Accepted |
| [0010](0010-automated-classifier-audit.md) | Automated classifier audit | Superseded in part |
| [0011](0011-slim-dataset-publication.md) | Publishing a slim dataset only | Accepted |
| [0012](0012-any-review-before-merge.md) | Any human review, counted only before the merge | Accepted |
| [0013](0013-author-clustering.md) | Author-clustered gaps and a pseudonymous author key | Accepted |
| [0014](0014-disclosure-prompt-cohort.md) | Compare Kubernetes only after its template asked about AI use | Accepted |
| [0015](0015-weekly-scan.md) | Weekly AI-free repository scans | Accepted |
