"""Per-pull-request features and cohort summaries."""

from __future__ import annotations

import statistics
from datetime import datetime, timezone
from typing import Any, Iterable

from pr_review_load.detect import (
    Detection,
    Exclusion,
    comment_matches_review_signal,
    disclosure_answer,
    is_human,
    is_merge_bot,
    login_of,
)
from pr_review_load.rules import Rules

SIZE_BUCKETS = (
    ("xs", 0, 9),
    ("s", 10, 49),
    ("m", 50, 199),
    ("l", 200, 499),
    ("xl", 500, 10**12),
)

SMALL_GROUP_N = 20


def parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def hours_between(start: str | None, end: str | None) -> float | None:
    a = parse_time(start)
    b = parse_time(end)
    if not a or not b:
        return None
    return (b - a).total_seconds() / 3600.0


def size_bucket(changed_lines: int) -> str:
    for name, low, high in SIZE_BUCKETS:
        if low <= changed_lines <= high:
            return name
    return "xl"


def _median(values: list[float]) -> float | None:
    if not values:
        return None
    return float(statistics.median(values))


def _pct(numerator: int, denominator: int) -> float | None:
    if denominator == 0:
        return None
    return round(100.0 * numerator / denominator, 1)


def human_reviews(
    reviews: list[dict[str, Any]],
    author_login: str,
    rules: Rules,
) -> list[dict[str, Any]]:
    kept: list[dict[str, Any]] = []
    author = author_login.lower()
    for review in reviews:
        user = review.get("user") or {}
        if not is_human(user, rules):
            continue
        if login_of(user).lower() == author:
            continue
        kept.append(review)
    return kept


def event_time(event: dict[str, Any]) -> datetime | None:
    return parse_time(event.get("submitted_at") or event.get("created_at"))


def before_merge(event: dict[str, Any], merged_at: str | None) -> bool:
    """True when a review or comment is known to be no later than the merge.

    An event without a timestamp cannot be shown to precede the merge, so it
    does not count. ``review_timing_checked`` is False on such records.
    """
    made, merged = event_time(event), parse_time(merged_at)
    return made is not None and merged is not None and made <= merged


def _comment_user(comment: dict[str, Any]) -> dict[str, Any]:
    return comment.get("user") or comment.get("author") or {}


def human_comment_review_signals(
    author_login: str,
    rules: Rules,
    review_comments: list[dict[str, Any]],
    issue_comments: list[dict[str, Any]],
) -> dict[str, Any]:
    """Comment-based review signals from a human other than the author.

    Inline review comments always count. Issue comments count only when the
    body matches a documented review-signal pattern such as ACK, LGTM,
    /lgtm, or /approve.
    """
    author = author_login.lower()
    inline = 0
    issue_signals = 0
    for comment in review_comments:
        user = _comment_user(comment)
        if not is_human(user, rules):
            continue
        if login_of(user).lower() == author:
            continue
        inline += 1
    for comment in issue_comments:
        user = _comment_user(comment)
        if not is_human(user, rules):
            continue
        if login_of(user).lower() == author:
            continue
        if comment_matches_review_signal(str(comment.get("body") or ""), rules):
            issue_signals += 1
    return {
        "human_inline_comments": inline,
        "human_issue_review_signals": issue_signals,
        "has_comment_review_signal": (inline + issue_signals) > 0,
    }


def merge_classification(
    pull: dict[str, Any],
    detection: Detection,
    rules: Rules,
) -> dict[str, Any]:
    merged_by_user = pull.get("merged_by") or {}
    merged_by = login_of(merged_by_user)
    bot_merged = bool(merged_by) and is_merge_bot(merged_by_user, rules)
    author = login_of(pull.get("user")).lower()
    trigger = (detection.triggering_user or "").lower()
    self_merged: bool | None
    if not merged_by:
        self_merged = None
        merge_kind = "unknown"
    elif bot_merged:
        self_merged = None
        merge_kind = "bot"
    else:
        merger = merged_by.lower()
        self_merged = merger == author or (bool(trigger) and merger == trigger)
        merge_kind = "author" if self_merged else "other_human"
    return {
        "merged_by": merged_by,
        "bot_merged": bot_merged,
        "merge_kind": merge_kind,
        "self_merged": self_merged,
    }


