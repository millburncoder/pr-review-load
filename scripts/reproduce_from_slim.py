#!/usr/bin/env python3
"""Recompute every published aggregate in outputs/ from data/prs-2026-12-30.csv.gz alone.

Usage:
    python scripts/reproduce_from_slim.py --check
    python scripts/reproduce_from_slim.py --out outputs-reproduced
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

from pr_review_load.agents import AGENT_ORDER, RELIABILITY_ORDER
from pr_review_load.charts import write_charts
from pr_review_load.cli import _write_summary_csv, _write_summary_md
from pr_review_load.combine import (
    CONCENTRATION_SHARE,
    DEFAULT_COMBINE_CAP,
    SINGLE_AUTHOR_SHARE,
    combined_metric,
    repo_is_auto_merge_heavy,
    repo_is_self_merge_heavy,
)
from pr_review_load.merge_rate import merge_rate_summary
from pr_review_load.metrics import SMALL_GROUP_N, _pct, cohort_summary

REPO_ORDER = [
    "bitcoin/bitcoin",
    "modelcontextprotocol/servers",
    "python/cpython",
    "kubernetes/kubernetes",
    "cline/cline",
]

WINDOW_SINCE = "2026-10-01T00:00:00+00:00"
WINDOW_UNTIL = "2026-12-30T00:00:00+00:00"


def _parse_bool(val: str) -> bool | None:
    if val == "":
        return None
    if val == "True":
        return True
    if val == "False":
        return False
    raise ValueError(f"Unexpected boolean value: {val!r}")


def _parse_int(val: str) -> int | None:
    return None if val == "" else int(val)


def _parse_float(val: str) -> float | None:
    return None if val == "" else float(val)


def load_slim_rows(slim_path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with gzip.open(slim_path, "rt", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        for raw in reader:
            rows.append(
                {
                    "repo": raw["repo"],
                    "number": int(raw["number"]),
                    "state": raw["state"],
                    "created_at": raw["created_at"] or None,
                    "merged_at": raw["merged_at"] or None,
                    "closed_at": raw["closed_at"] or None,
                    "hours_to_merge": _parse_float(raw["hours_to_merge"]),
                    "changed_lines": _parse_int(raw["changed_lines"]),
                    "size_bucket": raw["size_bucket"] or None,
                    "excluded": bool(_parse_bool(raw["excluded"])),
                    "exclusion_kind": raw["exclusion_kind"] or None,
                    "exclusion_reasons": (
                        raw["exclusion_reasons"].split(";")
                        if raw["exclusion_reasons"]
                        else []
                    ),
                    "in_main_metrics": bool(_parse_bool(raw["in_main_metrics"])),
                    "in_merge_rate": bool(_parse_bool(raw["in_merge_rate"])),
                    "agent_marked": bool(_parse_bool(raw["agent_marked"])),
                    "agent": raw["agent"] or None,
                    "signal_reliability": raw["signal_reliability"] or None,
                    "disclosure_only": bool(_parse_bool(raw["disclosure_only"])),
                    "human_review_count": _parse_int(raw["human_review_count"]) or 0,
                    "has_human_review": bool(_parse_bool(raw["has_human_review"])),
                    "has_human_approval": bool(_parse_bool(raw["has_human_approval"])),
                    "has_comment_review_signal": bool(
                        _parse_bool(raw["has_comment_review_signal"])
                    ),
                    "human_review_comments": _parse_int(raw["human_review_comments"])
                    or 0,
                    "review_comments_per_100_lines": _parse_float(
                        raw["review_comments_per_100_lines"]
                    ),
                    "bot_merged": bool(_parse_bool(raw["bot_merged"])),
                    "merge_kind": raw["merge_kind"] or None,
                    "self_merged": _parse_bool(raw["self_merged"]),
                    "touches_test_file": _parse_bool(raw["touches_test_file"]),
                    "files_truncated": bool(_parse_bool(raw["files_truncated"])),
                    "author_is_top_repo_author": bool(
                        _parse_bool(raw["author_is_top_repo_author"])
                    ),
                    "repo_owner_type": raw["repo_owner_type"] or None,
                    "repo_stars": _parse_int(raw["repo_stars"]),
                }
            )
    return rows


def _agent_breakdown_from_slim(merged_rows: list[dict[str, Any]]) -> dict[str, Any]:
    main = [r for r in merged_rows if r["in_main_metrics"]]
    marked = [r for r in main if r["agent_marked"]]
    by_agent: dict[str, Any] = {}
    reliability_counts: dict[str, int] = {key: 0 for key in RELIABILITY_ORDER}
    for agent in AGENT_ORDER:
        rows = [r for r in marked if r["agent"] == agent]
        reliability: dict[str, int] = {}
        for row in rows:
            label = row["signal_reliability"] or "unknown"
            reliability[label] = reliability.get(label, 0) + 1
            if label in reliability_counts:
                reliability_counts[label] += 1
        cohort = cohort_summary(rows)
        by_agent[agent] = {
            "merged_prs": len(rows),
            "small_group": len(rows) < SMALL_GROUP_N,
            "share_of_agent_marked_pct": _pct(len(rows), len(marked)),
            "signal_reliability": reliability,
            "human_review_pct": cohort["human_review_pct"],
            "human_review_count": cohort["human_review_count"],
            "median_hours_to_merge": cohort["median_hours_to_merge"],
        }
    disclosure_n = reliability_counts["self_reported_disclosure"]
    return {
        "agent_marked_prs": len(marked),
        "agents": by_agent,
        "signal_reliability_counts": reliability_counts,
        "disclosure_note": (
            "Marks whose strongest public signal is a self-reported AI-use "
            "disclosure are labeled other/unspecified AI disclosure. "
            f"{disclosure_n} of {len(marked)} agent-marked pull requests in this "
            "repository are disclosure-only."
            if marked
            else "No agent-marked pull requests."
        ),
        "reliability_order": list(RELIABILITY_ORDER),
    }


def _repo_is_single_author_from_slim(merged_rows: list[dict[str, Any]]) -> bool:
    main = [r for r in merged_rows if r["in_main_metrics"]]
    if not main:
        return False
    top_count = sum(1 for r in main if r["author_is_top_repo_author"])
    return (top_count / len(main)) >= SINGLE_AUTHOR_SHARE


def _concentration_from_slim(
    summaries: list[dict[str, Any]],
    merged_by_repo: dict[str, list[dict[str, Any]]],
    *,
    cohort_key: str,
) -> dict[str, Any]:
    sample = 0
    concentrated_prs = 0
    flagged_repos: list[dict[str, Any]] = []
    for summary in summaries:
        repo = summary["repo"]
        cohort = summary.get(cohort_key) or {}
        n = int(cohort.get("merged_prs") or 0)
        sample += n
        if n <= 0:
            continue
        reasons: list[str] = []
        if repo_is_self_merge_heavy(summary):
            reasons.append("self_merge_heavy")
        if repo_is_auto_merge_heavy(summary):
            reasons.append("auto_merge_heavy")
        if _repo_is_single_author_from_slim(merged_by_repo.get(repo, [])):
            reasons.append("single_author")
        if reasons:
            concentrated_prs += n
            flagged_repos.append({"repo": repo, "prs": n, "reasons": reasons})
    share = None if sample == 0 else concentrated_prs / sample
    concentrated = bool(
        share is not None and share >= CONCENTRATION_SHARE and flagged_repos
    )
    return {
        "cohort": cohort_key,
        "sample_prs": sample,
        "concentrated_prs": concentrated_prs,
        "concentrated_share": None if share is None else round(100.0 * share, 1),
        "threshold_share_pct": round(100.0 * CONCENTRATION_SHARE, 1),
        "flagged_repos": flagged_repos,
        "concentrated": concentrated,
        "withhold_combined_rate": concentrated,
    }


def compute_aggregates(slim_path: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rows = load_slim_rows(slim_path)
    merged_by_repo: dict[str, list[dict[str, Any]]] = defaultdict(list)
    unmerged_by_repo: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        if row["state"] == "merged":
            merged_by_repo[row["repo"]].append(row)
        elif row["state"] == "closed_unmerged":
            unmerged_by_repo[row["repo"]].append(row)
        else:
            raise ValueError(f"Unknown PR state: {row['state']!r}")

    ordered_repos = [r for r in REPO_ORDER if r in merged_by_repo]
    for r in sorted(merged_by_repo):
        if r not in ordered_repos:
            ordered_repos.append(r)

    summaries: list[dict[str, Any]] = []
    for repo in ordered_repos:
        merged = merged_by_repo[repo]
        unmerged = unmerged_by_repo.get(repo, [])
        excluded = [r for r in merged if r["excluded"]]
        main = [r for r in merged if r["in_main_metrics"]]
        agent = [r for r in main if r["agent_marked"]]
        other = [r for r in main if not r["agent_marked"]]
        backports = sum(1 for r in excluded if r["exclusion_kind"] == "backport")
        automation = sum(1 for r in excluded if r["exclusion_kind"] == "automation")

        owner_type = merged[0]["repo_owner_type"]
        stars = merged[0]["repo_stars"]
        significant = (owner_type == "Organization") or (
            stars is not None and stars >= 10
        )
        reasons: list[str] = []
        if owner_type == "Organization":
            reasons.append("org_owned")
        if stars is not None and stars >= 10:
            reasons.append("stars>=10")

        unmerged_for_rate = [
            {
                "repo": r["repo"],
                "number": r["number"],
                "merged": False,
                "closed_at": r["closed_at"],
                "agent_marked": r["agent_marked"],
                "excluded": r["excluded"],
                "exclusion_reasons": r["exclusion_reasons"],
                "in_merge_rate": r["in_merge_rate"],
            }
            for r in unmerged
        ]

        summary = {
            "repo": repo,
            "window": {
                "days": 90,
                "max_prs": None,
                "since": WINDOW_SINCE,
                "until": WINDOW_UNTIL,
                "fetch_commits": True,
                "authenticated": True,
                "population_merged_prs": len(merged),
                "sampled_merged_prs": len(merged),
                "selection": "census",
                "seed": None,
                "source": "slim_dataset",
                "note": "Complete census of pull requests merged in the window.",
                "population_closed_unmerged_prs": len(unmerged),
                "sampled_closed_unmerged_prs": len(unmerged),
                "closed_unmerged_selection": "census",
                "repository": {
                    "repo": repo,
                    "owner_type": owner_type,
                    "stars": stars,
                    "min_stars": 10,
                    "significant": significant,
                    "reasons": reasons,
                    "source": "slim_dataset",
                },
            },
            "collected_prs": len(merged),
            "excluded_prs": len(excluded),
            "excluded_backports": backports,
            "excluded_automation": automation,
            "merged_prs": len(main),
            "small_group": len(main) < SMALL_GROUP_N,
            "agent_marked_prs": len(agent),
            "agent_marked_pct": _pct(len(agent), len(main)),
            "agent_marked": cohort_summary(agent),
            "not_agent_marked": cohort_summary(other),
            "all": cohort_summary(main),
            "excluded": cohort_summary(excluded),
            "merge_rate": merge_rate_summary(merged, unmerged_for_rate),
            "agent_breakdown": _agent_breakdown_from_slim(merged),
            "repository": {
                "repo": repo,
                "owner_type": owner_type,
                "stars": stars,
                "min_stars": 10,
                "significant": significant,
                "reasons": reasons,
                "source": "slim_dataset",
            },
        }
        summaries.append(summary)

    agent_conc = _concentration_from_slim(
        summaries, merged_by_repo, cohort_key="agent_marked"
    )
    other_conc = _concentration_from_slim(
        summaries, merged_by_repo, cohort_key="not_agent_marked"
    )
    combined = {
        "note": (
            "Per-repo results are primary. Combined rates cap each repository's "
            f"influence at {DEFAULT_COMBINE_CAP} pull requests and also report an "
            "equal-weight mean of repo-level rates. Combined rates are withheld "
            "when at least half of the cohort sits in self-merge-heavy, "
            "auto-merge-heavy, or single-author repositories."
        ),
        "combine_cap": DEFAULT_COMBINE_CAP,
        "agent_marked_concentration": agent_conc,
        "not_agent_marked_concentration": other_conc,
        "agent_human_review": combined_metric(
            summaries,
            cohort_key="agent_marked",
            metric="human_review_pct",
            cap=DEFAULT_COMBINE_CAP,
            concentration=agent_conc,
        ),
        "other_human_review": combined_metric(
            summaries,
            cohort_key="not_agent_marked",
            metric="human_review_pct",
            cap=DEFAULT_COMBINE_CAP,
            concentration=other_conc,
        ),
    }
    return summaries, combined


def _strip_source(summary: dict[str, Any]) -> dict[str, Any]:
    out = json.loads(json.dumps(summary))
    if "window" in out:
        out["window"].pop("source", None)
        if "repository" in out["window"]:
            out["window"]["repository"].pop("source", None)
    if "repository" in out and isinstance(out["repository"], dict):
        out["repository"].pop("source", None)
    return out


def verify_against_published(
    slim_path: Path, published_dir: Path
) -> list[str]:
    summaries, combined = compute_aggregates(slim_path)
    published = json.loads((published_dir / "summary.json").read_text(encoding="utf-8"))
    errors: list[str] = []

    pub_repos = [_strip_source(r) for r in published["repos"]]
    rec_repos = [_strip_source(r) for r in summaries]
    if pub_repos != rec_repos:
        for pr, rr in zip(pub_repos, rec_repos):
            for key in sorted(set(pr) | set(rr)):
                if pr.get(key) != rr.get(key):
                    errors.append(f"Mismatch in {pr.get('repo')}.{key}")

    if published["combined"] != combined:
        errors.append("Mismatch in combined summary")

    # Also verify CSV matches published summary.csv byte-for-byte
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        tmp_csv = Path(tmp) / "summary.csv"
        _write_summary_csv(tmp_csv, summaries)
        if tmp_csv.read_text(encoding="utf-8") != (
            published_dir / "summary.csv"
        ).read_text(encoding="utf-8"):
            errors.append("Mismatch in summary.csv")

    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--slim",
        default="data/prs-2026-12-30.csv.gz",
        help="Path to the slim per-PR dataset.",
    )
    parser.add_argument(
        "--published",
        default="outputs",
        help="Directory with published summary.json and summary.csv (used with --check).",
    )
    parser.add_argument(
        "--out",
        default=None,
        help="Optional directory to write recomputed summary.json, summary.csv, summary.md, and charts.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify recomputed aggregates match published outputs exactly.",
    )
    args = parser.parse_args(argv)

    slim_path = Path(args.slim)
    summaries, combined = compute_aggregates(slim_path)

    if args.out:
        out_dir = Path(args.out)
        out_dir.mkdir(parents=True, exist_ok=True)
        run_meta = {
            "run_at": "2026-12-30T17:28:24+00:00",
            "days": 90,
            "max_prs": None,
            "repos": [s["repo"] for s in summaries],
            "authenticated": False,
            "from_slim_dataset": str(slim_path),
            "since": WINDOW_SINCE,
            "until": WINDOW_UNTIL,
            "minimum_count": SMALL_GROUP_N,
            "minimum_count_note": (
                f"Groups smaller than {SMALL_GROUP_N} pull requests are flagged "
                "as small and should not be over-read."
            ),
            "snapshot_dating_note": (
                "Figures are dated by the snapshot window, not by the analyze run time."
            ),
            "min_stars": 10,
            "significant_filter_applied": True,
            "skipped_insignificant_repos": [],
            "combine_cap": DEFAULT_COMBINE_CAP,
            "sample_note": (
                "Pull requests merged in the window. Complete census. "
                "Agent marks are a floor. Backports and non-agent automation "
                "are excluded from main metrics."
            ),
        }
        (out_dir / "summary.json").write_text(
            json.dumps(
                {"run": run_meta, "repos": summaries, "combined": combined},
                indent=2,
            ),
            encoding="utf-8",
        )
        _write_summary_csv(out_dir / "summary.csv", summaries)
        _write_summary_md(out_dir / "summary.md", summaries, run_meta, combined)
        write_charts(
            summaries,
            out_dir / "charts",
            window_label=f"{WINDOW_SINCE} to {WINDOW_UNTIL}",
        )
        print(f"Wrote recomputed aggregates and charts to {out_dir}")

    if args.check:
        errors = verify_against_published(slim_path, Path(args.published))
        if errors:
            for err in errors:
                print(f"ERROR: {err}", file=sys.stderr)
            return 1
        print(
            f"OK: all {len(summaries)} repositories, combined rates, and summary.csv "
            f"recomputed from {slim_path} match {args.published} exactly."
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
