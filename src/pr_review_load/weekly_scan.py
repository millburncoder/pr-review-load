"""Run the weekly collect-and-analyze scan without any model calls."""

from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
from argparse import Namespace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from pr_review_load.cli import run_analyze, run_collect
from pr_review_load.github_client import GitHubClient
from pr_review_load.public_data import assert_public_tree
from pr_review_load.weekly_pick import (
    GitHubGET,
    iso_week_id,
    load_config,
    load_scanned_history,
    parse_queue,
    pick_weekly_repos,
    repo_root,
    resolve_token,
    utc_today,
)

CollectFn = Callable[..., int]
AnalyzeFn = Callable[..., int]


def utc_midnight(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=timezone.utc)


def tool_commit(root: Path) -> str | None:
    try:
        completed = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if completed.returncode != 0:
        return None
    return completed.stdout.strip() or None


def token_source() -> str:
    if os.environ.get("PR_REVIEW_LOAD_TOKEN"):
        return "PR_REVIEW_LOAD_TOKEN"
    if os.environ.get("GITHUB_TOKEN"):
        return "GITHUB_TOKEN"
    if os.environ.get("GH_TOKEN"):
        return "GH_TOKEN"
    if resolve_token():
        return "gh-cli"
    return "none"


def fetch_rate_limit(client: GitHubClient) -> dict[str, Any]:
    payload = client.get("/rate_limit")
    resources = (payload or {}).get("resources") or {}
    out: dict[str, Any] = {}
    for name in ("core", "search", "graphql"):
        row = resources.get(name) or {}
        out[name] = {
            "limit": row.get("limit"),
            "remaining": row.get("remaining"),
            "used": row.get("used"),
            "reset": row.get("reset"),
        }
    return out


def estimate_graphql_points(
    merged: int,
    unmerged: int,
    max_prs: int,
    sampling: dict[str, Any],
) -> int:
    batch = int(sampling.get("batch_size") or 8)
    per_batch = float(sampling.get("graphql_points_per_batch") or 4)
    fudge = float(sampling.get("pagination_fudge") or 1.5)
    take_merged = merged if not max_prs or max_prs >= merged else max_prs
    batches = math.ceil((take_merged + unmerged) / float(batch)) if (take_merged + unmerged) else 0
    return int(math.ceil(batches * per_batch * fudge))


