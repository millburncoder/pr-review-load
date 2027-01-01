"""Secondary combined rates across repositories.

Per-repo results remain primary. Combined rates cap each repository's
influence so a high-volume census cannot dominate, and they are withheld
when the sample is concentrated in a few self-merge or auto-merge repos.
"""

from __future__ import annotations

import math
from typing import Any

DEFAULT_COMBINE_CAP = 200
CONCENTRATION_SHARE = 0.50
SELF_MERGE_HEAVY_PCT = 80.0
AUTO_MERGE_HEAVY_PCT = 80.0
SINGLE_AUTHOR_SHARE = 0.90


def repo_is_self_merge_heavy(summary: dict[str, Any]) -> bool:
    cohort = summary.get("all") or {}
    pct = cohort.get("self_merged_pct")
    if pct is None:
        return False
    return float(pct) >= SELF_MERGE_HEAVY_PCT


def repo_is_auto_merge_heavy(summary: dict[str, Any]) -> bool:
    cohort = summary.get("all") or {}
    pct = cohort.get("bot_merged_pct")
    if pct is None:
        return False
    return float(pct) >= AUTO_MERGE_HEAVY_PCT


def repo_is_single_author(records: list[dict[str, Any]] | None) -> bool:
    if not records:
        return False
    main = [r for r in records if r.get("in_main_metrics", not r.get("excluded"))]
    if not main:
        return False
    counts: dict[str, int] = {}
    for row in main:
        author = str(row.get("author") or "")
        counts[author] = counts.get(author, 0) + 1
    top = max(counts.values())
    return (top / len(main)) >= SINGLE_AUTHOR_SHARE


def _cohort_rate(summary: dict[str, Any], cohort_key: str, metric: str) -> tuple[float | None, int]:
    cohort = summary.get(cohort_key) or {}
    n = int(cohort.get("merged_prs") or 0)
    pct = cohort.get(metric)
    if n <= 0 or pct is None:
        return None, n
    # Average exact rates, not percentages already rounded for display.
    count = cohort.get(metric.replace("_pct", "_count"))
    return (float(pct) if count is None else 100.0 * count / n), n


def equal_weight_mean(values: list[float]) -> float | None:
    if not values:
        return None
    return round(math.fsum(values) / len(values), 1)


def capped_weighted_rate(
    rows: list[tuple[float, int]],
    cap: int,
) -> float | None:
    """Pool repo rates with each repo contributing at most ``cap`` PRs."""
    weighted = 0.0
    total = 0
    for rate, n in rows:
        if n <= 0:
            continue
        weight = min(int(n), int(cap)) if cap > 0 else int(n)
        weighted += rate * weight
        total += weight
    if total == 0:
        return None
    return round(weighted / total, 1)


def concentration_report(
    summaries: list[dict[str, Any]],
    records_by_repo: dict[str, list[dict[str, Any]]] | None = None,
    *,
    cohort_key: str = "agent_marked",
) -> dict[str, Any]:
    records_by_repo = records_by_repo or {}
    sample = 0
    concentrated_prs = 0
    flagged_repos: list[dict[str, Any]] = []
    for summary in summaries:
        repo = summary["repo"]
        _rate, n = _cohort_rate(summary, cohort_key, "human_review_pct")
        if cohort_key == "all":
            n = int(summary.get("merged_prs") or 0)
        sample += n
        if n <= 0:
            continue
        reasons: list[str] = []
        if repo_is_self_merge_heavy(summary):
            reasons.append("self_merge_heavy")
        if repo_is_auto_merge_heavy(summary):
            reasons.append("auto_merge_heavy")
        if repo_is_single_author(records_by_repo.get(repo)):
            reasons.append("single_author")
        if reasons:
            concentrated_prs += n
            flagged_repos.append({"repo": repo, "prs": n, "reasons": reasons})
    share = None if sample == 0 else concentrated_prs / sample
    concentrated = bool(share is not None and share >= CONCENTRATION_SHARE and flagged_repos)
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