def pr_record(
    repo: str,
    pull: dict[str, Any],
    reviews: list[dict[str, Any]],
    review_comments: list[dict[str, Any]],
    detection: Detection,
    rules: Rules,
    issue_comments: list[dict[str, Any]] | None = None,
    exclusion: Exclusion | None = None,
    touches_test_file: bool | None = None,
    files_truncated: bool = False,
) -> dict[str, Any]:
    author_login = login_of(pull.get("user"))
    merged_at = pull.get("merged_at")
    all_humans = human_reviews(reviews, author_login, rules)
    humans = [r for r in all_humans if before_merge(r, merged_at)]
    timed = [*reviews, *review_comments, *(issue_comments or [])]
    review_timing_checked = all(event_time(e) is not None for e in timed)
    review_comments = [c for c in review_comments if before_merge(c, merged_at)]
    issue_comments = [c for c in issue_comments or [] if before_merge(c, merged_at)]
    approved = any(r.get("state") == "APPROVED" for r in humans)
    additions = int(pull.get("additions") or 0)
    deletions = int(pull.get("deletions") or 0)
    changed = additions + deletions
    human_comment_count = 0
    for comment in review_comments:
        if is_human(_comment_user(comment), rules):
            human_comment_count += 1
    comments_per_100 = None
    if changed > 0:
        comments_per_100 = round(100.0 * human_comment_count / changed, 2)
    merge_hours = hours_between(pull.get("created_at"), pull.get("merged_at"))
    signals = human_comment_review_signals(
        author_login,
        rules,
        review_comments,
        issue_comments or [],
    )
    merge_info = merge_classification(pull, detection, rules)
    exclusion = exclusion or Exclusion(excluded=False)
    in_main = not exclusion.excluded
    return {
        "repo": repo,
        "number": pull.get("number"),
        "title": pull.get("title"),
        "html_url": pull.get("html_url") or pull.get("url"),
        "author": author_login,
        "author_is_human": is_human(pull.get("user") or {}, rules),
        "merged_by": merge_info["merged_by"],
        "created_at": pull.get("created_at"),
        "disclosure_answer": disclosure_answer(str(pull.get("body") or "")),
        "merged_at": pull.get("merged_at"),
        "hours_to_merge": None if merge_hours is None else round(merge_hours, 3),
        "additions": additions,
        "deletions": deletions,
        "changed_lines": changed,
        "size_bucket": size_bucket(changed),
        "agent_marked": detection.agent_marked,
        "agent_reasons": detection.reasons,
        "triggering_user": detection.triggering_user,
        "excluded": exclusion.excluded,
        "exclusion_kind": exclusion.kind,
        "exclusion_reasons": exclusion.reasons,
        "in_main_metrics": in_main,
        "human_review_count": len(humans),
        "has_human_review": len(humans) > 0,
        "has_any_human_review": len(humans) > 0 or signals["has_comment_review_signal"],
        "formal_review_only_after_merge": (
            not humans and any(event_time(r) is not None for r in all_humans)
        ),
        "review_timing_checked": review_timing_checked,
        "has_human_approval": approved,
        "human_review_comments": human_comment_count,
        "review_comments_per_100_lines": comments_per_100,
        "human_inline_comments": signals["human_inline_comments"],
        "human_issue_review_signals": signals["human_issue_review_signals"],
        "has_comment_review_signal": signals["has_comment_review_signal"],
        "bot_merged": merge_info["bot_merged"],
        "merge_kind": merge_info["merge_kind"],
        "self_merged": merge_info["self_merged"],
        "head_ref": ((pull.get("head") or {}).get("ref")),
        "touches_test_file": touches_test_file,
        "files_truncated": files_truncated,
    }


