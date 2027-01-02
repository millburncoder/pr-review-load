"""Pick the next public repositories for the weekly scan.

The picker is deterministic: the same queue, scanned history, date, and GitHub
responses produce the same list. It uses only the Python standard library.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Optional

API = "https://api.github.com"
USER_AGENT = "pr-review-load-weekly/0.2 (public GitHub data)"

Getter = Callable[[str, Optional[dict]], Any]


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def load_config(path: Path | None = None) -> dict[str, Any]:
    config_path = path or (repo_root() / "config" / "weekly-scan.json")
    return json.loads(config_path.read_text(encoding="utf-8"))


def parse_queue(path: Path) -> list[str]:
    repos: list[str] = []
    seen: set[str] = set()
    if not path.exists():
        return repos
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        repo = line.split()[0]
        if repo.count("/") != 1:
            continue
        if repo not in seen:
            seen.add(repo)
            repos.append(repo)
    return repos


def parse_scanned(text: str) -> set[str]:
    scanned: set[str] = set()
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        repo = line.split(",", 1)[0].strip()
        if repo.count("/") == 1:
            scanned.add(repo)
    return scanned


def iso_week_id(day: date) -> str:
    iso = day.isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


def utc_today(value: str | None = None) -> date:
    if value:
        return date.fromisoformat(value)
    return datetime.now(timezone.utc).date()


def _git_show(repo: Path, spec: str) -> str | None:
    try:
        completed = subprocess.run(
            ["git", "-C", str(repo), "show", spec],
            check=False,
            capture_output=True,
            text=True,
            timeout=20,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if completed.returncode != 0:
        return None
    return completed.stdout


def load_scanned_history(
    root: Path,
    scanned_file: Path | None = None,
    branch: str = "weekly-results",
) -> tuple[set[str], str]:
    if scanned_file is not None:
        text = scanned_file.read_text(encoding="utf-8") if scanned_file.exists() else ""
        return parse_scanned(text), str(scanned_file)
    for spec in (
        f"origin/{branch}:config/scanned-repos.txt",
        f"{branch}:config/scanned-repos.txt",
    ):
        text = _git_show(root, spec)
        if text is not None:
            return parse_scanned(text), spec
    local = root / "config" / "scanned-repos.txt"
    if local.exists():
        return parse_scanned(local.read_text(encoding="utf-8")), str(local)
    return set(), "none"


def resolve_token(explicit: str | None = None) -> str | None:
    if explicit:
        return explicit
    for key in ("PR_REVIEW_LOAD_TOKEN", "GITHUB_TOKEN", "GH_TOKEN"):
        value = os.environ.get(key)
        if value:
            return value
    gh = shutil.which("gh")
    if not gh:
        return None
    try:
        completed = subprocess.run(
            [gh, "auth", "token"],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    token = (completed.stdout or "").strip()
    if completed.returncode == 0 and token:
        return token
    return None


class GitHubGET:
    """Minimal authenticated GET helper. Tokens are never printed."""

    def __init__(self, token: str | None = None) -> None:
        self.token = resolve_token(token)
        self.calls = 0

    def __call__(self, path: str, params: dict[str, Any] | None = None) -> Any:
        url = path if path.startswith("http") else f"{API}{path}"
        if params:
            url = f"{url}?{urllib.parse.urlencode(params, doseq=True)}"
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": USER_AGENT,
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        request = urllib.request.Request(url, headers=headers)
        self.calls += 1
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"GitHub API {exc.code} for {path}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"GitHub API request failed for {path}") from exc


def is_public_repo(payload: dict[str, Any] | None) -> bool:
    """Fail closed: missing or non-public metadata is treated as not public."""
    if not isinstance(payload, dict):
        return False
    if payload.get("private") is True:
        return False
    visibility = payload.get("visibility")
    if visibility is not None and str(visibility).lower() != "public":
        return False
    if payload.get("private") is False:
        return True
    return str(visibility or "").lower() == "public"


def fetch_repo(getter: Getter, repo: str) -> dict[str, Any] | None:
    owner, name = repo.split("/", 1)
    try:
        payload = getter(f"/repos/{owner}/{name}", None)
    except Exception:
        return None
    return payload if isinstance(payload, dict) else None


def merged_pr_count(getter: Getter, repo: str, since: date, until: date) -> int | None:
    end = until - timedelta(days=1)
    query = (
        f"repo:{repo} is:pr is:merged "
        f"merged:{since.isoformat()}..{end.isoformat()}"
    )
    try:
        payload = getter("/search/issues", {"q": query, "per_page": 1})
    except Exception:
        return None
    if not isinstance(payload, dict) or "total_count" not in payload:
        return None
    return int(payload.get("total_count") or 0)


def _eligible_metadata(
    payload: dict[str, Any] | None,
    *,
    require_organization: bool,
    exclude_forks: bool,
    exclude_archived: bool,
) -> tuple[bool, str]:
    if not is_public_repo(payload):
        return False, "not public or visibility unknown"
    assert payload is not None
    if exclude_forks and payload.get("fork"):
        return False, "fork"
    if exclude_archived and payload.get("archived"):
        return False, "archived"
    owner_type = ((payload.get("owner") or {}).get("type"))
    if require_organization and str(owner_type or "") != "Organization":
        return False, "not organization-owned"
    return True, "ok"


def discover_candidates(
    getter: Getter,
    *,
    day: date,
    config: dict[str, Any],
) -> list[dict[str, Any]]:
    discovery = config["discovery"]
    pushed_after = day - timedelta(days=int(discovery["pushed_within_days"]))
    query = (
        f"stars:>={int(discovery['min_stars'])} "
        f"fork:false archived:false is:public "
        f"pushed:>={pushed_after.isoformat()}"
    )
    found: dict[str, dict[str, Any]] = {}
    pages = int(discovery.get("search_pages") or 5)
    for page in range(1, pages + 1):
        payload = getter(
            "/search/repositories",
            {
                "q": query,
                "sort": "stars",
                "order": "desc",
                "per_page": 100,
                "page": page,
            },
        )
        items = list((payload or {}).get("items") or []) if isinstance(payload, dict) else []
        for item in items:
            full_name = item.get("full_name")
            if not full_name or full_name in found:
                continue
            found[str(full_name)] = item
        if len(items) < 100:
            break
    ranked = sorted(
        found.values(),
        key=lambda row: (-int(row.get("stargazers_count") or 0), str(row.get("full_name") or "")),
    )
    return ranked


def pick_weekly_repos(
    *,
    day: date,
    getter: Getter,
    queue: Iterable[str],
    scanned: Iterable[str],
    published: Iterable[str],
    config: dict[str, Any],
    limit: int | None = None,
) -> dict[str, Any]:
    want = int(limit or config.get("repos_per_week") or 5)
    blocked = set(scanned) | set(published)
    discovery_cfg = config["discovery"]
    window_days = int(config.get("window_days") or 90)
    since = day - timedelta(days=window_days)
    picked: list[str] = []
    skipped: list[dict[str, str]] = []
    sources: dict[str, str] = {}

    def consider(repo: str, source: str, payload: dict[str, Any] | None, require_activity: bool) -> None:
        if repo in blocked or repo in picked:
            skipped.append({"repo": repo, "reason": "already scanned or published", "source": source})
            return
        ok, reason = _eligible_metadata(
            payload,
            require_organization=True,
            exclude_forks=True,
            exclude_archived=True,
        )
        if not ok:
            skipped.append({"repo": repo, "reason": reason, "source": source})
            return
        if require_activity:
            stars = int((payload or {}).get("stargazers_count") or 0)
            if stars < int(discovery_cfg["min_stars"]):
                skipped.append({"repo": repo, "reason": "below star floor", "source": source})
                return
            pushed = str((payload or {}).get("pushed_at") or "")
            if pushed:
                pushed_day = datetime.fromisoformat(pushed.replace("Z", "+00:00")).date()
                if pushed_day < day - timedelta(days=int(discovery_cfg["pushed_within_days"])):
                    skipped.append({"repo": repo, "reason": "not pushed recently", "source": source})
                    return
            count = merged_pr_count(getter, repo, since, day)
            if count is None:
                skipped.append({"repo": repo, "reason": "merged-PR count unavailable", "source": source})
                return
            if count < int(discovery_cfg["min_merged_prs_90d"]):
                skipped.append(
                    {
                        "repo": repo,
                        "reason": f"fewer than {discovery_cfg['min_merged_prs_90d']} merged PRs in {window_days} days",
                        "source": source,
                    }
                )
                return
        picked.append(repo)
        sources[repo] = source

    for repo in queue:
        if len(picked) >= want:
            break
        consider(repo, "queue", fetch_repo(getter, repo), require_activity=False)

    used_discovery = False
    if len(picked) < want:
        used_discovery = True
        for item in discover_candidates(getter, day=day, config=config):
            if len(picked) >= want:
                break
            repo = str(item.get("full_name") or "")
            if not repo:
                continue
            consider(repo, "discovery", item, require_activity=True)

    reason = None
    if len(picked) < want:
        if not picked:
            reason = (
                "No eligible repositories remained after skipping scanned, published, "
                "and non-public entries, and discovery found no further matches."
            )
        else:
            reason = (
                f"Only {len(picked)} eligible repositories remained; "
                f"the weekly target is {want}."
            )
    return {
        "date": day.isoformat(),
        "week": iso_week_id(day),
        "repos": picked,
        "sources": sources,
        "used_discovery": used_discovery,
        "skipped": skipped,
        "reason": reason,
        "target": want,
    }