def choose_sample_cap(
    populations: dict[str, dict[str, int]],
    rate_limit: dict[str, Any],
    sampling: dict[str, Any],
    forced_max_prs: int = 0,
) -> tuple[int, bool, str]:
    if forced_max_prs and forced_max_prs > 0:
        return forced_max_prs, True, "caller set --max-prs"
    graphql = rate_limit.get("graphql") or {}
    remaining = int(graphql.get("remaining") or 0)
    limit = int(graphql.get("limit") or 0)
    budget = int(remaining * float(sampling.get("budget_fraction") or 0.8))
    census_points = sum(
        estimate_graphql_points(row["merged"], row["unmerged"], 0, sampling)
        for row in populations.values()
    )
    token_limit = int(sampling.get("github_token_graphql_limit") or 1000)
    needs_cap = census_points > budget or (limit and limit <= token_limit and census_points > budget)
    if not needs_cap:
        return 0, False, "full census fits the remaining GraphQL budget"
    # Lower the merged-PR cap until the estimate fits, but keep a floor so
    # small-group flags still have a chance to clear.
    floor = int(sampling.get("min_merged_sample") or 20)
    cap = max((row["merged"] for row in populations.values()), default=0)
    while cap > floor:
        cap = max(floor, cap // 2)
        points = sum(
            estimate_graphql_points(row["merged"], row["unmerged"], cap, sampling)
            for row in populations.values()
        )
        if points <= budget:
            return cap, True, (
                f"sampled because a census would need about {census_points} GraphQL "
                f"points and the budget is {budget}"
            )
    return floor, True, (
        f"sampled at the floor of {floor} merged PRs per repo because a census "
        f"would need about {census_points} GraphQL points and the budget is {budget}"
    )


def search_total(client: GitHubClient, query: str) -> int:
    last_error: Exception | None = None
    for attempt in range(4):
        try:
            payload = client.get("/search/issues", {"q": query, "per_page": 1})
            if not isinstance(payload, dict):
                raise RuntimeError("search/issues did not return an object")
            return int(payload.get("total_count") or 0)
        except Exception as exc:
            last_error = exc
            time.sleep(2 ** attempt)
    raise RuntimeError(f"search failed after retries: {last_error}")


def population_for_repo(client: GitHubClient, repo: str, since: datetime, until: datetime) -> dict[str, int]:
    end = (until - timedelta(days=1)).date().isoformat()
    start = since.date().isoformat()
    merged = search_total(
        client,
        f"repo:{repo} is:pr is:merged merged:{start}..{end}",
    )
    unmerged = search_total(
        client,
        f"repo:{repo} is:pr is:unmerged is:closed closed:{start}..{end}",
    )
    return {"merged": merged, "unmerged": unmerged}


def week_readme(week: str, since: str, until: str, sampled: bool, sample_note: str) -> str:
    sampling = (
        f"This week used a reproducible sample of merged pull requests. {sample_note}"
        if sampled
        else "This week collected a complete census of merged pull requests in the window."
    )
    return "\n".join(
        [
            f"# Weekly scan {week}",
            "",
            f"Snapshot window: {since} to {until} (merge date, UTC).",
            sampling,
            "",
            "These figures come from public GitHub data only. They use the same collect",
            "and analyze pipeline as the main census.",
            "",
            "## Caveats",
            "",
            "- **Counts are minimums (floors):** IDE-assisted and local coding-agent work leaves no public mark unless the author discloses it, and squash merges can strip commit trailers.",
            "- **Small groups:** groups smaller than 20 pull requests are marked `*` or `[small group]` and should not be over-read.",
            "- **Clustered intervals:** review-gap intervals resample authors, because pull requests by one author are not independent.",
            "- **Descriptive, not causal:** differences between agent-marked and other PRs reflect repository workflows, contributor norms, and disclosure habits as much as tool effects.",
            "",
            "A later summarizer can read `summary.json`, `summary.csv`, `summary.md`,",
            "`run.json`, and the slim dataset in this folder. Raw snapshots are not stored here.",
            "",
        ]
    )


def _collect_namespace(
    repo: str,
    *,
    days: int,
    until: str,
    snapshots: Path,
    cache_dir: Path,
    progress_dir: Path,
    token: str | None,
    max_prs: int,
) -> Namespace:
    return Namespace(
        repos=[repo],
        days=days,
        max_prs=max_prs,
        seed=20261001,
        snapshots=str(snapshots),
        cache_dir=str(cache_dir),
        progress_dir=str(progress_dir),
        token=token,
        until=until,
        skip_existing=False,
        min_stars=10,
        significant_only=False,
    )


def _analyze_namespace(
    repos: list[str],
    *,
    days: int,
    until: str,
    snapshots: Path,
    out: Path,
    slim_out: Path,
    max_prs: int,
) -> Namespace:
    return Namespace(
        repos=repos,
        days=days,
        max_prs=max_prs,
        seed=20261001,
        out=str(out),
        rules=None,
        cache_dir=str(out / "unused-cache"),
        progress_dir=str(out / "unused-progress"),
        token=None,
        from_snapshots=str(snapshots),
        save_snapshots=None,
        until=until,
        slim_out=str(slim_out),
        min_stars=10,
        significant_only=True,
        combine_cap=200,
    )


def _strip_local_paths(payload: Any) -> Any:
    if isinstance(payload, dict):
        cleaned = {}
        for key, value in payload.items():
            if key in {"from_snapshots", "cache_dir", "progress_dir", "snapshots"} and isinstance(value, str):
                cleaned[key] = "snapshots" if key == "from_snapshots" else Path(value).name
            else:
                cleaned[key] = _strip_local_paths(value)
        return cleaned
    if isinstance(payload, list):
        return [_strip_local_paths(item) for item in payload]
    return payload


def copy_public_outputs(analyze_dir: Path, slim_src: Path, week_dir: Path) -> None:
    week_dir.mkdir(parents=True, exist_ok=True)
    for name in ("summary.md", "summary.csv"):
        src = analyze_dir / name
        if src.exists():
            shutil.copy2(src, week_dir / name)
    summary_json = analyze_dir / "summary.json"
    if summary_json.exists():
        payload = json.loads(summary_json.read_text(encoding="utf-8"))
        (week_dir / "summary.json").write_text(
            json.dumps(_strip_local_paths(payload), indent=2) + "\n",
            encoding="utf-8",
        )
    charts_src = analyze_dir / "charts"
    charts_dst = week_dir / "charts"
    if charts_dst.exists():
        shutil.rmtree(charts_dst)
    if charts_src.exists():
        shutil.copytree(charts_src, charts_dst)
    if slim_src.exists():
        shutil.copy2(slim_src, week_dir / "prs.csv.gz")


def run_weekly_scan(
    *,
    day: date | None = None,
    repos: list[str] | None = None,
    max_prs: int = 0,
    out_root: Path | None = None,
    root: Path | None = None,
    collect_fn: CollectFn = run_collect,
    analyze_fn: AnalyzeFn = run_analyze,
    client: GitHubClient | None = None,
    getter: GitHubGET | None = None,
    check_public: bool = True,
) -> dict[str, Any]:
    root = root or repo_root()
    config = load_config(root / "config" / "weekly-scan.json")
    day = day or utc_today()
    week = iso_week_id(day)
    until_dt = utc_midnight(day)
    since_dt = until_dt - timedelta(days=int(config.get("window_days") or 90))
    until = until_dt.isoformat()
    token = resolve_token()
    started = time.time()
    timings: dict[str, Any] = {"started_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat()}

    pick_info: dict[str, Any]
    if repos:
        pick_info = {
            "date": day.isoformat(),
            "week": week,
            "repos": list(repos),
            "sources": {repo: "override" for repo in repos},
            "used_discovery": False,
            "skipped": [],
            "reason": None,
            "target": len(repos),
        }
    else:
        scanned, scanned_source = load_scanned_history(root)
        pick_info = pick_weekly_repos(
            day=day,
            getter=getter or GitHubGET(token),
            queue=parse_queue(root / "config" / "weekly-queue.txt"),
            scanned=scanned,
            published=config.get("published_repos") or [],
            config=config,
        )
        pick_info["scanned_source"] = scanned_source

    chosen = list(pick_info["repos"])
    work = Path(tempfile.mkdtemp(prefix="pr-review-load-weekly-"))
    snapshots = work / "snapshots"
    cache_dir = work / "cache"
    progress_dir = work / "progress"
    analyze_dir = work / "analyze"
    slim_path = work / "prs.csv.gz"
    snapshots.mkdir()
    failures: list[dict[str, str]] = []
    succeeded: list[str] = []
    populations: dict[str, dict[str, int]] = {}
    per_repo_usage: dict[str, Any] = {}

    live_client = client or GitHubClient(token=token, cache_dir=cache_dir)
    GitHubClient.reset_shared_usage()
    rate_before = fetch_rate_limit(live_client)
    usage_before = GitHubClient.shared_usage_snapshot()

    sampling_cfg = config.get("sampling") or {}
    sampled = False
    sample_reason = "full census"
    chosen_cap = max_prs

    try:
        for repo in chosen:
            t0 = time.time()
            try:
                payload = live_client.get("/repos/" + repo)
                from pr_review_load.weekly_pick import is_public_repo

                if not is_public_repo(payload if isinstance(payload, dict) else None):
                    raise RuntimeError("repository is not public or visibility could not be confirmed")
                populations[repo] = population_for_repo(live_client, repo, since_dt, until_dt)
            except Exception as exc:
                failures.append({"repo": repo, "stage": "precheck", "reason": str(exc)})
                print(f"skipping {repo}: {exc}", file=sys.stderr)
                continue
            per_repo_usage[repo] = {"precheck_seconds": round(time.time() - t0, 3)}

        eligible = [repo for repo in chosen if repo in populations]
        if eligible and not chosen_cap:
            chosen_cap, sampled, sample_reason = choose_sample_cap(
                {repo: populations[repo] for repo in eligible},
                rate_before,
                sampling_cfg,
            )
        elif chosen_cap:
            sampled = True
            sample_reason = "caller set --max-prs"

        for repo in eligible:
            t0 = time.time()
            before_limit = fetch_rate_limit(live_client)
            before_usage = GitHubClient.shared_usage_snapshot()
            try:
                code = collect_fn(
                    _collect_namespace(
                        repo,
                        days=int(config.get("window_days") or 90),
                        until=until,
                        snapshots=snapshots,
                        cache_dir=cache_dir,
                        progress_dir=progress_dir,
                        token=token,
                        max_prs=chosen_cap,
                    )
                )
                if code != 0:
                    raise RuntimeError(f"collect exited {code}")
                succeeded.append(repo)
            except Exception as exc:
                failures.append({"repo": repo, "stage": "collect", "reason": str(exc)})
                print(f"collect failed for {repo}: {exc}", file=sys.stderr)
            after_limit = fetch_rate_limit(live_client)
            after_usage = GitHubClient.shared_usage_snapshot()
            per_repo_usage.setdefault(repo, {})
            per_repo_usage[repo].update(
                {
                    "collect_seconds": round(time.time() - t0, 3),
                    "population": populations.get(repo),
                    "request_delta": {
                        key: after_usage[key] - before_usage[key] for key in after_usage
                    },
                    "rate_limit_before": before_limit,
                    "rate_limit_after": after_limit,
                }
            )

        week_dir = Path(out_root or (root / "weekly")) / week
        if week_dir.exists():
            shutil.rmtree(week_dir)
        week_dir.mkdir(parents=True)

        if succeeded:
            t0 = time.time()
            code = analyze_fn(
                _analyze_namespace(
                    succeeded,
                    days=int(config.get("window_days") or 90),
                    until=until,
                    snapshots=snapshots,
                    out=analyze_dir,
                    slim_out=slim_path,
                    max_prs=chosen_cap,
                )
            )
            timings["analyze_seconds"] = round(time.time() - t0, 3)
            if code != 0:
                failures.append({"repo": ",".join(succeeded), "stage": "analyze", "reason": f"analyze exited {code}"})
            else:
                copy_public_outputs(analyze_dir, slim_path, week_dir)

        rate_after = fetch_rate_limit(live_client)
        usage_after = GitHubClient.shared_usage_snapshot()
        timings["finished_at"] = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        timings["elapsed_seconds"] = round(time.time() - started, 3)

        run_payload = {
            "week": week,
            "date": day.isoformat(),
            "repos": chosen,
            "succeeded": succeeded,
            "failed": failures,
            "pick": {
                "sources": pick_info.get("sources"),
                "used_discovery": pick_info.get("used_discovery"),
                "reason": pick_info.get("reason"),
                "scanned_source": pick_info.get("scanned_source"),
            },
            "window": {
                "days": int(config.get("window_days") or 90),
                "since": since_dt.isoformat(),
                "until": until,
            },
            "sampled": sampled,
            "max_prs": chosen_cap or None,
            "sample_reason": sample_reason,
            "token_source": token_source(),
            "timings": timings,
            "per_repo": per_repo_usage,
            "rate_limit": {"before": rate_before, "after": rate_after},
            "api_usage": {
                "before": usage_before,
                "after": usage_after,
                "delta": {
                    key: usage_after[key] - usage_before[key] for key in usage_after
                },
            },
            "tool_commit": tool_commit(root),
            "work_dir_outside_checkout": True,
        }
        (week_dir / "run.json").write_text(json.dumps(run_payload, indent=2) + "\n", encoding="utf-8")
        (week_dir / "README.md").write_text(
            week_readme(week, since_dt.isoformat(), until, sampled, sample_reason),
            encoding="utf-8",
        )
        if check_public:
            assert_public_tree(week_dir)
        if not succeeded:
            raise RuntimeError("no repositories were collected successfully")
        return {"week_dir": str(week_dir), "run": run_payload}
    finally:
        shutil.rmtree(work, ignore_errors=True)
