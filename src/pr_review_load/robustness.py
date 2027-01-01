"""How much a marked-versus-other gap depends on a few authors.

Pull requests by one author are not independent, so a complete census still
leaves real uncertainty about what a gap means. This module reports the gap
with an author-clustered bootstrap interval, the gap without the author who
opened the most agent-marked pull requests, the range over leaving out every
author in turn, and the gap within authors who have both kinds of pull request.

Nothing here depends on author names. Authors are ordered by their counts, so
logins and the pseudonymous keys in the published dataset give equal results.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Any

import numpy as np

from pr_review_load.metrics import SMALL_GROUP_N, _pct, cohort_summary, parse_time

BOOTSTRAP_DRAWS = 4000
BOOTSTRAP_SEED = 20261230
METRICS = {
    "any_human_review": "has_any_human_review",
    "formal_human_review": "has_human_review",
}


def _points(value: float | None) -> float | None:
    return None if value is None else round(100.0 * float(value), 1)


def _author_table(rows: list[dict[str, Any]], field: str) -> np.ndarray:
    """One row per author: marked n, marked hits, other n, other hits."""
    cells: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0, 0])
    for row in rows:
        offset = 0 if row["agent_marked"] else 2
        cell = cells[str(row.get("author") or "")]
        cell[offset] += 1
        cell[offset + 1] += int(bool(row[field]))
    ordered = sorted((tuple(c) for c in cells.values()), reverse=True)
    return np.array(ordered, dtype=float).reshape(-1, 4)


def _gap(totals: np.ndarray) -> np.ndarray:
    with np.errstate(divide="ignore", invalid="ignore"):
        return totals[..., 1] / totals[..., 0] - totals[..., 3] / totals[..., 2]


def _interval(values: np.ndarray) -> list[float] | None:
    values = values[np.isfinite(values)]
    if values.size == 0:
        return None
    low, high = np.percentile(values, [2.5, 97.5])
    return [_points(low), _points(high)]


def _resample(table: np.ndarray) -> np.ndarray:
    """Column totals for each bootstrap draw of authors, with replacement.

    RandomState is used because NumPy guarantees its stream never changes.
    Generator methods may change between versions, which would break the exact
    reproduction check.
    """
    n = len(table)
    uniform = np.random.RandomState(BOOTSTRAP_SEED).random_sample((BOOTSTRAP_DRAWS, n))
    picks = (uniform * n).astype(int)
    return table[picks].sum(axis=1)


def gap_report(rows: list[dict[str, Any]], field: str) -> dict[str, Any] | None:
    """Marked-minus-other gap in points, or None when either group is empty."""
    table = _author_table(rows, field)
    totals = table.sum(axis=0)
    if len(table) == 0 or totals[0] == 0 or totals[2] == 0:
        return None
    gap = float(_gap(totals))
    draws = _resample(table)
    with np.errstate(divide="ignore", invalid="ignore"):
        marked_ci = _interval(draws[:, 1] / draws[:, 0])
        other_ci = _interval(draws[:, 3] / draws[:, 2])

    left_out = _gap(totals - table)
    finite = left_out[np.isfinite(left_out)]
    flips = int(np.sum(np.sign(np.round(finite, 12)) == -np.sign(round(gap, 12)))) if gap else 0

    # Rows are sorted by marked count, so the first is the top marked author.
    rest = table[1:]
    rest_totals = rest.sum(axis=0)
    has_rest = len(rest) > 0 and rest_totals[0] > 0 and rest_totals[2] > 0

    both = table[(table[:, 0] > 0) & (table[:, 2] > 0)]
    within = None
    if len(both):
        weight = np.minimum(both[:, 0], both[:, 2])
        within = float((_gap(both) * weight).sum() / weight.sum())
    return {
        "gap_points": _points(gap),
        "gap_interval_95": _interval(_gap(draws)),
        "marked_rate_interval_95": marked_ci,
        "other_rate_interval_95": other_ci,
        "without_top_marked_author": {
            "marked_pct": _points(rest_totals[1] / rest_totals[0]) if has_rest else None,
            "marked_prs": int(rest_totals[0]),
            "other_pct": _points(rest_totals[3] / rest_totals[2]) if has_rest else None,
            "other_prs": int(rest_totals[2]),
            "gap_points": _points(_gap(rest_totals)) if has_rest else None,
            "gap_interval_95": _interval(_gap(_resample(rest))) if has_rest else None,
        },
        "leave_one_author_out": {
            "authors": len(table),
            "min_gap_points": _points(finite.min()) if finite.size else None,
            "max_gap_points": _points(finite.max()) if finite.size else None,
            "sign_changes": flips,
        },
        "within_author": {
            "authors_with_both": len(both),
            "weighted_gap_points": _points(within),
        },
    }


def _authors(rows: list[dict[str, Any]]) -> dict[str, Any]:
    counts: dict[str, int] = defaultdict(int)
    for row in rows:
        counts[str(row.get("author") or "")] += 1
    top = max(counts.values(), default=0)
    return {
        "prs": len(rows),
        "authors": len(counts),
        "top_author_prs": top,
        "top_author_share_pct": _pct(top, len(rows)),
    }


def opened_since(rows: list[dict[str, Any]], since: str | None) -> list[dict[str, Any]]:
    start: datetime | None = parse_time(since)
    if start is None:
        return list(rows)
    return [r for r in rows if r.get("created_at") and parse_time(r["created_at"]) >= start]


def comparison_report(
    records: list[dict[str, Any]], prompt_since: str | None = None
) -> dict[str, Any]:
    """Compare marked and other pull requests on a like-for-like cohort.

    ``prompt_since`` limits the cohort to pull requests opened after the
    repository's template began asking about AI use.
    """
    main = [r for r in records if r.get("in_main_metrics", not r.get("excluded"))]
    rows = opened_since(main, prompt_since)
    marked = [r for r in rows if r["agent_marked"]]
    other = [r for r in rows if not r["agent_marked"]]
    reason = None
    if not marked or not other:
        reason = "one of the two groups is empty"
    elif min(len(marked), len(other)) < SMALL_GROUP_N:
        reason = f"one group has fewer than {SMALL_GROUP_N} pull requests"
    return {
        "opened_since": prompt_since,
        "comparable": reason is None,
        "not_comparable_reason": reason,
        "marked": {**_authors(marked), "summary": _rates(marked)},
        "other": {**_authors(other), "summary": _rates(other)},
        "gaps": {name: gap_report(rows, field) for name, field in METRICS.items()},
    }


def _rates(rows: list[dict[str, Any]]) -> dict[str, Any]:
    cohort = cohort_summary(rows)
    keys = (
        "any_human_review_count",
        "any_human_review_pct",
        "human_review_count",
        "human_review_pct",
        "median_hours_to_merge",
        "median_hours_to_merge_reviewed",
        "median_hours_to_merge_unreviewed",
    )
    return {key: cohort[key] for key in keys}


def disclosure_prompt_report(
    records: list[dict[str, Any]],
    unmerged: list[dict[str, Any]] | None,
    prompt_since: str | None,
) -> dict[str, Any] | None:
    """Outcomes by disclosure answer, for pull requests opened after the prompt."""
    if not prompt_since:
        return None
    main = [r for r in records if r.get("in_main_metrics", not r.get("excluded"))]
    settled = [r for r in unmerged or [] if r.get("in_merge_rate")]

    def block(keep) -> dict[str, Any]:
        merged_rows = [r for r in opened_since(main, prompt_since) if keep(r)]
        closed_rows = [r for r in opened_since(settled, prompt_since) if keep(r)]
        total = len(merged_rows) + len(closed_rows)
        return {
            "merged_prs": len(merged_rows),
            "settled_prs": total,
            "merge_rate_pct": _pct(len(merged_rows), total) if unmerged is not None else None,
            **_rates(merged_rows),
        }

    return {
        "opened_since": prompt_since,
        "merged_opened_before": len(main) - len(opened_since(main, prompt_since)),
        "agent_marked": block(lambda r: r["agent_marked"]),
        "not_agent_marked": block(lambda r: not r["agent_marked"]),
        "answered_yes": block(lambda r: r.get("disclosure_answer") == "yes"),
        "answered_no": block(lambda r: r.get("disclosure_answer") == "no"),
        "unknown": block(lambda r: r.get("disclosure_answer") not in {"yes", "no"}),
    }
