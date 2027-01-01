# Classifier audit

Both checks below were **agent-assisted, not human**. Neither measures recall.

## Correction to the first audit

The first release reported 0 errors in a 101-PR sample and 0 leftover markers across the census. The second claim was wrong. The scan looked for the markers the rules already used, so it could not find disclosures phrased any other way.

## Second check, December 31, 2026

An agent read the text around every AI-related phrase in unmarked pull requests, then compared that reading with the extended rules.

| Check | Result |
| --- | ---: |
| In-scope merged PRs newly marked | 121 |
| Closed, unmerged PRs newly marked | 122 |
| PRs that lost a mark | 0 |
| Wrong marks found among the new matches, and fixed | 2 |
| Kubernetes disclosure-only marks sampled and read | 45 |
| Of those, disclosures that did not say AI was used | 0 |
| Disclosures found by reading that the rules still miss | 1 |

- The two wrong marks were "AI assisted test debugging" and template text inside an unclosed comment. Both are now tests.
- The remaining miss is `python/cpython#160318`, which mentions the tool only in an informal commit message.
- A few cases are judgment calls. For example, `bitcoin/bitcoin#36539` used a language model for an earlier draft, and it is marked.

## What is still unknown

The patterns were written by reading this dataset, so these results overstate how well they would work on new data. Recall needs a person who has not seen the rules' output.

`audit/recall_sample_to_label.csv` holds 200 unmarked in-scope pull requests, 50 per repository, drawn with `scripts/draw_recall_sample.py` (seed `20261231`). To measure recall, open each link, fill in `discloses_ai_use`, and count the yes answers.
