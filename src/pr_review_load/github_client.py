"""GitHub REST and GraphQL client with optional token, disk cache, and rate-limit waits."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import requests

API = "https://api.github.com"
GRAPHQL = "https://api.github.com/graphql"
USER_AGENT = "pr-review-load/0.2 (public GitHub data; https://github.com/millburncoder/pr-review-load)"


class GitHubError(RuntimeError):
    pass


def resolve_token(explicit: str | None = None) -> str | None:
    """Return a GitHub token from the argument, environment, or a logged-in gh CLI."""
    if explicit:
        return explicit
    env_token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if env_token:
        return env_token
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


class GitHubClient:
    shared_usage = {
        "rest_requests": 0,
        "search_requests": 0,
        "graphql_requests": 0,
        "graphql_points": 0,
    }

    @classmethod
    def reset_shared_usage(cls) -> None:
        for key in cls.shared_usage:
            cls.shared_usage[key] = 0

    @classmethod
    def shared_usage_snapshot(cls) -> dict[str, int]:
        return dict(cls.shared_usage)

    def __init__(
        self,
        token: str | None = None,
        cache_dir: str | Path | None = None,
        session: requests.Session | None = None,
        sleep: bool = True,
    ) -> None:
        self.token = resolve_token(token)
        self.cache_dir = Path(cache_dir) if cache_dir else None
        if self.cache_dir:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.session = session or requests.Session()
        self.sleep = sleep
        self.rest_requests = 0
        self.graphql_requests = 0
        self.search_requests = 0
        self.graphql_points = 0
        self.last_rate_limit: dict[str, Any] = {}
        self.session.headers.update(
            {
                "Accept": "application/vnd.github+json",
                "User-Agent": USER_AGENT,
                "X-GitHub-Api-Version": "2022-11-28",
            }
        )
        if self.token:
            self.session.headers["Authorization"] = f"Bearer {self.token}"

    def _cache_path(self, key: str) -> Path | None:
        if not self.cache_dir:
            return None
        digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
        return self.cache_dir / f"{digest}.json"

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        url = path if path.startswith("http") else f"{API}{path}"
        if params:
            url = f"{url}?{urlencode(params, doseq=True)}"
        cache_path = None if path.rstrip("/").endswith("/rate_limit") else self._cache_path("GET " + url)
        if cache_path and cache_path.exists():
            return json.loads(cache_path.read_text(encoding="utf-8"))

        payload = self._request_json("GET", url)
        if cache_path:
            cache_path.write_text(json.dumps(payload), encoding="utf-8")
        return payload

    def graphql(self, query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
        body = {"query": query, "variables": variables or {}}
        cache_key = "POST " + GRAPHQL + " " + json.dumps(body, sort_keys=True)
        cache_path = self._cache_path(cache_key)
        if cache_path and cache_path.exists():
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
            if cached.get("errors"):
                raise GitHubError(f"GitHub GraphQL error: {cached['errors'][:2]}")
            return cached
        payload = self._request_json("POST", GRAPHQL, json_body=body)
        if payload.get("errors"):
            raise GitHubError(f"GitHub GraphQL error: {payload['errors'][:2]}")
        if cache_path:
            cache_path.write_text(json.dumps(payload), encoding="utf-8")
        return payload

    def _request_json(
        self,
        method: str,
        url: str,
        json_body: dict[str, Any] | None = None,
    ) -> Any:
        for attempt in range(8):
            response = self.session.request(method, url, json=json_body, timeout=90)
            self._record_usage(url, response)
            if response.status_code == 200:
                payload = response.json()
                remaining = response.headers.get("X-RateLimit-Remaining")
                if self.sleep and remaining is not None and remaining.isdigit():
                    if int(remaining) <= 1:
                        print(
                            f"GitHub rate limit nearly exhausted; waiting for reset ({url.split('?')[0]})",
                            file=__import__("sys").stderr,
                        )
                        self._wait_for_reset(response)
                self._record_graphql_cost(url, payload)
                self._maybe_wait_graphql(payload)
                return payload
            if response.status_code in {403, 429}:
                print(
                    f"GitHub API {response.status_code}; waiting out the rate limit",
                    file=__import__("sys").stderr,
                )
                self._wait_for_reset(response, fallback=2 ** attempt)
                continue
            if response.status_code >= 500:
                time.sleep(min(2 ** attempt, 30))
                continue
            raise GitHubError(
                f"GitHub API {response.status_code} for {url}: {response.text[:300]}"
            )
        raise GitHubError(f"GitHub API retries exhausted for {url}")

    def _record_usage(self, url: str, response: requests.Response) -> None:
        path = url.split("?", 1)[0]
        if path.rstrip("/").endswith("/graphql"):
            self.graphql_requests += 1
            self.shared_usage["graphql_requests"] += 1
        elif "/search/" in path:
            self.search_requests += 1
            self.shared_usage["search_requests"] += 1
        else:
            self.rest_requests += 1
            self.shared_usage["rest_requests"] += 1
        resource = response.headers.get("X-RateLimit-Resource")
        limit = response.headers.get("X-RateLimit-Limit")
        remaining = response.headers.get("X-RateLimit-Remaining")
        used = response.headers.get("X-RateLimit-Used")
        reset = response.headers.get("X-RateLimit-Reset")
        if resource:
            self.last_rate_limit[resource] = {
                "limit": int(limit) if limit and str(limit).isdigit() else None,
                "remaining": int(remaining) if remaining and str(remaining).isdigit() else None,
                "used": int(used) if used and str(used).isdigit() else None,
                "reset": int(reset) if reset and str(reset).isdigit() else None,
            }
        if path.rstrip("/").endswith("/graphql") and used and str(used).isdigit():
            previous = getattr(self, "_last_graphql_used", None)
            current = int(used)
            if previous is not None and current >= previous:
                delta = current - previous
                self.graphql_points += delta
                self.shared_usage["graphql_points"] += delta
            self._last_graphql_used = current

    def _record_graphql_cost(self, url: str, payload: Any) -> None:
        if not url.split("?", 1)[0].rstrip("/").endswith("/graphql"):
            return
        if not isinstance(payload, dict):
            return
        rate = ((payload.get("data") or {}).get("rateLimit")) or payload.get("rateLimit")
        if not isinstance(rate, dict):
            return
        cost = rate.get("cost")
        if isinstance(cost, int) and cost > 0 and self.graphql_points == 0:
            # Prefer the query cost when header deltas are unavailable.
            self.graphql_points += cost
            self.shared_usage["graphql_points"] += cost

    def usage_snapshot(self) -> dict[str, Any]:
        return {
            "rest_requests": self.rest_requests,
            "search_requests": self.search_requests,
            "graphql_requests": self.graphql_requests,
            "graphql_points": self.graphql_points,
            "rate_limit": dict(self.last_rate_limit),
        }

    def _maybe_wait_graphql(self, payload: Any) -> None:
        if not self.sleep or not isinstance(payload, dict):
            return
        rate = ((payload.get("data") or {}).get("rateLimit")) or payload.get("rateLimit")
        if not isinstance(rate, dict):
            return
        remaining = rate.get("remaining")
        reset_at = rate.get("resetAt")
        if isinstance(remaining, int) and remaining <= 5 and isinstance(reset_at, str):
            # resetAt is ISO-8601; fall back to a short wait if parsing fails.
            try:
                from datetime import datetime, timezone

                reset = datetime.fromisoformat(reset_at.replace("Z", "+00:00"))
                wait = max(1, int((reset - datetime.now(timezone.utc)).total_seconds()) + 1)
                print(
                    f"GraphQL rate limit low ({remaining} left); waiting {min(wait, 15 * 60)}s",
                    file=__import__("sys").stderr,
                )
                time.sleep(min(wait, 15 * 60))
            except ValueError:
                time.sleep(30)

    def _wait_for_reset(self, response: requests.Response, fallback: float = 30) -> None:
        if not self.sleep:
            return
        reset = response.headers.get("X-RateLimit-Reset")
        retry_after = response.headers.get("Retry-After")
        wait = fallback
        if retry_after and str(retry_after).isdigit():
            wait = max(wait, int(retry_after))
        elif reset and reset.isdigit():
            wait = max(1, int(reset) - int(time.time()) + 1)
        wait = min(wait, 15 * 60)
        time.sleep(wait)

    def paginate(self, path: str, params: dict[str, Any] | None = None) -> list[Any]:
        params = dict(params or {})
        params.setdefault("per_page", 100)
        page = 1
        items: list[Any] = []
        while True:
            params["page"] = page
            chunk = self.get(path, params)
            if not isinstance(chunk, list):
                raise GitHubError(f"expected a list from {path}")
            items.extend(chunk)
            if len(chunk) < int(params["per_page"]):
                break
            page += 1
        return items
