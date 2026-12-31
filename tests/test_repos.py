from pr_review_load.repos import (
    DEFAULT_MIN_STARS,
    fetch_repo_metadata,
    filter_significant_repos,
    is_significant_repo,
    metadata_from_api_payload,
    metadata_from_snapshot,
    should_apply_significant_filter,
    significance_record,
)


class FakeClient:
    def __init__(self, payload):
        self.payload = payload
        self.calls = []

    def get(self, path, params=None):
        self.calls.append(path)
        return self.payload


def test_org_owned_repo_is_significant_even_with_few_stars():
    assert is_significant_repo(owner_type="Organization", stars=0, min_stars=10) is True


def test_personal_repo_needs_star_floor():
    assert is_significant_repo(owner_type="User", stars=9, min_stars=10) is False
    assert is_significant_repo(owner_type="User", stars=10, min_stars=10) is True


def test_star_floor_is_configurable():
    assert is_significant_repo(owner_type="User", stars=12, min_stars=25) is False
    assert is_significant_repo(owner_type="User", stars=25, min_stars=25) is True


def test_filter_applies_only_to_multi_repo_runs():
    assert should_apply_significant_filter(1, True) is False
    assert should_apply_significant_filter(5, True) is True
    assert should_apply_significant_filter(5, False) is False


def test_multi_repo_filter_drops_insignificant_personal_repos():
    metadata = {
        "acme/tool": significance_record(
            "acme/tool", owner_type="Organization", stars=1, min_stars=10, source="fixture"
        ),
        "alice/popular": significance_record(
            "alice/popular", owner_type="User", stars=40, min_stars=10, source="fixture"
        ),
        "bob/scratch": significance_record(
            "bob/scratch", owner_type="User", stars=2, min_stars=10, source="fixture"
        ),
    }
    kept, skipped = filter_significant_repos(
        ["acme/tool", "alice/popular", "bob/scratch"],
        metadata,
        enabled=True,
        min_stars=10,
    )
    assert kept == ["acme/tool", "alice/popular"]
    assert [row["repo"] for row in skipped] == ["bob/scratch"]


def test_missing_metadata_is_kept_rather_than_dropped():
    kept, skipped = filter_significant_repos(
        ["acme/tool", "unknown/repo"],
        {
            "acme/tool": significance_record(
                "acme/tool", owner_type="Organization", stars=3, min_stars=10, source="fixture"
            )
        },
        enabled=True,
    )
    assert kept == ["acme/tool", "unknown/repo"]
    assert skipped == []


def test_unknown_significance_is_kept_rather_than_dropped():
    kept, skipped = filter_significant_repos(
        ["acme/tool", "legacy/snapshot"],
        {
            "acme/tool": significance_record(
                "acme/tool", owner_type="Organization", stars=3, min_stars=10, source="fixture"
            ),
            "legacy/snapshot": {
                "repo": "legacy/snapshot",
                "significant": None,
                "source": "unknown",
            },
        },
        enabled=True,
    )
    assert kept == ["acme/tool", "legacy/snapshot"]
    assert skipped == []


def test_snapshot_metadata_round_trip():
    window = {"repository": {"owner_type": "User", "stars": 4}}
    meta = metadata_from_snapshot("bob/scratch", window, DEFAULT_MIN_STARS)
    assert meta is not None
    assert meta["significant"] is False
    assert metadata_from_snapshot("bob/scratch", {}, DEFAULT_MIN_STARS) is None


def test_fetch_repo_metadata_reads_public_api_shape():
    client = FakeClient(
        {
            "full_name": "bitcoin/bitcoin",
            "stargazers_count": 90000,
            "owner": {"login": "bitcoin", "type": "Organization"},
        }
    )
    meta = fetch_repo_metadata(client, "bitcoin/bitcoin")
    assert client.calls == ["/repos/bitcoin/bitcoin"]
    assert meta["significant"] is True
    assert "org_owned" in meta["reasons"]
    payload_meta = metadata_from_api_payload(
        "alice/demo",
        {"stargazers_count": 3, "owner": {"type": "User"}},
        10,
    )
    assert payload_meta["significant"] is False
