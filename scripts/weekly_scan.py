#!/usr/bin/env python3
"""Run the weekly AI-free collect and analyze scan."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pr_review_load.weekly_pick import utc_today  # noqa: E402
from pr_review_load.weekly_scan import run_weekly_scan  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Collect and analyze this week's public repositories.")
    parser.add_argument("--date", default=None, help="UTC date YYYY-MM-DD. Defaults to today.")
    parser.add_argument(
        "--repos",
        nargs="*",
        default=None,
        help="Optional owner/name overrides. Skips the picker when set.",
    )
    parser.add_argument("--max-prs", type=int, default=0, help="Sample cap for merged PRs. 0 means auto.")
    parser.add_argument(
        "--out",
        default=None,
        help="Directory that will contain weekly/<week>/. Defaults to the checkout weekly/ folder.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    repos = args.repos or None
    try:
        result = run_weekly_scan(
            day=utc_today(args.date),
            repos=repos,
            max_prs=args.max_prs,
            out_root=Path(args.out) if args.out else None,
            root=ROOT,
        )
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(json.dumps({"week_dir": result["week_dir"], "repos": result["run"]["succeeded"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
