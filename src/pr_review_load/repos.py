"""Significant-repository filter for multi-repo and search-based runs.

A repository is significant when it is owned by a GitHub organization, or when
it has at least ``min_stars`` stars (default 10). Solo personal repositories
below that star floor are dropped from multi-repo results so self-merge in
throwaway repos does not dominate a combined read.

Single-repository runs keep the named repository even when it would fail the
filter, because the caller asked for that repository specifically.
"""

from __future__ import annotations

from typing import Any, Protocol

from pr_review_load.analyze import parse_repo

DEFAULT_MIN_STARS = 10


class SupportsGet(Protocol):
    def get(self, path: str, params: dict[str, Any] | None = None) -> Any: ...


def owner_is_organization(owner_type: str | None) -> bool:
    return str(owner_type or "").strip().lower() == "organization"


def is_significant_repo(
    *,
    owner_type: str | None,
    stars: int | None,
    min_stars: int = DEFAULT_MIN_STARS,
) -> bool:
    if owner_is_organization(owner_type):
        return True
    if stars is None:
        return False
    return int(stars) >= int(min_stars)


def significance_record(
    repo: str,
    *,
    owner_type: str | None,
    stars: int | None,
    min_stars: int = DEFAULT_MIN_STARS,
    source: str,
) -> dict[str, Any]:
    significant = is_significant_repo(
        owner_type=owner_type, stars=stars, min_stars=min_stars
    )
    reasons: list[str] = []
    if owner_is_organization(owner_type):
        reasons.append("org_owned")
    if stars is not None and int(stars) >= int(min_stars):
        reasons.append(f"stars>={int(min_stars)}")
    return {
        "repo": repo,
        "owner_type": owner_type,
        "stars": None if stars is None else int(stars),
        "min_stars": int(min_stars),
        "significant": significant,
        "reasons": reasons,
        "source": source,
    }


def metadata_from_api_payload(repo: str, payload: dict[str, Any], min_stars: int) -> dict[str, Any]:
    owner = payload.get("owner") or {}
    stars = payload.get("stargazers_count")
    return significance_record(
        repo,
        owner_type=owner.get("type"),
        stars=None if stars is None else int(stars),
        min_stars=min_stars,
        source="github_api",
    )


def metadata_from_snapshot(repo: str, window: dict[str, Any], min_stars: int) -> dict[str, Any] | None:
    stored = window.get("repository") or window.get("repo_metadata")
    if not isinstance(stored, dict):
        return None
    owner_type = stored.get("owner_type") or stored.get("ownerType")
    stars = stored.get("stars")
    if stars is None:
        stars = stored.get("stargazers_count")
    if owner_type is None and stars is None:
        return None
    return significance_record(
        repo,
        owner_type=owner_type,
        stars=None if stars is None else int(stars),
        min_stars=min_stars,
        source="snapshot",
    )


def fetch_repo_metadata(client: SupportsGet, repo: str, min_stars: int = DEFAULT_MIN_STARS) -> dict[str, Any]:
    owner, name = parse_repo(repo)
    payload = client.get(f"/repos/{owner}/{name}")
    if not isinstance(payload, dict):
        raise RuntimeError(f"GitHub did not return repository metadata for {repo}")
    return metadata_from_api_payload(repo, payload, min_stars)


def should_apply_significant_filter(repo_count: int, enabled: bool) -> bool:
    """Apply the filter on multi-repo runs. A single named repo is kept."""
    return bool(enabled) and repo_count > 1


def filter_significant_repos(
    repos: list[str],
    metadata_by_repo: dict[str, dict[str, Any]],
    *,
    enabled: bool,
    min_stars: int = DEFAULT_MIN_STARS,
) -> tuple[list[str], list[dict[str, Any]]]:
    """Return kept repos and skipped metadata rows.

    Repositories whose metadata is missing stay in the run and are marked
    ``significant: unknown`` by the caller. Dropping them would silently
    shrink a snapshot-only analysis that predates stored metadata.
    """
    if not should_apply_significant_filter(len(repos), enabled):
        return list(repos), []
    kept: list[str] = []
    skipped: list[dict[str, Any]] = []
    for repo in repos:
        meta = metadata_by_repo.get(repo)
        if meta is None or meta.get("significant") is None:
            kept.append(repo)
            continue
        if meta.get("significant"):
            kept.append(repo)
        else:
            skipped.append(meta)
    return kept, skipped
