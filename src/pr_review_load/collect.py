"""Collect merged pull requests over a merge-date window.

Listing uses the GitHub search API sliced by week so the 1,000-result search
cap is not hit. Details are fetched with GraphQL in batches. Responses are
cached, and a per-repo progress file makes collection resumable.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Protocol

from pr_review_load.analyze import parse_repo
from pr_review_load.detect import extract_disclosure_answer

BATCH_SIZE = 8
NESTED_PAGE = 50
DEFAULT_SAMPLE_SEED = 20261001
WINDOW_BUCKETS = 9


class SupportsGitHub(Protocol):
    def get(self, path: str, params: dict[str, Any] | None = None) -> Any: ...

    def paginate(self, path: str, params: dict[str, Any] | None = None) -> list[Any]: ...

    def graphql(self, query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]: ...


def parse_iso(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def week_slices(since: datetime, until: datetime) -> list[tuple[datetime, datetime]]:
    slices: list[tuple[datetime, datetime]] = []
    cursor = since
    while cursor < until:
        nxt = min(cursor + timedelta(days=7), until)
        slices.append((cursor, nxt))
        cursor = nxt
    return slices


def _search_merged(
    client: SupportsGitHub,
    repo: str,
    start: datetime,
    end: datetime,
) -> list[dict[str, Any]]:
    # GitHub search date ranges are inclusive on both ends for dates, so use
    # timestamps and then filter locally.
    query = (
        f"repo:{repo} is:pr is:merged "
        f"merged:{start.date().isoformat()}..{end.date().isoformat()}"
    )
    items: list[dict[str, Any]] = []
    page = 1
    total = None
    while True:
        payload = client.get(
            "/search/issues",
            {"q": query, "per_page": 100, "page": page},
        )
        if not isinstance(payload, dict):
            raise RuntimeError("search/issues did not return an object")
        total = int(payload.get("total_count") or 0)
        chunk = list(payload.get("items") or [])
        items.extend(chunk)
        if len(chunk) < 100 or len(items) >= total or page >= 10:
            break
        page += 1
    if total is not None and total > 1000:
        # Split the slice; caller uses weekly slices, and this is a fallback.
        if (end - start) > timedelta(days=1):
            mid = start + (end - start) / 2
            return _search_merged(client, repo, start, mid) + _search_merged(
                client, repo, mid, end
            )
        raise RuntimeError(
            f"{repo} has more than 1000 merged PRs between {start} and {end}"
        )
    selected: list[dict[str, Any]] = []
    seen: set[int] = set()
    for item in items:
        number = int(item["number"])
        if number in seen:
            continue
        merged_at = ((item.get("pull_request") or {}).get("merged_at")) or item.get(
            "closed_at"
        )
        if not merged_at:
            continue
        merged = parse_iso(merged_at)
        if merged < start or merged >= end:
            continue
        seen.add(number)
        selected.append({"number": number, "merged_at": merged_at, "title": item.get("title")})
    return selected


def _search_closed_unmerged(
    client: SupportsGitHub,
    repo: str,
    start: datetime,
    end: datetime,
) -> list[dict[str, Any]]:
    query = (
        f"repo:{repo} is:pr is:unmerged is:closed "
        f"closed:{start.date().isoformat()}..{end.date().isoformat()}"
    )
    items: list[dict[str, Any]] = []
    page = 1
    total = None
    while True:
        payload = client.get(
            "/search/issues",
            {"q": query, "per_page": 100, "page": page},
        )
        if not isinstance(payload, dict):
            raise RuntimeError("search/issues did not return an object")
        total = int(payload.get("total_count") or 0)
        chunk = list(payload.get("items") or [])
        items.extend(chunk)
        if len(chunk) < 100 or len(items) >= total or page >= 10:
            break
        page += 1
    if total is not None and total > 1000:
        if (end - start) > timedelta(days=1):
            mid = start + (end - start) / 2
            return _search_closed_unmerged(client, repo, start, mid) + _search_closed_unmerged(
                client, repo, mid, end
            )
        raise RuntimeError(
            f"{repo} has more than 1000 closed-unmerged PRs between {start} and {end}"
        )
    selected: list[dict[str, Any]] = []
    seen: set[int] = set()
    for item in items:
        number = int(item["number"])
        if number in seen:
            continue
        merged_at = ((item.get("pull_request") or {}).get("merged_at"))
        if merged_at:
            continue
        closed_at = item.get("closed_at")
        if not closed_at:
            continue
        closed = parse_iso(closed_at)
        if closed < start or closed >= end:
            continue
        seen.add(number)
        selected.append({"number": number, "closed_at": closed_at, "title": item.get("title")})
    return selected


def list_closed_unmerged_in_window(
    client: SupportsGitHub,
    repo: str,
    since: datetime,
    until: datetime,
) -> list[dict[str, Any]]:
    found: dict[int, dict[str, Any]] = {}
    slices = week_slices(since, until)
    for index, (start, end) in enumerate(slices, start=1):
        print(
            f"  listing closed-unmerged {repo} slice {index}/{len(slices)} "
            f"({start.date().isoformat()} to {end.date().isoformat()})",
            file=sys.stderr,
        )
        for item in _search_closed_unmerged(client, repo, start, end):
            found[int(item["number"])] = item
    listed = list(found.values())
    listed.sort(key=lambda row: (row.get("closed_at") or "", int(row["number"])))
    return listed


def list_merged_in_window(
    client: SupportsGitHub,
    repo: str,
    since: datetime,
    until: datetime,
) -> list[dict[str, Any]]:
    found: dict[int, dict[str, Any]] = {}
    slices = week_slices(since, until)
    for index, (start, end) in enumerate(slices, start=1):
        print(
            f"  listing {repo} slice {index}/{len(slices)} "
            f"({start.date().isoformat()} to {end.date().isoformat()})",
            file=sys.stderr,
        )
        for item in _search_merged(client, repo, start, end):
            found[int(item["number"])] = item
    listed = list(found.values())
    listed.sort(key=lambda row: (row.get("merged_at") or "", int(row["number"])))
    return listed


def sample_spread(
    items: list[dict[str, Any]],
    sample_size: int,
    seed: int,
    since: datetime,
    until: datetime,
) -> list[dict[str, Any]]:
    """Reproducible sample spread across the merge-date window."""
    if sample_size <= 0 or sample_size >= len(items):
        return list(items)
    rng = random.Random(seed)
    span = max((until - since).total_seconds(), 1.0)
    buckets: list[list[dict[str, Any]]] = [[] for _ in range(WINDOW_BUCKETS)]
    for item in items:
        merged = parse_iso(item["merged_at"])
        offset = min(max((merged - since).total_seconds(), 0.0), span - 1e-6)
        index = min(int(offset / span * WINDOW_BUCKETS), WINDOW_BUCKETS - 1)
        buckets[index].append(item)

    nonempty = [i for i, bucket in enumerate(buckets) if bucket]
    allocation = {i: 0 for i in nonempty}
    remaining = sample_size
    # Give each nonempty bucket one slot first when the sample is large enough.
    if remaining >= len(nonempty):
        for i in nonempty:
            allocation[i] = 1
            remaining -= 1
    weights = {i: len(buckets[i]) for i in nonempty}
    total_weight = sum(weights.values()) or 1
    extras = {i: 0 for i in nonempty}
    for i in nonempty:
        extras[i] = int(remaining * weights[i] / total_weight)
    leftover = remaining - sum(extras.values())
    order = sorted(nonempty, key=lambda i: (-weights[i], i))
    for i in order:
        if leftover <= 0:
            break
        extras[i] += 1
        leftover -= 1
    for i in nonempty:
        allocation[i] += extras[i]
        allocation[i] = min(allocation[i], len(buckets[i]))

    chosen: list[dict[str, Any]] = []
    for i in nonempty:
        bucket = list(buckets[i])
        rng.shuffle(bucket)
        chosen.extend(bucket[: allocation[i]])

    if len(chosen) < sample_size:
        leftover_items = [item for item in items if item not in chosen]
        rng.shuffle(leftover_items)
        chosen.extend(leftover_items[: sample_size - len(chosen)])
    chosen.sort(key=lambda row: (row.get("merged_at") or "", int(row["number"])))
    return chosen[:sample_size]


_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def redact_emails(text: str) -> str:
    return _EMAIL.sub("<redacted-email>", text or "")


def _actor(node: dict[str, Any] | None) -> dict[str, Any] | None:
    if not node:
        return None
    typename = node.get("__typename") or "User"
    rest_type = "Bot" if str(typename).lower() == "bot" else "User"
    return {"login": node.get("login") or "", "type": rest_type, "__typename": typename}


def _slim_bundle(pr: dict[str, Any]) -> dict[str, Any]:
    labels = [node.get("name") for node in ((pr.get("labels") or {}).get("nodes") or []) if node]
    reviews = []
    for node in ((pr.get("reviews") or {}).get("nodes") or []):
        if not node:
            continue
        reviews.append(
            {
                "state": node.get("state"),
                "body": redact_emails(node.get("body") or ""),
                "user": _actor(node.get("author")),
                "submitted_at": node.get("submittedAt") or node.get("submitted_at"),
            }
        )
    issue_comments = []
    for node in ((pr.get("comments") or {}).get("nodes") or []):
        if not node:
            continue
        issue_comments.append(
            {
                "body": redact_emails(node.get("body") or ""),
                "user": _actor(node.get("author")),
                "created_at": node.get("createdAt") or node.get("created_at"),
            }
        )
    review_comments = []
    thread_comments_truncated = False
    for thread in ((pr.get("reviewThreads") or {}).get("nodes") or []):
        if not thread:
            continue
        comment_conn = thread.get("comments") or {}
        nodes = comment_conn.get("nodes") or []
        if int(comment_conn.get("totalCount") or 0) > len(nodes):
            thread_comments_truncated = True
        for node in nodes:
            if not node:
                continue
            review_comments.append(
                {
                    "body": redact_emails(node.get("body") or ""),
                    "user": _actor(node.get("author")),
                    "created_at": node.get("createdAt") or node.get("created_at"),
                }
            )
    commits = []
    for node in ((pr.get("commits") or {}).get("nodes") or []):
        message = ((node or {}).get("commit") or {}).get("message") or ""
        if message:
            commits.append({"commit": {"message": redact_emails(message)}})
    files = []
    for node in ((pr.get("files") or {}).get("nodes") or []):
        path = (node or {}).get("path")
        if path:
            files.append({"path": path})
    author = _actor(pr.get("author"))
    merged_by = _actor(pr.get("mergedBy"))
    pull = {
        "number": pr.get("number"),
        "title": pr.get("title"),
        "html_url": pr.get("url"),
        "body": redact_emails(pr.get("body") or ""),
        "disclosure_answer": extract_disclosure_answer(redact_emails(pr.get("body") or "")),
        "user": author,
        "merged_by": merged_by,
        "created_at": pr.get("createdAt"),
        "merged_at": pr.get("mergedAt"),
        "closed_at": pr.get("closedAt"),
        "additions": pr.get("additions") or 0,
        "deletions": pr.get("deletions") or 0,
        "head": {"ref": pr.get("headRefName")},
        "labels": labels,
        "performed_via_github_app": None,
    }
    return {
        "pull": pull,
        "reviews": reviews,
        "review_comments": review_comments,
        "issue_comments": issue_comments,
        "commits": commits,
        "files": files,
        "files_truncated": False,
        "_counts": {
            "reviews": (pr.get("reviews") or {}).get("totalCount") or 0,
            "comments": (pr.get("comments") or {}).get("totalCount") or 0,
            "review_threads": (pr.get("reviewThreads") or {}).get("totalCount") or 0,
            "commits": (pr.get("commits") or {}).get("totalCount") or 0,
            "files": (pr.get("files") or {}).get("totalCount") or 0,
            "thread_comments_truncated": thread_comments_truncated,
        },
    }


PR_FIELDS = """
      number
      title
      url
      body
      createdAt
      mergedAt
      closedAt
      additions
      deletions
      headRefName
      author { login __typename }
      mergedBy { login __typename }
      labels(first: 20) { nodes { name } }
      reviews(first: %d) { totalCount nodes { state body submittedAt author { login __typename } } }
      comments(first: %d) { totalCount nodes { body createdAt author { login __typename } } }
      reviewThreads(first: %d) { totalCount nodes { comments(first: 50) { totalCount nodes { body createdAt author { login __typename } } } } }
      commits(first: %d) { totalCount nodes { commit { message } } }
      files(first: 100) { totalCount nodes { path } }