def combined_metric(
    summaries: list[dict[str, Any]],
    *,
    cohort_key: str,
    metric: str,
    cap: int = DEFAULT_COMBINE_CAP,
    concentration: dict[str, Any] | None = None,
) -> dict[str, Any]:
    equal_values: list[float] = []
    capped_rows: list[tuple[float, int]] = []
    uncapped_num = 0.0
    uncapped_den = 0
    per_repo: list[dict[str, Any]] = []
    for summary in summaries:
        rate, n = _cohort_rate(summary, cohort_key, metric)
        per_repo.append(
            {
                "repo": summary["repo"],
                "merged_prs": n,
                "rate_pct": None if rate is None else round(rate, 1),
                "capped_prs": min(n, cap) if cap > 0 else n,
            }
        )
        if rate is None or n <= 0:
            continue
        equal_values.append(rate)
        capped_rows.append((rate, n))
        uncapped_num += rate * n
        uncapped_den += n
    withheld = bool(concentration and concentration.get("withhold_combined_rate"))
    uncapped = (
        None if withheld or uncapped_den == 0 else round(uncapped_num / uncapped_den, 1)
    )
    # When every repository reaches the cap, all weights are equal and the capped
    # pool is the equal-weight mean by construction, not a second estimate.
    cap_binds_everywhere = bool(capped_rows) and cap > 0 and all(n >= cap for _, n in capped_rows)
    result = {
        "cohort": cohort_key,
        "metric": metric,
        "primary": "per_repo",
        "combine_cap": cap,
        "repos_with_rate": len(equal_values),
        "equal_weight_pct": None if withheld else equal_weight_mean(equal_values),
        "capped_equals_equal_weight": cap_binds_everywhere,
        "capped_pooled_pct": None if withheld else capped_weighted_rate(capped_rows, cap),
        "uncapped_pooled_pct": uncapped,
        "withheld": withheld,
        "withheld_reason": None,
        "per_repo": per_repo,
    }
    if withheld:
        result["withheld_reason"] = (
            "Combined rate withheld: the sample is concentrated in self-merge, "
            "auto-merge, or single-author repositories. Per-repo results remain primary."
        )
    return result


def combine_summaries(
    summaries: list[dict[str, Any]],
    records_by_repo: dict[str, list[dict[str, Any]]] | None = None,
    *,
    cap: int = DEFAULT_COMBINE_CAP,
) -> dict[str, Any]:
    agent_concentration = concentration_report(
        summaries, records_by_repo, cohort_key="agent_marked"
    )
    other_concentration = concentration_report(
        summaries, records_by_repo, cohort_key="not_agent_marked"
    )
    return {
        "note": (
            "Per-repo results are primary. Combined rates cap each repository's "
            f"influence at {cap} pull requests and also report an equal-weight mean "
            "of repo-level rates. Combined rates are withheld when at least half of "
            "the cohort sits in self-merge-heavy, auto-merge-heavy, or single-author "
            "repositories."
        ),
        "combine_cap": cap,
        "agent_marked_concentration": agent_concentration,
        "not_agent_marked_concentration": other_concentration,
        "agent_any_human_review": combined_metric(
            summaries,
            cohort_key="agent_marked",
            metric="any_human_review_pct",
            cap=cap,
            concentration=agent_concentration,
        ),
        "other_any_human_review": combined_metric(
            summaries,
            cohort_key="not_agent_marked",
            metric="any_human_review_pct",
            cap=cap,
            concentration=other_concentration,
        ),
        "agent_human_review": combined_metric(
            summaries,
            cohort_key="agent_marked",
            metric="human_review_pct",
            cap=cap,
            concentration=agent_concentration,
        ),
        "other_human_review": combined_metric(
            summaries,
            cohort_key="not_agent_marked",
            metric="human_review_pct",
            cap=cap,
            concentration=other_concentration,
        ),
    }