def cohort_summary(records: Iterable[dict[str, Any]]) -> dict[str, Any]:
    rows = list(records)
    n = len(rows)
    reviewed = sum(1 for r in rows if r["has_human_review"])
    any_review = sum(1 for r in rows if r["has_any_human_review"])
    after_only = sum(1 for r in rows if r.get("formal_review_only_after_merge"))
    approved = sum(1 for r in rows if r["has_human_approval"])
    comment_signal = sum(1 for r in rows if r.get("has_comment_review_signal"))
    bot_merged = sum(1 for r in rows if r.get("bot_merged"))
    human_merged_rows = [r for r in rows if r.get("merge_kind") in {"author", "other_human"}]
    self_merged = sum(1 for r in human_merged_rows if r.get("self_merged") is True)
    review_counts = [float(r["human_review_count"]) for r in rows]
    hours = [float(r["hours_to_merge"]) for r in rows if r["hours_to_merge"] is not None]
    reviewed_hours = [
        float(r["hours_to_merge"])
        for r in rows
        if r["hours_to_merge"] is not None and r.get("has_human_review")
    ]
    unreviewed_hours = [
        float(r["hours_to_merge"])
        for r in rows
        if r["hours_to_merge"] is not None and not r.get("has_human_review")
    ]
    known_test_touch = [r for r in rows if r.get("touches_test_file") is not None]
    test_touch_count = sum(1 for r in known_test_touch if r.get("touches_test_file") is True)
    truncated = sum(1 for r in rows if r.get("files_truncated"))
    depth = [
        float(r["review_comments_per_100_lines"])
        for r in rows
        if r["review_comments_per_100_lines"] is not None
    ]
    buckets: dict[str, dict[str, Any]] = {}
    for name, _low, _high in SIZE_BUCKETS:
        bucket_rows = [r for r in rows if r["size_bucket"] == name]
        bucket_depth = [
            float(r["review_comments_per_100_lines"])
            for r in bucket_rows
            if r["review_comments_per_100_lines"] is not None
        ]
        buckets[name] = {
            "merged_prs": len(bucket_rows),
            "median_review_comments_per_100_lines": _median(bucket_depth),
            "human_review_pct": _pct(
                sum(1 for r in bucket_rows if r["has_human_review"]),
                len(bucket_rows),
            ),
            "small_group": len(bucket_rows) < SMALL_GROUP_N,
        }
    return {
        "merged_prs": n,
        "small_group": n < SMALL_GROUP_N,
        "human_review_count": reviewed,
        "human_review_pct": _pct(reviewed, n),
        "any_human_review_count": any_review,
        "any_human_review_pct": _pct(any_review, n),
        "formal_review_only_after_merge_count": after_only,
        "human_approval_count": approved,
        "human_approval_pct": _pct(approved, n),
        "comment_review_signal_count": comment_signal,
        "comment_review_signal_pct": _pct(comment_signal, n),
        "median_human_reviews": _median(review_counts),
        "median_hours_to_merge": None if not hours else round(_median(hours) or 0.0, 3),
        "reviewed_prs": len(reviewed_hours),
        "unreviewed_prs": len(unreviewed_hours),
        "median_hours_to_merge_reviewed": (
            None if not reviewed_hours else round(_median(reviewed_hours) or 0.0, 3)
        ),
        "median_hours_to_merge_unreviewed": (
            None if not unreviewed_hours else round(_median(unreviewed_hours) or 0.0, 3)
        ),
        "reviewed_hours_small_group": len(reviewed_hours) < SMALL_GROUP_N,
        "unreviewed_hours_small_group": len(unreviewed_hours) < SMALL_GROUP_N,
        "bot_merged_count": bot_merged,
        "bot_merged_pct": _pct(bot_merged, n),
        "human_merged_prs": len(human_merged_rows),
        "self_merged_count": self_merged,
        "self_merged_pct": _pct(self_merged, len(human_merged_rows)),
        "median_review_comments_per_100_lines": _median(depth),
        "test_touch_available": bool(known_test_touch),
        "test_touch_known_prs": len(known_test_touch),
        "test_touch_count": test_touch_count,
        "test_touch_pct": _pct(test_touch_count, len(known_test_touch)),
        "test_touch_unknown_prs": n - len(known_test_touch),
        "files_truncated_prs": truncated,
        "size_buckets": buckets,
    }


def repo_summary(repo: str, records: list[dict[str, Any]], meta: dict[str, Any]) -> dict[str, Any]:
    excluded = [r for r in records if r.get("excluded")]
    main = [r for r in records if r.get("in_main_metrics", not r.get("excluded"))]
    agent = [r for r in main if r["agent_marked"]]
    other = [r for r in main if not r["agent_marked"]]
    backport_n = sum(1 for r in excluded if r.get("exclusion_kind") == "backport")
    automation_n = sum(1 for r in excluded if r.get("exclusion_kind") == "automation")
    return {
        "repo": repo,
        "window": meta,
        "collected_prs": len(records),
        "excluded_prs": len(excluded),
        "excluded_backports": backport_n,
        "excluded_automation": automation_n,
        "merged_prs": len(main),
        "small_group": len(main) < SMALL_GROUP_N,
        "agent_marked_prs": len(agent),
        "agent_marked_pct": _pct(len(agent), len(main)),
        "agent_marked": cohort_summary(agent),
        "not_agent_marked": cohort_summary(other),
        "all": cohort_summary(main),
        "excluded": cohort_summary(excluded),
    }
