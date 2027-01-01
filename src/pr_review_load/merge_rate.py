"""Settled merge rate for pull requests closed in the same window.

A pull request counts when it closed in ``[since, until)``:
merged pull requests use ``merged_at``; closed-unmerged pull requests use
``closed_at`` and must have a null ``merged_at``. Still-open pull requests
are not settled and are excluded.

Spam and bot pull requests are excluded from both the numerator and the
denominator. Coding-agent bots stay in, matching the merged-PR metrics.
"""

from __future__ import annotations

from typing import Any

from pr_review_load.agents import annotate_record
from pr_review_load.detect import (
    actor_is_bot,
    classify_exclusion,
    detect_agent,
    disclosure_answer,
    login_in,
    login_of,
)
from pr_review_load.metrics import SMALL_GROUP_N, _pct
from pr_review_load.rules import Rules

SPAM_LABELS = frozenset({"spam", "invalid", "spammy"})


def _label_names(pull: dict[str, Any]) -> list[str]:
    labels = pull.get("labels") or []
    names: list[str] = []
    if isinstance(labels, dict):
        labels = labels.get("nodes") or labels.get("labels") or []
    for item in labels:
        if isinstance(item, str):
            names.append(item.lower())
        elif isinstance(item, dict) and item.get("name"):
            names.append(str(item["name"]).lower())
    return names


def is_spam_pr(pull: dict[str, Any]) -> bool:
    if any(label in SPAM_LABELS for label in _label_names(pull)):
        return True
    author = pull.get("user") or {}
    if not login_of(author):
        return True
    title = str(pull.get("title") or "").strip().lower()
    if title in {"test", "asdf", "spam"}:
        return True
    return False


def is_bot_pr(pull: dict[str, Any], rules: Rules) -> bool:
    author = pull.get("user") or {}
    login = login_of(author)
    if login_in(login, rules.agent_bot_logins):
        return False
    if login_in(login, rules.automation_logins) or login_in(login, rules.backport_logins):
        return True
    return actor_is_bot(author)


def closed_unmerged_record(
    repo: str,
    bundle: dict[str, Any],
    rules: Rules,
    commit_messages: list[str] | None = None,
) -> dict[str, Any]:
    pull = bundle["pull"]
    detection = detect_agent(pull, rules, commit_messages)
    exclusion = classify_exclusion(pull, rules)
    spam = is_spam_pr(pull)
    bot = is_bot_pr(pull, rules)
    excluded = exclusion.excluded or spam or bot
    reasons = list(exclusion.reasons)
    if spam:
        reasons.append("spam")
    if bot and not exclusion.excluded:
        reasons.append("bot_pr")
    return annotate_record({
        "repo": repo,
        "number": pull.get("number"),
        "merged": False,
        "author": login_of(pull.get("user")),
        "created_at": pull.get("created_at"),
        "disclosure_answer": disclosure_answer(str(pull.get("body") or "")),
        "closed_at": pull.get("closed_at") or pull.get("closedAt"),
        "agent_marked": detection.agent_marked,
        "agent_reasons": detection.reasons,
        "excluded": excluded,
        "exclusion_kind": "spam" if spam and not exclusion.excluded else exclusion.kind,
        "exclusion_reasons": reasons,
        "in_merge_rate": not excluded,
    })


def merged_merge_rate_record(record: dict[str, Any], pull: dict[str, Any] | None = None) -> dict[str, Any]:
    pull = pull or {}
    spam = is_spam_pr(pull) if pull else False
    excluded = bool(record.get("excluded")) or spam
    return {
        "repo": record.get("repo"),
        "number": record.get("number"),
        "merged": True,
        "agent_marked": record.get("agent_marked"),
        "excluded": excluded,
        "in_merge_rate": (not excluded) and bool(record.get("in_main_metrics", True)),
    }


def _cohort_merge_rate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    settled = [r for r in rows if r.get("in_merge_rate")]
    merged = sum(1 for r in settled if r.get("merged"))
    n = len(settled)
    return {
        "settled_prs": n,
        "merged_prs": merged,
        "closed_unmerged_prs": n - merged,
        "merge_rate_pct": _pct(merged, n),
        "small_group": n < SMALL_GROUP_N,
    }


def merge_rate_summary(
    merged_records: list[dict[str, Any]],
    unmerged_records: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    if unmerged_records is None:
        return {
            "available": False,
            "reason": (
                "Closed-unmerged pull requests were not collected. "
                "Existing merged-only snapshots cannot report a merge rate."
            ),
            "agent_marked": None,
            "not_agent_marked": None,
            "all": None,
        }
    merged_rows = [merged_merge_rate_record(r) for r in merged_records]
    rows = merged_rows + list(unmerged_records)
    agent = [r for r in rows if r.get("agent_marked")]
    other = [r for r in rows if not r.get("agent_marked")]
    excluded_spam = sum(1 for r in unmerged_records if "spam" in (r.get("exclusion_reasons") or []))
    excluded_bot = sum(
        1
        for r in unmerged_records
        if r.get("excluded") and "spam" not in (r.get("exclusion_reasons") or [])
    )
    return {
        "available": True,
        "definition": (
            "Settled merge rate among pull requests closed in the window. "
            "Merged pull requests use merge date. Closed-unmerged pull requests "
            "use close date and a null merged_at. Open pull requests are excluded. "
            "Spam, non-agent bots, backports, and non-agent automation are excluded "
            "from numerator and denominator. Coding-agent bots stay in."
        ),
        "excluded_unmerged_spam": excluded_spam,
        "excluded_unmerged_other": excluded_bot,
        "agent_marked": _cohort_merge_rate(agent),
        "not_agent_marked": _cohort_merge_rate(other),
        "all": _cohort_merge_rate(rows),
    }
