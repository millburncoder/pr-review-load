from __future__ import annotations

from datetime import date
from pathlib import Path

from pr_review_load.weekly_pick import (
    is_public_repo,
    load_config,
    parse_queue,
    parse_scanned,
    pick_weekly_repos,
)

ROOT = Path(__file__).resolve().parents[1]
CONFIG = load_config(ROOT / "config" / "weekly-scan.json")
DAY = date(2027, 1, 3)


class FakeGitHub:
    def __init__(self, repos: dict, search_repos=None, merged=None) -> None:
        self.repos = repos
        self.search_repos = search_repos or []
        self.merged = merged or {}
        self.calls = []

    def __call__(self, path, params=None):
        params = params or {}
        self.calls.append((path, params))
        if path.startswith("/repos/"):
            key = path[len("/repos/") :]
            if key not in self.repos:
                raise RuntimeError("missing repo")
            return self.repos[key]
        if path == "/search/repositories":
            page = int(params.get("page") or 1)
            if page > 1:
                return {"items": []}
            return {"items": list(self.search_repos)}
        if path == "/search/issues":
            query = params.get("q") or ""
            for repo, count in self.merged.items():
                if f"repo:{repo} " in query or query.startswith(f"repo:{repo} "):
                    return {"total_count": count}
            return {"total_count": 0}
        raise AssertionError(f"unexpected GET {path}")


def _org(name: str, **extra):
    payload = {
        "full_name": name,
        "private": False,
        "visibility": "public",
        "fork": False,
        "archived": False,
        "stargazers_count": 5000,
        "pushed_at": "2026-12-20T00:00:00Z",
        "owner": {"type": "Organization", "login": name.split("/", 1)[0]},
    }
    payload.update(extra)
    return payload


def test_queue_parser_skips_comments_and_blanks(tmp_path: Path):
    path = tmp_path / "queue.txt"
    path.write_text("# header\n\nrust-lang/rust  # lang\nnodejs/node\n", encoding="utf-8")
    assert parse_queue(path) == ["rust-lang/rust", "nodejs/node"]


def test_scanned_parser_reads_history_rows():
    text = "# repo,week,outcome\nrust-lang/rust,2026-W53,ok\nnodejs/node,2026-W53,failed\n"
    assert parse_scanned(text) == {"rust-lang/rust", "nodejs/node"}


def test_public_check_fails_closed():
    assert is_public_repo(None) is False
    assert is_public_repo({}) is False
    assert is_public_repo({"private": True, "visibility": "public"}) is False
    assert is_public_repo({"private": False, "visibility": "private"}) is False
    assert is_public_repo({"visibility": "public"}) is True
    assert is_public_repo({"private": False}) is True


def test_picker_is_deterministic_for_the_same_inputs():
    queue = ["rust-lang/rust", "nodejs/node", "django/django", "vuejs/core", "helm/helm", "redis/redis"]
    repos = {name: _org(name) for name in queue}
    getter = FakeGitHub(repos)
    kwargs = dict(
        day=DAY,
        getter=getter,
        queue=queue,
        scanned=[],
        published=CONFIG["published_repos"],
        config=CONFIG,
    )
    first = pick_weekly_repos(**kwargs)
    second = pick_weekly_repos(**kwargs)
    assert first["repos"] == second["repos"] == queue[:5]
    assert first["week"] == "2026-W53"


def test_picker_skips_scanned_published_and_non_public():
    queue = [
        "bitcoin/bitcoin",
        "rust-lang/rust",
        "secret/repo",
        "nodejs/node",
        "django/django",
        "vuejs/core",
        "helm/helm",
    ]
    repos = {
        "bitcoin/bitcoin": _org("bitcoin/bitcoin"),
        "rust-lang/rust": _org("rust-lang/rust"),
        "secret/repo": _org("secret/repo", private=True, visibility="private"),
        "nodejs/node": _org("nodejs/node"),
        "django/django": _org("django/django"),
        "vuejs/core": _org("vuejs/core"),
        "helm/helm": _org("helm/helm"),
    }
    result = pick_weekly_repos(
        day=DAY,
        getter=FakeGitHub(repos),
        queue=queue,
        scanned=["rust-lang/rust"],
        published=CONFIG["published_repos"],
        config=CONFIG,
    )
    assert result["repos"] == ["nodejs/node", "django/django", "vuejs/core", "helm/helm"]
    assert result["reason"]
    reasons = {row["repo"]: row["reason"] for row in result["skipped"]}
    assert reasons["bitcoin/bitcoin"] == "already scanned or published"
    assert reasons["rust-lang/rust"] == "already scanned or published"
    assert reasons["secret/repo"] == "not public or visibility unknown"


def test_discovery_filters_mocked_search_results():
    queue = ["rust-lang/rust"]
    search_items = [
        _org("forked/repo", fork=True),
        _org("user/repo", owner={"type": "User", "login": "user"}),
        _org("old/repo", pushed_at="2026-01-01T00:00:00Z"),
        _org("tiny/repo", stargazers_count=10),
        _org("quiet/repo"),
        _org("busy/one"),
        _org("busy/two"),
        _org("busy/three"),
        _org("busy/four"),
        {"full_name": "hidden/repo", "private": True, "owner": {"type": "Organization"}},
    ]
    repos = {"rust-lang/rust": _org("rust-lang/rust")}
    merged = {
        "quiet/repo": 12,
        "busy/one": 150,
        "busy/two": 180,
        "busy/three": 220,
        "busy/four": 400,
        "old/repo": 500,
        "tiny/repo": 500,
        "forked/repo": 500,
        "user/repo": 500,
    }
    result = pick_weekly_repos(
        day=DAY,
        getter=FakeGitHub(repos, search_repos=search_items, merged=merged),
        queue=queue,
        scanned=[],
        published=CONFIG["published_repos"],
        config=CONFIG,
    )
    assert result["used_discovery"] is True
    assert result["repos"][0] == "rust-lang/rust"
    assert result["repos"][1:] == ["busy/four", "busy/one", "busy/three", "busy/two"]
    assert "quiet/repo" not in result["repos"]
    assert "forked/repo" not in result["repos"]
    assert "user/repo" not in result["repos"]
