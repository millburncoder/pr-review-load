#!/usr/bin/env python3
"""Recompute every published aggregate in outputs/ from the slim dataset alone.

This checks the arithmetic from already classified rows. It cannot show that the
classifications themselves are right; see audit/classifier_audit.md for that.

Usage:
    python scripts/reproduce_from_slim.py --check
    python scripts/reproduce_from_slim.py --out outputs-reproduced
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Any

from pr_review_load.charts import write_charts
from pr_review_load.cli import _write_summary_csv, _write_summary_md
from pr_review_load.combine import combine_summaries
from pr_review_load.repos import significance_record
from pr_review_load.report import build_repo_summary
from pr_review_load.rules import load_rules
from pr_review_load.slim import read_slim

DEFAULT_SLIM = "data/prs-2026-12-31.csv.gz"


def compute_aggregates(
    slim_path: Path, published_run: dict[str, Any]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Recompute summaries. Only the window dates and repo order come from ``published_run``."""
    rules = load_rules()
    merged: dict[str, list[dict[str, Any]]] = defaultdict(list)
    unmerged: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in read_slim(slim_path):
        (merged if row["merged"] else unmerged)[row["repo"]].append(row)

    summaries = []
    for repo in published_run["repos"]:
        records = merged[repo]
        repo_meta = significance_record(
            repo,
            owner_type=records[0]["repo_owner_type"],
            stars=records[0]["repo_stars"],
            source="slim_dataset",
        )
        meta = {"since": published_run["since"], "until": published_run["until"]}
        summaries.append(
            build_repo_summary(repo, records, unmerged[repo], meta, repo_meta, rules)
        )
    combined = combine_summaries(summaries, merged, cap=published_run["combine_cap"])
    return summaries, combined


def _comparable(summary: dict[str, Any]) -> dict[str, Any]:
    """Drop collection metadata, which the slim dataset does not carry."""
    out = json.loads(json.dumps(summary))
    out.pop("window", None)
    (out.get("repository") or {}).pop("source", None)
    return out


def verify_against_published(slim_path: Path, published_dir: Path) -> list[str]:
    published = json.loads((published_dir / "summary.json").read_text(encoding="utf-8"))
    summaries, combined = compute_aggregates(slim_path, published["run"])
    errors: list[str] = []
    for old, new in zip(published["repos"], summaries):
        old, new = _comparable(old), _comparable(new)
        for key in sorted(set(old) | set(new)):
            if old.get(key) != new.get(key):
                errors.append(f"Mismatch in {old.get('repo')}.{key}")
    if len(published["repos"]) != len(summaries):
        errors.append("Mismatch in the number of repositories")
    if published["combined"] != json.loads(json.dumps(combined)):
        errors.append("Mismatch in combined summary")

    with tempfile.TemporaryDirectory() as tmp:
        _write_summary_csv(Path(tmp) / "summary.csv", summaries)
        _write_summary_md(Path(tmp) / "summary.md", summaries, published["run"], combined)
        for name in ("summary.csv", "summary.md"):
            if (Path(tmp) / name).read_bytes() != (published_dir / name).read_bytes():
                errors.append(f"Mismatch in {name}")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--slim", default=DEFAULT_SLIM, help="Path to the slim per-PR dataset.")
    parser.add_argument(
        "--published",
        default="outputs",
        help="Directory with the published summary files.",
    )
    parser.add_argument(
        "--out",
        default=None,
        help="Optional directory for recomputed summary.json, summary.csv, summary.md, and charts.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify recomputed aggregates match published outputs exactly.",
    )
    args = parser.parse_args(argv)
    slim_path, published_dir = Path(args.slim), Path(args.published)

    if args.out:
        run = json.loads((published_dir / "summary.json").read_text(encoding="utf-8"))["run"]
        summaries, combined = compute_aggregates(slim_path, run)
        out_dir = Path(args.out)
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "summary.json").write_text(
            json.dumps({"run": run, "repos": summaries, "combined": combined}, indent=2) + "\n",
            encoding="utf-8",
        )
        _write_summary_csv(out_dir / "summary.csv", summaries)
        _write_summary_md(out_dir / "summary.md", summaries, run, combined)
        write_charts(summaries, out_dir / "charts", window_label=f"{run['since']} to {run['until']}")
        print(f"Wrote recomputed aggregates and charts to {out_dir}")

    if args.check:
        errors = verify_against_published(slim_path, published_dir)
        if errors:
            for err in errors:
                print(f"ERROR: {err}", file=sys.stderr)
            return 1
        print(f"OK: every aggregate recomputed from {slim_path} matches {published_dir} exactly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
