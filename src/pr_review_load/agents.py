"""Assign a primary agent and a signal-reliability label to each mark.

Reliability, strongest first:
1. exact bot account or app
2. branch prefix
3. body marker
4. commit trailer
5. self-reported disclosure

A YES AI-usage disclosure with no stronger signal is labeled
``other/unspecified AI disclosure``. Kubernetes marks in the current census
are mostly of that kind.
"""

from __future__ import annotations

from typing import Any

SMALL_GROUP_N = 20


def _pct(numerator: int, denominator: int) -> float | None:
    if denominator == 0:
        return None
    return round(100.0 * numerator / denominator, 1)

RELIABILITY_ORDER = (
    "exact_bot_or_app",
    "branch_prefix",
    "body_marker",
    "commit_trailer",
    "self_reported_disclosure",
)

AGENT_ORDER = (
    "Claude Code",
    "Codex",
    "Cursor",
    "Copilot",
    "Devin",
    "other/unspecified AI disclosure",
)

_AUTHOR_AGENT = {
    "copilot": "Copilot",
    "copilot-swe-agent": "Copilot",
    "devin-ai-integration": "Devin",
    "devin-ai": "Devin",
    "cursor": "Cursor",
    "cursoragent": "Cursor",
    "cursor-com": "Cursor",
    "claude": "Claude Code",
    "anthropic-claude": "Claude Code",
    "chatgpt-codex-connector": "Codex",
    "codex": "Codex",
    "openai-codex": "Codex",
    "openai": "Codex",
}

_APP_AGENT = {
    "claude": "Claude Code",
    "cursor": "Cursor",
    "copilot-swe-agent": "Copilot",
    "devin-ai-integration": "Devin",
    "chatgpt-codex-connector": "Codex",
}

_BRANCH_AGENT = {
    "copilot/": "Copilot",
    "codex/": "Codex",
    "cursor/": "Cursor",
    "claude/": "Claude Code",
    "devin/": "Devin",
}


def _agent_from_text(text: str) -> str | None:
    haystack = text.lower()
    if "claude" in haystack:
        return "Claude Code"
    if "codex" in haystack:
        return "Codex"
    if "cursor" in haystack:
        return "Cursor"
    if "copilot" in haystack:
        return "Copilot"
    if "devin" in haystack:
        return "Devin"
    return None


def classify_reason(reason: str) -> tuple[str, str] | None:
    """Return ``(agent, reliability)`` for one detection reason."""
    if reason.startswith("author:"):
        login = reason.split(":", 1)[1]
        agent = _AUTHOR_AGENT.get(login) or _agent_from_text(login) or "other/unspecified AI disclosure"
        return agent, "exact_bot_or_app"
    if reason.startswith("app:"):
        slug = reason.split(":", 1)[1]
        agent = _APP_AGENT.get(slug) or _agent_from_text(slug) or "other/unspecified AI disclosure"
        return agent, "exact_bot_or_app"
    if reason.startswith("branch:"):
        prefix = reason.split(":", 1)[1]
        agent = _BRANCH_AGENT.get(prefix) or _agent_from_text(prefix) or "other/unspecified AI disclosure"
        return agent, "branch_prefix"
    if reason.startswith("commit:"):
        marker = reason.split(":", 1)[1]
        agent = _agent_from_text(marker) or "other/unspecified AI disclosure"
        return agent, "commit_trailer"
    if reason in {"body:ai_disclosure", "body:ai_disclosure_text"}:
        return "other/unspecified AI disclosure", "self_reported_disclosure"
    if reason.startswith("body:"):
        marker = reason.split(":", 1)[1]
        agent = _agent_from_text(marker) or "other/unspecified AI disclosure"
        return agent, "body_marker"
    return None


def assign_agent(reasons: list[str] | None) -> dict[str, Any]:
    classified: list[tuple[str, str, str]] = []
    for reason in reasons or []:
        parsed = classify_reason(reason)
        if parsed:
            classified.append((parsed[0], parsed[1], reason))
    if not classified:
        return {
            "agent": None,
            "signal_reliability": None,
            "agent_signals": [],
        }
    classified.sort(key=lambda row: RELIABILITY_ORDER.index(row[1]))
    agent, reliability, _reason = classified[0]
    # A disclosure-only mark stays unspecified even if the body later names a tool
    # in free text that did not match a stronger marker.
    if reliability == "self_reported_disclosure":
        agent = "other/unspecified AI disclosure"
    return {
        "agent": agent,
        "signal_reliability": reliability,
        "agent_signals": [
            {"agent": item[0], "signal_reliability": item[1], "reason": item[2]}
            for item in classified
        ],
    }


def annotate_record(record: dict[str, Any]) -> dict[str, Any]:
    assigned = assign_agent(record.get("agent_reasons") if record.get("agent_marked") else [])
    record["agent"] = assigned["agent"]
    record["signal_reliability"] = assigned["signal_reliability"]
    record["agent_signals"] = assigned["agent_signals"]
    return record


def agent_breakdown(records: list[dict[str, Any]]) -> dict[str, Any]:
    main = [r for r in records if r.get("in_main_metrics", not r.get("excluded"))]
    # Rows read back from the slim dataset carry the label but not the reasons.
    marked = [
        dict(r) if r.get("signal_reliability") else annotate_record(dict(r))
        for r in main
        if r.get("agent_marked")
    ]
    by_agent: dict[str, Any] = {}
    reliability_counts: dict[str, int] = {key: 0 for key in RELIABILITY_ORDER}
    for agent in AGENT_ORDER:
        rows = [r for r in marked if r.get("agent") == agent]
        reliability: dict[str, int] = {}
        for row in rows:
            label = row.get("signal_reliability") or "unknown"
            reliability[label] = reliability.get(label, 0) + 1
            if label in reliability_counts:
                reliability_counts[label] += 1
        from pr_review_load.metrics import cohort_summary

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
