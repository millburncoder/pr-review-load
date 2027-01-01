# ADR-0015: Weekly AI-free repository scans

- **Status:** Accepted
- **Date:** 2027-01-01

## Decision

1. Each week, pick five public repositories that have not been scanned yet and run the existing collect and analyze pipeline on a 90-day window ending at the run's UTC midnight.
2. Choose repositories first from the curated `config/weekly-queue.txt`, then from GitHub search when the queue cannot fill the week. Skip the five published census repositories and every repository already listed in the `weekly-results` scanned history.
3. Write only aggregate summaries, charts, a slim dataset, `run.json`, and a caveats README to `weekly/<YYYY>-W<WW>/` on the `weekly-results` branch. Keep raw snapshots in a temporary directory outside the checkout.
4. Use no language-model or other AI calls. If the available GitHub GraphQL budget cannot fit a full census, sample merged pull requests with the existing `--max-prs` option and record that the week was sampled.
5. Fail the run if published files contain usernames, emails, titles, bodies, or comment text.

## Rationale

- A weekly scan keeps the project measuring new public repositories without repeating the original five-repo census by hand.
- Reusing collect and analyze keeps the weekly numbers comparable to the published method.
- A curated queue lets the owner steer the first weeks; discovery keeps the scan going after the queue is exhausted.
- `GITHUB_TOKEN` is enough to start, but its lower rate limit cannot reliably finish five full censuses in one hour, so sampling is automatic and recorded.
- Publishing results on a separate branch keeps `main` as the tool and the original census.

## Consequences

The owner can edit the queue, optionally add `PR_REVIEW_LOAD_TOKEN`, and run the `weekly-scan` workflow. A later summarizer can read each week's folder without seeing raw GitHub text. Sampled weeks are labeled in `run.json` and the week README.
