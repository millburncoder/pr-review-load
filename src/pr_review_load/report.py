"""Build per-repository summaries from records.

``analyze`` and ``scripts/reproduce_from_slim.py`` both call this module, so a
published number and its recomputation follow the same code.
"""

from __future__ import annotations

from typing import Any

from pr_review_load.agents import agent_breakdown
from pr_review_load.merge_rate import merge_rate_summary
from pr_review_load.metrics import repo_summary
from pr_review_load.robustness import comparison_report, disclosure_prompt_report
from pr_review_load.rules import Rules


def build_repo_summary(
    repo: str,
    records: list[dict[str, Any]],
    unmerged_records: list[dict[str, Any]] | None,
    meta: dict[str, Any],
    repo_meta: dict[str, Any],
    rules: Rules,
) -> dict[str, Any]:
    prompt_since = rules.disclosure_prompt_since.get(repo)
    summary = repo_summary(repo, records, meta)
    summary["agent_breakdown"] = agent_breakdown(records)
    summary["merge_rate"] = merge_rate_summary(records, unmerged_records)
    summary["comparison"] = comparison_report(records, prompt_since)
    summary["disclosure_prompt"] = disclosure_prompt_report(
        records, unmerged_records, prompt_since
    )
    summary["repository"] = repo_meta
    return summary