""" % (
    NESTED_PAGE,
    NESTED_PAGE,
    NESTED_PAGE,
    NESTED_PAGE,
)


def _batch_query(numbers: list[int]) -> str:
    parts = []
    for index, number in enumerate(numbers):
        parts.append(f"p{index}: pullRequest(number: {int(number)}) {{ {PR_FIELDS} }}")
    inner = "\n".join(parts)
    return (
        "query($owner: String!, $name: String!) {\n"
        "  rateLimit { remaining resetAt cost }\n"
        "  repository(owner: $owner, name: $name) {\n"
        f"    {inner}\n"
        "  }\n"
        "}\n"
    )


def _thread_comments_truncated(bundle: dict[str, Any]) -> bool:
    return bool((bundle.get("_counts") or {}).get("thread_comments_truncated"))


def _needs_pagination(bundle: dict[str, Any]) -> bool:
    counts = bundle.get("_counts") or {}
    return (
        int(counts.get("reviews") or 0) > len(bundle.get("reviews") or [])
        or int(counts.get("comments") or 0) > len(bundle.get("issue_comments") or [])
        or int(counts.get("commits") or 0) > len(bundle.get("commits") or [])
        or int(counts.get("review_threads") or 0) > NESTED_PAGE
        or int(counts.get("files") or 0) > len(bundle.get("files") or [])
        or _thread_comments_truncated(bundle)
    )


def _paginate_connection(
    client: SupportsGitHub,
    owner: str,
    name: str,
    number: int,
    field: str,
    node_fields: str,
) -> list[dict[str, Any]]:
    nodes: list[dict[str, Any]] = []
    cursor = None
    while True:
        after = f', after: "{cursor}"' if cursor else ""
        query = f"""
        query($owner: String!, $name: String!, $number: Int!) {{
          repository(owner: $owner, name: $name) {{
            pullRequest(number: $number) {{
              {field}(first: 100{after}) {{
                pageInfo {{ hasNextPage endCursor }}
                nodes {{ {node_fields} }}
              }}
            }}
          }}
        }}
        """
        payload = client.graphql(query, {"owner": owner, "name": name, "number": number})
        connection = (
            (((payload.get("data") or {}).get("repository") or {}).get("pullRequest") or {}).get(
                field
            )
            or {}
        )
        nodes.extend([n for n in (connection.get("nodes") or []) if n])
        page = connection.get("pageInfo") or {}
        if not page.get("hasNextPage"):
            break
        cursor = page.get("endCursor")
        if not cursor:
            break
    return nodes


def _complete_bundle(
    client: SupportsGitHub,
    repo: str,
    bundle: dict[str, Any],
) -> dict[str, Any]:
    if not _needs_pagination(bundle):
        bundle.pop("_counts", None)
        return bundle
    owner, name = parse_repo(repo)
    number = int(bundle["pull"]["number"])
    counts = bundle.get("_counts") or {}
    if int(counts.get("reviews") or 0) > len(bundle.get("reviews") or []):
        nodes = _paginate_connection(
            client,
            owner,
            name,
            number,
            "reviews",
            "state body submittedAt author { login __typename }",
        )
        bundle["reviews"] = [
            {
                "state": n.get("state"),
                "body": redact_emails(n.get("body") or ""),
                "user": _actor(n.get("author")),
                "submitted_at": n.get("submittedAt") or n.get("submitted_at"),
            }
            for n in nodes
        ]
    if int(counts.get("comments") or 0) > len(bundle.get("issue_comments") or []):
        nodes = _paginate_connection(
            client,
            owner,
            name,
            number,
            "comments",
            "body createdAt author { login __typename }",
        )
        bundle["issue_comments"] = [
            {
                "body": redact_emails(n.get("body") or ""),
                "user": _actor(n.get("author")),
                "created_at": n.get("createdAt") or n.get("created_at"),
            }
            for n in nodes
        ]
    if int(counts.get("commits") or 0) > len(bundle.get("commits") or []):
        nodes = _paginate_connection(
            client,
            owner,
            name,
            number,
            "commits",
            "commit { message }",
        )
        bundle["commits"] = [
            {"commit": {"message": redact_emails(((n.get("commit") or {}).get("message") or ""))}}
            for n in nodes
            if (n.get("commit") or {}).get("message")
        ]
        if int(counts.get("commits") or 0) > len(bundle.get("commits") or []):
            # GitHub's pull-request commits connection stops at 250 commits.
            print(
                f"  warning: {repo}#{number} has {counts.get('commits')} commits; "
                f"GitHub returned {len(bundle.get('commits') or [])}",
                file=sys.stderr,
            )
    if int(counts.get("files") or 0) > len(bundle.get("files") or []):
        nodes = _paginate_connection(
            client,
            owner,
            name,
            number,
            "files",
            "path",
        )
        bundle["files"] = [{"path": n.get("path")} for n in nodes if n.get("path")]
        if int(counts.get("files") or 0) > len(bundle.get("files") or []):
            bundle["files_truncated"] = True
            print(
                f"  warning: {repo}#{number} file list truncated at "
                f"{len(bundle.get('files') or [])} of {counts.get('files')}",
                file=sys.stderr,
            )
    if (
        int(counts.get("review_threads") or 0) > NESTED_PAGE
        or _thread_comments_truncated(bundle)
    ):
        threads = _paginate_connection(
            client,
            owner,
            name,
            number,
            "reviewThreads",
            "comments(first: 100) { totalCount nodes { body createdAt author { login __typename } } }",
        )
        comments = []
        for thread in threads:
            for node in ((thread.get("comments") or {}).get("nodes") or []):
                if node:
                    comments.append(
                        {
                            "body": redact_emails(node.get("body") or ""),
                            "user": _actor(node.get("author")),
                            "created_at": node.get("createdAt") or node.get("created_at"),
                        }
                    )
        bundle["review_comments"] = comments
    bundle.pop("_counts", None)
    return bundle


def _progress_path(progress_dir: Path, repo: str, kind: str = "merged") -> Path:
    suffix = "" if kind == "merged" else f".{kind}"
    return progress_dir / f"{repo.replace('/', '__')}{suffix}.progress.json.gz"


def _load_progress(path: Path) -> dict[str, Any]:
    import gzip

    if str(path).endswith(".gz"):
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            return json.load(handle)
    return json.loads(path.read_text(encoding="utf-8"))


def _save_progress(path: Path, payload: dict[str, Any]) -> None:
    import gzip

    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        json.dump(payload, handle, separators=(",", ":"))
        handle.write("\n")


def fetch_bundles(
    client: SupportsGitHub,
    repo: str,
    numbers: list[int],
    progress_dir: Path | None = None,
    progress_kind: str = "merged",
) -> list[dict[str, Any]]:
    owner, name = parse_repo(repo)
    done: dict[int, dict[str, Any]] = {}
    progress_file = _progress_path(progress_dir, repo, progress_kind) if progress_dir else None
    if progress_file and progress_file.exists():
        saved = _load_progress(progress_file)
        for bundle in saved.get("bundles") or []:
            number = int((bundle.get("pull") or {}).get("number"))
            done[number] = bundle
        print(
            f"  resuming {repo}: {len(done)} pull requests already collected",
            file=sys.stderr,
        )
    elif progress_dir and progress_kind == "merged":
        legacy = progress_dir / f"{repo.replace('/', '__')}.progress.json"
        if legacy.exists():
            saved = _load_progress(legacy)
            for bundle in saved.get("bundles") or []:
                number = int((bundle.get("pull") or {}).get("number"))
                done[number] = bundle
            print(
                f"  resuming {repo} from legacy progress: {len(done)} pull requests",
                file=sys.stderr,
            )

    pending = [n for n in numbers if n not in done]
    for offset in range(0, len(pending), BATCH_SIZE):
        batch = pending[offset : offset + BATCH_SIZE]
        payload = client.graphql(_batch_query(batch), {"owner": owner, "name": name})
        repo_data = ((payload.get("data") or {}).get("repository")) or {}
        for index, number in enumerate(batch):
            pr = repo_data.get(f"p{index}")
            if not pr:
                raise RuntimeError(f"missing GraphQL pull request {repo}#{number}")
            bundle = _complete_bundle(client, repo, _slim_bundle(pr))
            done[number] = bundle
        if progress_file:
            ordered = [done[n] for n in numbers if n in done]
            _save_progress(progress_file, {"repo": repo, "bundles": ordered})
        print(
            f"  {repo}: fetched {len(done)}/{len(numbers)} "
            f"({min(offset + BATCH_SIZE, len(pending))}/{len(pending)} this pass)",
            file=sys.stderr,
        )
    return [done[n] for n in numbers]


def collect_repo(
    client: SupportsGitHub,
    repo: str,
    since: datetime,
    until: datetime,
    max_prs: int = 0,
    seed: int = DEFAULT_SAMPLE_SEED,
    progress_dir: Path | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    listed = list_merged_in_window(client, repo, since, until)
    population = len(listed)
    method = "census"
    selected = listed
    if max_prs and max_prs < population:
        method = "sample"
        repo_seed = int(
            hashlib.sha256(f"{seed}:{repo}".encode("utf-8")).hexdigest()[:8], 16
        )
        selected = sample_spread(listed, max_prs, repo_seed, since, until)
    numbers = [int(item["number"]) for item in selected]
    print(
        f"  {repo}: {population} merged PRs in window; collecting {len(numbers)} ({method})",
        file=sys.stderr,
    )
    bundles = fetch_bundles(client, repo, numbers, progress_dir=progress_dir)
    meta = {
        "since": since.isoformat(),
        "until": until.isoformat(),
        "population_merged_prs": population,
        "sampled_merged_prs": len(bundles),
        "selection": method,
        "max_prs": max_prs or None,
        "seed": seed if method == "sample" else None,
        "source": "live-graphql",
        "note": (
            "Complete census of pull requests merged in the window."
            if method == "census"
            else (
                "Reproducible random sample spread across the merge-date window, "
                f"seed {seed}."
            )
        ),
    }
    return bundles, meta


def collect_closed_unmerged(
    client: SupportsGitHub,
    repo: str,
    since: datetime,
    until: datetime,
    progress_dir: Path | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    listed = list_closed_unmerged_in_window(client, repo, since, until)
    numbers = [int(item["number"]) for item in listed]
    print(
        f"  {repo}: {len(numbers)} closed-unmerged PRs in window",
        file=sys.stderr,
    )
    bundles = fetch_bundles(
        client,
        repo,
        numbers,
        progress_dir=progress_dir,
        progress_kind="unmerged",
    )
    meta = {
        "population_closed_unmerged_prs": len(listed),
        "sampled_closed_unmerged_prs": len(bundles),
        "closed_unmerged_selection": "census",
    }
    return bundles, meta
