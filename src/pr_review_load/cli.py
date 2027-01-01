"""Command-line interface for pr-review-load."""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from pr_review_load import __version__
from pr_review_load.charts import write_charts
from pr_review_load.analyze import commit_messages, records_from_bundles
from pr_review_load.collect import DEFAULT_SAMPLE_SEED, collect_closed_unmerged, collect_repo
from pr_review_load.merge_rate import closed_unmerged_record
from pr_review_load.combine import DEFAULT_COMBINE_CAP, combine_summaries
from pr_review_load.github_client import GitHubClient
from pr_review_load.report import build_repo_summary
from pr_review_load.repos import (
    DEFAULT_MIN_STARS,
    fetch_repo_metadata,
    filter_significant_repos,
    metadata_from_snapshot,
)
from pr_review_load.rules import load_rules
from pr_review_load.slim import slim_rows, write_slim

DEFAULT_REPOS = [
    "bitcoin/bitcoin",
    "modelcontextprotocol/servers",
    "python/cpython",
    "kubernetes/kubernetes",
    "cline/cline",
]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pr-review-load",
        description=(
            "Measure, from public GitHub data, how much of a repo's merged pull "
            "request flow is agent-marked and how much had a human review before merge."
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    analyze = sub.add_parser("analyze", help="Analyze one or more public repositories")
    analyze.add_argument(
        "repos",
        nargs="*",
        help="Repositories as owner/name. Defaults to the portfolio set.",
    )
    analyze.add_argument("--days", type=int, default=90, help="Look back this many days (default 90)")
    analyze.add_argument(
        "--max-prs",
        type=int,
        default=0,
        help="If > 0 and smaller than the census, take a reproducible sample of this size",
    )
    analyze.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_SAMPLE_SEED,
        help="Seed for a reproducible sample (default 20261001)",
    )
    analyze.add_argument("--out", default="outputs", help="Output directory")
    analyze.add_argument("--rules", default=None, help="Optional path to agent_rules.yaml")
    analyze.add_argument("--cache-dir", default=".cache/github", help="HTTP cache directory")
    analyze.add_argument(
        "--progress-dir",
        default=".cache/progress",
        help="Directory for resumable collection progress",
    )
    analyze.add_argument(
        "--token",
        default=None,
        help="GitHub token. Defaults to GITHUB_TOKEN, GH_TOKEN, or a logged-in gh CLI.",
    )
    analyze.add_argument(
        "--from-snapshots",
        default=None,
        help="Read previously saved public API snapshots instead of calling GitHub",
    )
    analyze.add_argument(
        "--save-snapshots",
        default=None,
        help="Write slim public API bundles while analyzing live data",
    )
    analyze.add_argument(
        "--until",
        default=None,
        help="Window end as an ISO-8601 timestamp. Defaults to now (UTC).",
    )
    analyze.add_argument(
        "--slim-out",
        default=None,
        help="Also write the slim public dataset (no names or text) to this .csv.gz path",
    )
    _add_significant_filter_args(analyze)
    analyze.add_argument(
        "--combine-cap",
        type=int,
        default=DEFAULT_COMBINE_CAP,
        help=(
            "When combining rates across repositories, cap each repo's influence "
            f"at this many pull requests (default {DEFAULT_COMBINE_CAP}). "
            "Per-repo results remain primary."
        ),
    )

    collect = sub.add_parser(
        "collect",
        help="Collect compact public snapshots for one or more repositories",
    )
    collect.add_argument(
        "repos",
        nargs="*",
        help="Repositories as owner/name. Defaults to the portfolio set.",
    )
    collect.add_argument("--days", type=int, default=90, help="Look back this many days (default 90)")
    collect.add_argument(
        "--max-prs",
        type=int,
        default=0,
        help="If > 0 and smaller than the census, take a reproducible sample of this size",
    )
    collect.add_argument("--seed", type=int, default=DEFAULT_SAMPLE_SEED)
    collect.add_argument("--snapshots", default="snapshots", help="Directory for compact snapshots")
    collect.add_argument("--cache-dir", default=".cache/github", help="HTTP cache directory")
    collect.add_argument(
        "--progress-dir",
        default=".cache/progress",
        help="Directory for resumable collection progress",
    )
    collect.add_argument("--token", default=None, help="GitHub token. Defaults to GITHUB_TOKEN, GH_TOKEN, or gh auth token.")
    collect.add_argument("--until", default=None, help="Window end as an ISO-8601 timestamp. Defaults to now (UTC).")
    collect.add_argument(
        "--skip-existing",
        action="store_true",
        help="Skip a repository whose snapshot file already exists",
    )
    _add_significant_filter_args(collect)
    return parser


