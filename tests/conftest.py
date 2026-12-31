from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


class RecordedClient:
    """Serves recorded GitHub API payloads. Never touches the network."""

    def __init__(self, payload: dict[str, Any]) -> None:
        self.payload = payload

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        params = params or {}
        if path.endswith("/pulls") and "state" in params:
            page = int(params.get("page") or 1)
            if page > 1:
                return []
            return list(self.payload["list_closed"])
        parts = path.strip("/").split("/")
        # /repos/{owner}/{name}/pulls/{number}
        if len(parts) == 5 and parts[0] == "repos" and parts[3] == "pulls":
            return self.payload["pulls"][parts[4]]
        raise AssertionError(f"unexpected GET {path} {params}")

    def paginate(self, path: str, params: dict[str, Any] | None = None) -> list[Any]:
        parts = path.strip("/").split("/")
        number = parts[4]
        kind = parts[5]
        if parts[3] == "issues" and kind == "comments":
            return list((self.payload.get("issue_comments") or {}).get(number) or [])
        if kind == "reviews":
            return list(self.payload["reviews"][number])
        if kind == "comments":
            return list(self.payload["review_comments"][number])
        if kind == "commits":
            return list(self.payload["commits"][number])
        raise AssertionError(f"unexpected paginate {path}")


@pytest.fixture
def recorded_payload() -> dict[str, Any]:
    return json.loads((FIXTURES / "recorded_api.json").read_text(encoding="utf-8"))


@pytest.fixture
def recorded_client(recorded_payload: dict[str, Any]) -> RecordedClient:
    return RecordedClient(recorded_payload)
