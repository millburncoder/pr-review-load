#!/usr/bin/env python3
"""Draw a blind sample of unmarked pull requests for a person to label.

The detector was tuned on this dataset, so its recall has to be measured by
someone reading pull requests without seeing what the rules decided. Fill in
``discloses_ai_use`` with yes, no or unsure.

Usage:
    python scripts/draw_recall_sample.py --out audit/recall_sample_to_label.csv
"""

from __future__ import annotations

import argparse
import csv
import random
from pathlib import Path

from pr_review_load.slim import read_slim

SEED = 20261231


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--slim", default="data/prs-2026-12-31.csv.gz")
    parser.add_argument("--per-repo", type=int, default=50)
    parser.add_argument("--out", default="audit/recall_sample_to_label.csv")
    args = parser.parse_args()

    by_repo: dict[str, list[int]] = {}
    for row in read_slim(args.slim):
        if row["in_main_metrics"] and not row["agent_marked"]:
            by_repo.setdefault(row["repo"], []).append(row["number"])
    rng = random.Random(SEED)
    picks = [
        (repo, number)
        for repo in sorted(by_repo)
        for number in rng.sample(sorted(by_repo[repo]), min(args.per_repo, len(by_repo[repo])))
    ]
    if Path(args.out).exists():
        parser.error(f"{args.out} already exists; it may hold labels, so it is not overwritten")
    with open(args.out, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["repo", "number", "url", "discloses_ai_use", "notes"])
        for repo, number in picks:
            writer.writerow([repo, number, f"https://github.com/{repo}/pull/{number}", "", ""])
    print(f"wrote {len(picks)} pull requests to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