def _add_significant_filter_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--min-stars",
        type=int,
        default=DEFAULT_MIN_STARS,
        help=(
            "Star floor for a personal repository to count as significant "
            f"(default {DEFAULT_MIN_STARS}). Organization-owned repositories always pass."
        ),
    )
    parser.add_argument(
        "--significant-only",
        dest="significant_only",
        action="store_true",
        default=True,
        help=(
            "On multi-repo runs, keep repositories that are org-owned or have "
            "at least --min-stars stars (default)."
        ),
    )
    parser.add_argument(
        "--no-significant-filter",
        dest="significant_only",
        action="store_false",
        help="Keep every named repository, including personal repos below the star floor.",
    )


def _write_json(path: Path, payload: Any, compact: bool = False) -> None:
    if compact:
        text = json.dumps(payload, separators=(",", ":"), sort_keys=False) + "\n"
    else:
        text = json.dumps(payload, indent=2, sort_keys=False) + "\n"
    if path.suffix == ".gz" or str(path).endswith(".json.gz"):
        with gzip.open(path, "wt", encoding="utf-8") as handle:
            handle.write(text)
        return
    path.write_text(text, encoding="utf-8")


def _read_json(path: Path) -> Any:
    if str(path).endswith(".gz"):
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            return json.load(handle)
    return json.loads(path.read_text(encoding="utf-8"))


