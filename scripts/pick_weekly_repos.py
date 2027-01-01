#!/usr/bin/env python3
"""Pick this week's public repositories. Stdlib only."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pr_review_load.weekly_pick import (  # noqa: E402
    GitHubGET,
    load_config,
    load_scanned_history,
    parse_queue,
    pick_weekly_repos,
    utc_today,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Pick public repositories for the weekly scan.")
    parser.add_argument("--date", default=None, help="UTC date YYYY-MM-DD. Defaults to today.")
    parser.add_argument("--queue", default=str(ROOT / "config" / "weekly-queue.txt"))
    parser.add_argument("--scanned-file", default=None, help="Optional scanned-history file")
    parser.add_argument("--json", action="store_true", help="Print the full pick record as JSON")
    parser.add_argument("--limit", type=int, default=None, help="Override repos per week")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    config = load_config()
    scanned_file = Path(args.scanned_file) if args.scanned_file else None
    scanned, source = load_scanned_history(ROOT, scanned_file=scanned_file)
    result = pick_weekly_repos(
        day=utc_today(args.date),
        getter=GitHubGET(),
        queue=parse_queue(Path(args.queue)),
        scanned=scanned,
        published=config.get("published_repos") or [],
        config=config,
        limit=args.limit,
    )
    result["scanned_source"] = source
    if args.json:
        json.dump(result, sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        for repo in result["repos"]:
            print(repo)
        if result.get("reason"):
            print(result["reason"], file=sys.stderr)
        if not result["repos"]:
            return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
