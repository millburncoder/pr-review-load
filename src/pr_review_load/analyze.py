"""Fetch merged pull requests and compute review-load summaries."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Protocol

from pr_review_load.agents import annotate_record
from pr_review_load.detect import classify_exclusion, detect_agent, extract_disclosure_answer
from pr_review_load.metrics import pr_record, repo_summary
from pr_review_load.rules import Rules
from pr_review_load.test_touch import files_truncated, touches_test_file

__all__ = [
    "analyze_repo",
    "records_from_bundles",
    "repo_summary",
    "parse_repo",
]


class SupportsGet(Protocol):
    def get(self, path: str, params: dict[str, Any] | None = None) -> Any: ...

    def paginate(self, path: str, params: dict[str, Any] | None = None) -> list[Any]: ...


def parse_repo(repo: str) -> tuple[str, str]:
    if repo.count("/") != 1:
        raise ValueError(f"repo must look like owner/name, got {repo!r}")
    owner, name = repo.split("/", 1)
    if not owner or not name:
        raise ValueError(f"repo must look like owner/name, got {repo!r}")
    return owner, name


def _parse_iso(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def list_merged_pulls(
    client: SupportsGet,
    repo: str,
    since: datetime,
    max_prs: int,
    until: datetime | None = None,
) -> list[dict[str, Any]]:
    """REST fallback used by recorded tests. Live runs use search + GraphQL."""
    owner, name = parse_repo(repo)
    until = until or datetime.now(timezone.utc)
    selected: list[dict[str, Any]] = []
    page = 1
    while True:
        chunk = client.get(
            f"/repos/{owner}/{name}/pulls",
            {
                "state": "closed",
                "sort": "updated",
                "direction": "desc",
                "per_page": 100,
                "page": page,
            },
        )
        if not chunk:
            break
        stop = False
        for item in chunk:
            updated = item.get("updated_at")
            if updated and _parse_iso(updated) < since:
                stop = True
                break
            merged_at = item.get("merged_at")
            if not merged_at:
                continue
            merged = _parse_iso(merged_at)
            if merged < since or merged >= until:
                continue
            selected.append(item)
        if stop or len(chunk) < 100:
            break
        page += 1
    selected.sort(key=lambda p: p.get("merged_at") or "", reverse=True)
    if max_prs and max_prs < len(selected):
        return selected[:max_prs]
    return selected


def fetch_pr_bundle(client: SupportsGet, repo: str, number: int, fetch_commits: bool) -> dict[str, Any]:
    owner, name = parse_repo(repo)
    pull = client.get(f"/repos/{owner}/{name}/pulls/{number}")
    reviews = client.paginate(f"/repos/{owner}/{name}/pulls/{number}/reviews")
    comments = client.paginate(f"/repos/{owner}/{name}/pulls/{number}/comments")
    issue_comments: list[dict[str, Any]] = []
    try:
        issue_comments = client.paginate(f"/repos/{owner}/{name}/issues/{number}/comments")
    except AssertionError:
        issue_comments = []
    commits: list[dict[str, Any]] = []
    if fetch_commits:
        commits = client.paginate(f"/repos/{owner}/{name}/pulls/{number}/commits")
    if "disclosure_answer" not in pull:
        pull = dict(pull)
        pull["disclosure_answer"] = extract_disclosure_answer(str(pull.get("body") or ""))
    bundle: dict[str, Any] = {
        "pull": pull,
        "reviews": reviews,
        "review_comments": comments,
        "issue_comments": issue_comments,
        "commits": commits,
    }
    try:
        files = client.paginate(f"/repos/{owner}/{name}/pulls/{number}/files")
    except AssertionError:
        return bundle
    bundle["files"] = [
        {"path": item.get("filename") or item.get("path")}
        for item in files
        if isinstance(item, dict)
    ]
    bundle["files_truncated"] = len(files) >= 3000
    return bundle


def commit_messages(commits: list[dict[str, Any]]) -> list[str]:
    messages: list[str] = []
    for commit in commits:
        message = ((commit.get("commit") or {}).get("message")) or ""
        if message:
            messages.append(message)
    return messages


def records_from_bundles(
    repo: str,
    bundles: list[dict[str, Any]],
    rules: Rules,
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for bundle in bundles:
        pull = bundle["pull"]
        detection = detect_agent(pull, rules, commit_messages(bundle.get("commits") or []))
        exclusion = classify_exclusion(pull, rules)
        records.append(
            annotate_record(
                pr_record(
                    repo,
                    pull,
                    bundle.get("reviews") or [],
                    bundle.get("review_comments") or [],
                    detection,
                    rules,
                    issue_comments=bundle.get("issue_comments") or [],
                    exclusion=exclusion,
                    touches_test_file=touches_test_file(bundle),
                    files_truncated=files_truncated(bundle),
                )
            )
        )
    return records


def analyze_repo(
    client: SupportsGet,
    repo: str,
    rules: Rules,
    days: int = 90,
    max_prs: int = 80,
    fetch_commits: bool = True,
    now: datetime | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    now = now or datetime.now(timezone.utc)
    since = now - timedelta(days=days)
    listed = list_merged_pulls(client, repo, since, max_prs, until=now)
    bundles = [
        fetch_pr_bundle(client, repo, int(item["number"]), fetch_commits) for item in listed
    ]
    records = records_from_bundles(repo, bundles, rules)
    meta = {
        "days": days,
        "max_prs": max_prs,
        "since": since.isoformat(),
        "until": now.isoformat(),
        "fetch_commits": fetch_commits,
        "sampled_merged_prs": len(records),
        "selection": "census" if not max_prs or max_prs >= len(listed) else "recent_cap",
        "note": (
            "Merged pull requests in the window, selected by merge date. "
            "Agent marks are a floor."
        ),
    }
    return records, repo_summary(repo, records, meta)