def _write_pr_csv(path: Path, records: list[dict[str, Any]]) -> None:
    fields = [
        "repo",
        "number",
        "author",
        "merged_by",
        "merged_at",
        "hours_to_merge",
        "changed_lines",
        "size_bucket",
        "excluded",
        "exclusion_kind",
        "in_main_metrics",
        "agent_marked",
        "agent",
        "signal_reliability",
        "agent_reasons",
        "triggering_user",
        "has_any_human_review",
        "human_review_count",
        "has_human_review",
        "formal_review_only_after_merge",
        "disclosure_answer",
        "has_human_approval",
        "has_comment_review_signal",
        "human_review_comments",
        "review_comments_per_100_lines",
        "bot_merged",
        "merge_kind",
        "self_merged",
        "touches_test_file",
        "files_truncated",
        "html_url",
        "title",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in records:
            out = dict(row)
            out["agent_reasons"] = ";".join(row.get("agent_reasons") or [])
            writer.writerow(out)


def _fmt_pct(pct: float | None, count: int | None, denom: int) -> str:
    if denom == 0 or pct is None:
        return "n/a"
    if count is None:
        return f"{pct:.1f}%"
    return f"{pct:.1f}% ({count}/{denom})"


def _fmt_cohort(cohort: dict[str, Any], key_pct: str, key_count: str) -> str:
    n = int(cohort.get("merged_prs") or 0)
    text = _fmt_pct(cohort.get(key_pct), cohort.get(key_count), n)
    if n and cohort.get("small_group"):
        return text + " [small group]"
    return text


def _write_summary_csv(path: Path, summaries: list[dict[str, Any]]) -> None:
    fields = [
        "repo",
        "collected_prs",
        "excluded_prs",
        "excluded_backports",
        "excluded_automation",
        "merged_prs",
        "agent_marked_prs",
        "agent_marked_pct",
        "agent_any_human_review_pct",
        "agent_any_human_review_count",
        "agent_human_review_pct",
        "agent_human_review_count",
        "agent_comment_review_signal_pct",
        "agent_human_approval_pct",
        "agent_median_human_reviews",
        "agent_median_hours_to_merge",
        "agent_median_hours_to_merge_reviewed",
        "agent_median_hours_to_merge_unreviewed",
        "agent_bot_merged_pct",
        "agent_self_merged_pct",
        "agent_test_touch_pct",
        "agent_test_touch_count",
        "other_merged_prs",
        "other_any_human_review_pct",
        "other_any_human_review_count",
        "other_human_review_pct",
        "other_human_review_count",
        "other_comment_review_signal_pct",
        "other_human_approval_pct",
        "other_median_human_reviews",
        "other_median_hours_to_merge",
        "other_median_hours_to_merge_reviewed",
        "other_median_hours_to_merge_unreviewed",
        "other_bot_merged_pct",
        "other_self_merged_pct",
        "other_test_touch_pct",
        "other_test_touch_count",
        "all_any_human_review_pct",
        "all_human_review_pct",
        "all_comment_review_signal_pct",
        "all_bot_merged_pct",
        "all_self_merged_pct",
        "significant",
        "owner_type",
        "stars",
        "merge_rate_available",
        "agent_merge_rate_pct",
        "other_merge_rate_pct",
        "all_merge_rate_pct",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for summary in summaries:
            agent = summary["agent_marked"]
            other = summary["not_agent_marked"]
            all_rows = summary["all"]
            writer.writerow(
                {
                    "repo": summary["repo"],
                    "collected_prs": summary["collected_prs"],
                    "excluded_prs": summary["excluded_prs"],
                    "excluded_backports": summary["excluded_backports"],
                    "excluded_automation": summary["excluded_automation"],
                    "merged_prs": summary["merged_prs"],
                    "agent_marked_prs": summary["agent_marked_prs"],
                    "agent_marked_pct": summary["agent_marked_pct"],
                    "agent_any_human_review_pct": agent["any_human_review_pct"],
                    "agent_any_human_review_count": agent["any_human_review_count"],
                    "agent_human_review_pct": agent["human_review_pct"],
                    "agent_human_review_count": agent["human_review_count"],
                    "agent_comment_review_signal_pct": agent["comment_review_signal_pct"],
                    "agent_human_approval_pct": agent["human_approval_pct"],
                    "agent_median_human_reviews": agent["median_human_reviews"],
                    "agent_median_hours_to_merge": agent["median_hours_to_merge"],
                    "agent_median_hours_to_merge_reviewed": agent.get("median_hours_to_merge_reviewed"),
                    "agent_median_hours_to_merge_unreviewed": agent.get("median_hours_to_merge_unreviewed"),
                    "agent_bot_merged_pct": agent["bot_merged_pct"],
                    "agent_self_merged_pct": agent["self_merged_pct"],
                    "agent_test_touch_pct": agent.get("test_touch_pct"),
                    "agent_test_touch_count": agent.get("test_touch_count"),
                    "other_merged_prs": other["merged_prs"],
                    "other_any_human_review_pct": other["any_human_review_pct"],
                    "other_any_human_review_count": other["any_human_review_count"],
                    "other_human_review_pct": other["human_review_pct"],
                    "other_human_review_count": other["human_review_count"],
                    "other_comment_review_signal_pct": other["comment_review_signal_pct"],
                    "other_human_approval_pct": other["human_approval_pct"],
                    "other_median_human_reviews": other["median_human_reviews"],
                    "other_median_hours_to_merge": other["median_hours_to_merge"],
                    "other_median_hours_to_merge_reviewed": other.get("median_hours_to_merge_reviewed"),
                    "other_median_hours_to_merge_unreviewed": other.get("median_hours_to_merge_unreviewed"),
                    "other_bot_merged_pct": other["bot_merged_pct"],
                    "other_self_merged_pct": other["self_merged_pct"],
                    "other_test_touch_pct": other.get("test_touch_pct"),
                    "other_test_touch_count": other.get("test_touch_count"),
                    "all_any_human_review_pct": all_rows["any_human_review_pct"],
                    "all_human_review_pct": all_rows["human_review_pct"],
                    "all_comment_review_signal_pct": all_rows["comment_review_signal_pct"],
                    "all_bot_merged_pct": all_rows["bot_merged_pct"],
                    "all_self_merged_pct": all_rows["self_merged_pct"],
                    "significant": (summary.get("repository") or {}).get("significant"),
                    "owner_type": (summary.get("repository") or {}).get("owner_type"),
                    "stars": (summary.get("repository") or {}).get("stars"),
                    "merge_rate_available": (summary.get("merge_rate") or {}).get("available"),
                    "agent_merge_rate_pct": ((summary.get("merge_rate") or {}).get("agent_marked") or {}).get("merge_rate_pct"),
                    "other_merge_rate_pct": ((summary.get("merge_rate") or {}).get("not_agent_marked") or {}).get("merge_rate_pct"),
                    "all_merge_rate_pct": ((summary.get("merge_rate") or {}).get("all") or {}).get("merge_rate_pct"),
                }
            )


def _fmt_gap(gap: float | None, interval: list[float] | None) -> str:
    if gap is None:
        return "n/a"
    text = f"{gap:+.1f}" if gap else "0.0"
    return f"{text} ({interval[0]:+.1f} to {interval[1]:+.1f})" if interval else text


def _comparison_md(summaries: list[dict[str, Any]]) -> list[str]:
    lines = [
        "",
        "## Review gap, agent-marked minus other (percentage points)",
        "",
        "Intervals are 95% bootstrap intervals that resample authors, because pull "
        "requests by one author are not independent. Only repositories with at least 20 "
        "pull requests in both groups are compared.",
        "",
        "| Repo | Measure | Marked | Other | Gap | Gap without top marked author | Within-author gap | Top marked author's share |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    notes = []
    for summary in summaries:
        comparison = summary["comparison"]
        if not comparison["comparable"]:
            notes.append(f"- {summary['repo']}: not compared, {comparison['not_comparable_reason']}.")
            continue
        if comparison["opened_since"]:
            notes.append(
                f"- {summary['repo']}: only pull requests opened after {comparison['opened_since']}, "
                "when the template began asking about AI use."
            )
        marked, other = comparison["marked"], comparison["other"]
        for name, key, label in (
            ("any_human_review", "any_human_review_pct", "any review"),
            ("formal_human_review", "human_review_pct", "formal review"),
        ):
            gap = comparison["gaps"][name]
            rest = gap["without_top_marked_author"]
            within = gap["within_author"]
            lines.append(
                f"| {summary['repo']} | {label} "
                f"| {marked['summary'][key]:.1f}% (n={marked['prs']}) "
                f"| {other['summary'][key]:.1f}% (n={other['prs']}) "
                f"| {_fmt_gap(gap['gap_points'], gap['gap_interval_95'])} "
                f"| {_fmt_gap(rest['gap_points'], rest['gap_interval_95'])} "
                f"| {_fmt_gap(within['weighted_gap_points'], None)} ({within['authors_with_both']} authors) "
                f"| {marked['top_author_share_pct']:.1f}% of {marked['prs']} |"
            )
    lines.extend(["", *notes])
    for summary in summaries:
        report = summary.get("disclosure_prompt")
        if not report:
            continue
        lines.extend(
            [
                "",
                f"## {summary['repo']}: outcomes by AI-disclosure answer",
                "",
                f"Pull requests opened after {report['opened_since']} only. "
                f"{report['merged_opened_before']} in-scope merged pull requests opened earlier are left out.",
                "",
                "| Group | Merged | Any review | Formal review | Settled merge rate | Median hours to merge |",
                "| --- | ---: | ---: | ---: | ---: | ---: |",
            ]
        )
        for key, label in (
            ("answered_yes", "Answered YES or described AI use"),
            ("answered_no", "Answered NO"),
            ("unknown", "Blank, missing or unclear"),
            ("agent_marked", "All agent-marked"),
            ("not_agent_marked", "All other"),
        ):
            row = report[key]
            n = row["merged_prs"]
            hours = row["median_hours_to_merge"]
            lines.append(
                f"| {label} | {n} "
                f"| {_fmt_pct(row['any_human_review_pct'], row['any_human_review_count'], n)} "
                f"| {_fmt_pct(row['human_review_pct'], row['human_review_count'], n)} "
                f"| {_fmt_pct(row['merge_rate_pct'], n, row['settled_prs'])} "
                f"| {'n/a' if hours is None else f'{hours:,.1f}'} |"
            )
    return lines


def _write_summary_md(
    path: Path,
    summaries: list[dict[str, Any]],
    run_meta: dict[str, Any],
    combined: dict[str, Any] | None = None,
) -> None:
    lines = [
        "# Combined summary",
        "",
        f"Run at: {run_meta['run_at']}",
        f"Snapshot window: {run_meta.get('since')} to {run_meta.get('until')} (merge date, UTC)",
        f"Window length: {run_meta['days']} days",
        f"Authenticated: {run_meta['authenticated']}",
        f"Selection: {run_meta.get('sample_note', '')}".rstrip(),
        "",
        "Main metrics exclude backports and non-agent automation. "
        "Any human review counts a formal GitHub review or a comment review signal "
        "(inline comment, ACK, LGTM, /lgtm, /approve) from a human other than the author. "
        "Formal human review counts GitHub review objects only. "
        "Reviews and comments made after the merge are not counted. "
        "Self-merge is computed only among pull requests merged by a human; "
        "bot-performed merges are reported separately. "
        "Minimum-count caveat: groups smaller than 20 pull requests are marked "
        "[small group] and should not be over-read. "
        "Every figure is dated by the snapshot window above.",
        "",
    ]
    skipped = run_meta.get("skipped_insignificant_repos") or []
    if run_meta.get("significant_filter_applied"):
        lines.append(
            "Significant-repo filter: org-owned or at least "
            f"{run_meta.get('min_stars', 10)} stars. "
            "Per-repo results remain primary."
        )
        if skipped:
            names = ", ".join(row.get("repo", "?") for row in skipped)
            lines.append(f"Skipped as not significant: {names}.")
        lines.append("")
    lines.extend(
        [
        "| Repo | Collected | Excluded | In scope | Agent-marked | Agent any review | Other any review | Agent formal review | Other formal review | Bot-merged |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for summary in summaries:
        agent = summary["agent_marked"]
        other = summary["not_agent_marked"]
        all_rows = summary["all"]
        cells = [
            summary["repo"],
            summary["collected_prs"],
            summary["excluded_prs"],
            summary["merged_prs"],
            _fmt_pct(summary["agent_marked_pct"], summary["agent_marked_prs"], summary["merged_prs"]),
            _fmt_cohort(agent, "any_human_review_pct", "any_human_review_count"),
            _fmt_cohort(other, "any_human_review_pct", "any_human_review_count"),
            _fmt_cohort(agent, "human_review_pct", "human_review_count"),
            _fmt_cohort(other, "human_review_pct", "human_review_count"),
            _fmt_pct(all_rows.get("bot_merged_pct"), all_rows.get("bot_merged_count"), all_rows.get("merged_prs") or 0),
        ]
        lines.append("| " + " | ".join(str(cell) for cell in cells) + " |")
    lines.extend(_comparison_md(summaries))
    lines.append("")
    if combined:
        lines.append("## Combined rates")
        lines.append("")
        lines.append(combined.get("note") or "")
        lines.append("")
        for key, label in (
            ("agent_any_human_review", "Agent-marked any human review"),
            ("other_any_human_review", "Not-agent-marked any human review"),
            ("agent_human_review", "Agent-marked formal human review"),
            ("other_human_review", "Not-agent-marked formal human review"),
        ):
            block = combined.get(key) or {}
            if block.get("withheld"):
                lines.append(f"- {label}: withheld. {block.get('withheld_reason')}")
            else:
                if block.get("capped_equals_equal_weight"):
                    lines.append(
                        f"- {label}: {block.get('equal_weight_pct')}% (equal-weight mean of "
                        f"{block.get('repos_with_rate')} repositories)."
                    )
                    continue
                lines.append(
                    f"- {label}: equal-weight {block.get('equal_weight_pct')}%; "
                    f"capped pool {block.get('capped_pooled_pct')}% "
                    f"(cap {block.get('combine_cap')} PRs per repo)."
                )
        agent_conc = combined.get("agent_marked_concentration") or {}
        if agent_conc.get("concentrated"):
            flagged = ", ".join(
                f"{row['repo']} ({', '.join(row.get('reasons') or [])})"
                for row in agent_conc.get("flagged_repos") or []
            )
            lines.append(
                "- Agent-marked sample concentration: "
                f"{agent_conc.get('concentrated_share')}% of agent-marked PRs sit in {flagged}."
            )
        lines.append("")
        lines.append("Per-repo results remain primary.")
        lines.append("")
    unavailable = [
        summary["repo"]
        for summary in summaries
        if not (summary.get("merge_rate") or {}).get("available")
    ]
    if unavailable:
        lines.append(
            "Merge rate is unavailable for: "
            + ", ".join(unavailable)
            + ". Closed-unmerged pull requests were not collected."
        )
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def _load_snapshot(
    snapshot_root: Path, repo: str
) -> tuple[list[dict[str, Any]], dict[str, Any], list[dict[str, Any]] | None]:
    slug = repo.replace("/", "__")
    path = snapshot_root / f"{slug}.json"
    gz_path = snapshot_root / f"{slug}.json.gz"
    if gz_path.exists() and path.exists():
        # Prefer the gzipped census snapshot when both files are present.
        payload = _read_json(gz_path)
    elif gz_path.exists():
        payload = _read_json(gz_path)
    elif path.exists():
        payload = _read_json(path)
    else:
        raise FileNotFoundError(f"no snapshot for {repo} in {snapshot_root}")
    unmerged = payload.get("closed_unmerged_bundles")
    if unmerged is None:
        unmerged_bundles = None
    else:
        unmerged_bundles = list(unmerged)
    return list(payload["bundles"]), dict(payload.get("window") or {}), unmerged_bundles


def _save_snapshot(
    snapshot_root: Path,
    repo: str,
    bundles: list[dict[str, Any]],
    window: dict[str, Any],
    closed_unmerged_bundles: list[dict[str, Any]] | None = None,
) -> Path:
    snapshot_root.mkdir(parents=True, exist_ok=True)
    slug = repo.replace("/", "__")
    path = snapshot_root / f"{slug}.json.gz"
    payload: dict[str, Any] = {"repo": repo, "window": window, "bundles": bundles}
    if closed_unmerged_bundles is not None:
        payload["closed_unmerged_bundles"] = closed_unmerged_bundles
    _write_json(path, payload, compact=True)
    return path


def _parse_until(value: str | None) -> datetime:
    if not value:
        return datetime.now(timezone.utc)
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _unknown_significance(repo: str, min_stars: int) -> dict[str, Any]:
    return {
        "repo": repo,
        "owner_type": None,
        "stars": None,
        "min_stars": int(min_stars),
        "significant": None,
        "reasons": [],
        "source": "unknown",
    }


def _select_repos(
    repos: list[str],
    metadata_by_repo: dict[str, dict[str, Any]],
    *,
    enabled: bool,
    min_stars: int,
) -> tuple[list[str], list[dict[str, Any]], bool]:
    applied = bool(enabled) and len(repos) > 1
    kept, skipped = filter_significant_repos(
        repos,
        metadata_by_repo,
        enabled=enabled,
        min_stars=min_stars,
    )
    return kept, skipped, applied


def _unmerged_records(
    repo: str, bundles: list[dict[str, Any]] | None, rules: Any
) -> list[dict[str, Any]] | None:
    if bundles is None:
        return None
    return [
        closed_unmerged_record(repo, b, rules, commit_messages(b.get("commits") or []))
        for b in bundles
    ]


def run_analyze(args: argparse.Namespace) -> int:
    repos = args.repos or DEFAULT_REPOS
    rules = load_rules(args.rules)
    client = None if args.from_snapshots else GitHubClient(token=args.token, cache_dir=args.cache_dir)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    charts_dir = out / "charts"
    run_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    summaries: list[dict[str, Any]] = []
    records_by_repo: dict[str, list[dict[str, Any]]] = {}
    slim_out: list[dict[str, Any]] = []
    snapshot_in = Path(args.from_snapshots) if args.from_snapshots else None
    snapshot_out = Path(args.save_snapshots) if args.save_snapshots else None
    until = _parse_until(args.until)
    since = until - timedelta(days=args.days)
    progress_dir = Path(args.progress_dir) if not args.from_snapshots else None
    min_stars = int(getattr(args, "min_stars", DEFAULT_MIN_STARS))
    significant_only = bool(getattr(args, "significant_only", True))
    metadata_by_repo: dict[str, dict[str, Any]] = {}
    snapshot_windows: dict[str, dict[str, Any]] = {}
    snapshot_bundles: dict[str, list[dict[str, Any]]] = {}
    snapshot_unmerged: dict[str, list[dict[str, Any]] | None] = {}

    for repo in repos:
        if snapshot_in:
            bundles, window, unmerged = _load_snapshot(snapshot_in, repo)
            snapshot_bundles[repo] = bundles
            snapshot_windows[repo] = window
            snapshot_unmerged[repo] = unmerged
            stored = metadata_from_snapshot(repo, window, min_stars)
            metadata_by_repo[repo] = stored or _unknown_significance(repo, min_stars)
        elif client is not None:
            metadata_by_repo[repo] = fetch_repo_metadata(client, repo, min_stars)

    repos, skipped, filter_applied = _select_repos(
        repos,
        metadata_by_repo,
        enabled=significant_only,
        min_stars=min_stars,
    )
    for row in skipped:
        print(
            f"skipping {row['repo']}: not significant "
            f"(owner_type={row.get('owner_type')}, stars={row.get('stars')}, "
            f"min_stars={min_stars})",
            file=sys.stderr,
        )
    if not repos:
        print("no repositories remained after the significant-repo filter", file=sys.stderr)
        return 2

    for repo in repos:
        print(f"analyzing {repo} ...", file=sys.stderr)
        repo_meta = metadata_by_repo.get(repo) or _unknown_significance(repo, min_stars)
        if snapshot_in:
            bundles = snapshot_bundles[repo]
            window = snapshot_windows[repo]
            records = records_from_bundles(repo, bundles, rules)
            meta = dict(window)
            meta.setdefault("days", args.days)
            meta.setdefault("sampled_merged_prs", len(records))
            meta["source"] = "snapshot"
            meta["repository"] = repo_meta
            unmerged_records = _unmerged_records(repo, snapshot_unmerged.get(repo), rules)
        else:
            assert client is not None
            bundles, collect_meta = collect_repo(
                client,
                repo,
                since,
                until,
                max_prs=args.max_prs,
                seed=args.seed,
                progress_dir=progress_dir,
            )
            records = records_from_bundles(repo, bundles, rules)
            meta = {
                "days": args.days,
                "max_prs": args.max_prs or None,
                "since": since.isoformat(),
                "until": until.isoformat(),
                "fetch_commits": True,
                "sampled_merged_prs": len(records),
                "source": "live",
                **collect_meta,
                "repository": repo_meta,
            }
            unmerged_bundles, unmerged_meta = collect_closed_unmerged(
                client,
                repo,
                since,
                until,
                progress_dir=progress_dir,
            )
            meta.update(unmerged_meta)
            unmerged_records = _unmerged_records(repo, unmerged_bundles, rules)
            if snapshot_out:
                _save_snapshot(snapshot_out, repo, bundles, meta, unmerged_bundles)
        summary = build_repo_summary(repo, records, unmerged_records, meta, repo_meta, rules)
        untimed = sum(1 for r in records if not r["review_timing_checked"])
        if untimed:
            print(
                f"  warning: {untimed} pull requests have reviews or comments without "
                "timestamps, which are not counted; collect again to include them",
                file=sys.stderr,
            )
        slim_out.extend(slim_rows(records, unmerged_records or [], repo_meta))
        slug = repo.replace("/", "__")
        _write_json(out / f"{slug}.json", {"summary": summary, "pull_requests": records})
        _write_pr_csv(out / f"{slug}.csv", records)
        summaries.append(summary)
        records_by_repo[repo] = records
        print(
            f"  collected {summary['collected_prs']}, "
            f"excluded {summary['excluded_prs']}, "
            f"in scope {summary['merged_prs']}, "
            f"{summary['agent_marked_prs']} agent-marked",
            file=sys.stderr,
        )

    methods = sorted({(s.get("window") or {}).get("selection") or "unknown" for s in summaries})
    snapshot_sinces = [
        (s.get("window") or {}).get("since") for s in summaries if (s.get("window") or {}).get("since")
    ]
    snapshot_untils = [
        (s.get("window") or {}).get("until") for s in summaries if (s.get("window") or {}).get("until")
    ]
    window_since = min(snapshot_sinces) if snapshot_sinces else since.isoformat()
    window_until = max(snapshot_untils) if snapshot_untils else until.isoformat()
    run_meta = {
        "run_at": run_at,
        "days": args.days,
        "max_prs": args.max_prs or None,
        "seed": args.seed,
        "repos": repos,
        "authenticated": (
            bool(client.token)
            if client
            else all((s.get("window") or {}).get("authenticated") for s in summaries)
        ),
        "fetch_commits": True,
        "rules": args.rules or "packaged agent_rules.yaml",
        "from_snapshots": args.from_snapshots,
        "since": window_since,
        "until": window_until,
        "minimum_count": 20,
        "minimum_count_note": (
            "Groups smaller than 20 pull requests are flagged as small and should not be over-read."
        ),
        "snapshot_dating_note": (
            "Figures are dated by the snapshot window, not by the analyze run time."
        ),
        "min_stars": min_stars,
        "significant_filter_applied": filter_applied,
        "skipped_insignificant_repos": skipped,
        "combine_cap": int(getattr(args, "combine_cap", DEFAULT_COMBINE_CAP)),
        "sample_note": (
            "Pull requests merged in the window. "
            + (
                "Complete census."
                if methods == ["census"]
                else "Selection method: " + ", ".join(methods) + "."
            )
            + " Agent marks are a floor. Backports and non-agent automation are excluded from main metrics."
        ),
    }
    combined = combine_summaries(
        summaries,
        records_by_repo,
        cap=int(getattr(args, "combine_cap", DEFAULT_COMBINE_CAP)),
    )
    _write_json(out / "summary.json", {"run": run_meta, "repos": summaries, "combined": combined})
    _write_summary_csv(out / "summary.csv", summaries)
    _write_summary_md(out / "summary.md", summaries, run_meta, combined)
    write_charts(summaries, charts_dir, window_label=f"{window_since} to {window_until}")
    if args.slim_out:
        write_slim(args.slim_out, slim_out)
        print(f"wrote slim dataset to {args.slim_out}", file=sys.stderr)
    print(f"wrote outputs to {out}", file=sys.stderr)
    return 0


def run_collect(args: argparse.Namespace) -> int:
    repos = args.repos or DEFAULT_REPOS
    client = GitHubClient(token=args.token, cache_dir=args.cache_dir)
    if not client.token:
        print(
            "No GitHub token found. Log in with `gh auth login`, or set GITHUB_TOKEN.",
            file=sys.stderr,
        )
        return 2
    snapshot_root = Path(args.snapshots)
    snapshot_root.mkdir(parents=True, exist_ok=True)
    until = _parse_until(args.until)
    since = until - timedelta(days=args.days)
    progress_dir = Path(args.progress_dir)
    min_stars = int(getattr(args, "min_stars", DEFAULT_MIN_STARS))
    significant_only = bool(getattr(args, "significant_only", True))
    metadata_by_repo = {
        repo: fetch_repo_metadata(client, repo, min_stars) for repo in repos
    }
    repos, skipped, _filter_applied = _select_repos(
        repos,
        metadata_by_repo,
        enabled=significant_only,
        min_stars=min_stars,
    )
    for row in skipped:
        print(
            f"skipping {row['repo']}: not significant "
            f"(owner_type={row.get('owner_type')}, stars={row.get('stars')}, "
            f"min_stars={min_stars})",
            file=sys.stderr,
        )
    if not repos:
        print("no repositories remained after the significant-repo filter", file=sys.stderr)
        return 2
    print(
        f"collecting {len(repos)} repositories from {since.isoformat()} to {until.isoformat()}",
        file=sys.stderr,
    )
    for repo in repos:
        slug = repo.replace("/", "__")
        existing = snapshot_root / f"{slug}.json.gz"
        if existing.exists() and args.skip_existing:
            print(f"skipping {repo}: {existing} already exists", file=sys.stderr)
            continue
        print(f"collecting {repo} ...", file=sys.stderr)
        bundles, meta = collect_repo(
            client,
            repo,
            since,
            until,
            max_prs=args.max_prs,
            seed=args.seed,
            progress_dir=progress_dir,
        )
        unmerged_bundles, unmerged_meta = collect_closed_unmerged(
            client,
            repo,
            since,
            until,
            progress_dir=progress_dir,
        )
        meta = {
            "days": args.days,
            "max_prs": args.max_prs or None,
            "since": since.isoformat(),
            "until": until.isoformat(),
            "fetch_commits": True,
            "authenticated": True,
            **meta,
            **unmerged_meta,
            "repository": metadata_by_repo[repo],
        }
        path = _save_snapshot(snapshot_root, repo, bundles, meta, unmerged_bundles)
        size_mb = path.stat().st_size / (1024 * 1024)
        print(
            f"  wrote {path} ({len(bundles)} pull requests, {size_mb:.2f} MiB)",
            file=sys.stderr,
        )
    print(f"snapshots are in {snapshot_root}", file=sys.stderr)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "analyze":
        return run_analyze(args)
    if args.command == "collect":
        return run_collect(args)
    parser.error(f"unknown command {args.command}")
    return 2
