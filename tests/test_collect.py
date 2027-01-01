from datetime import datetime, timedelta, timezone

from pr_review_load.collect import (
    PR_FIELDS,
    _batch_query,
    _slim_bundle,
    sample_spread,
    week_slices,
)
from pr_review_load.detect import extract_disclosure_answer


def test_week_slices_cover_window():
    since = datetime(2026, 10, 1, tzinfo=timezone.utc)
    until = datetime(2026, 12, 30, tzinfo=timezone.utc)
    slices = week_slices(since, until)
    assert slices[0][0] == since
    assert slices[-1][1] == until
    for start, end in slices:
        assert end > start
        assert end - start <= timedelta(days=7)


def test_sample_spread_is_reproducible_and_covers_window():
    since = datetime(2026, 10, 1, tzinfo=timezone.utc)
    until = since + timedelta(days=90)
    items = []
    for i in range(90):
        merged = since + timedelta(days=i, hours=3)
        items.append({"number": i + 1, "merged_at": merged.isoformat()})
    first = sample_spread(items, 18, seed=7, since=since, until=until)
    second = sample_spread(items, 18, seed=7, since=since, until=until)
    other = sample_spread(items, 18, seed=8, since=since, until=until)
    assert [row["number"] for row in first] == [row["number"] for row in second]
    assert [row["number"] for row in first] != [row["number"] for row in other]
    assert len(first) == 18
    days = [datetime.fromisoformat(row["merged_at"]).timetuple().tm_yday for row in first]
    assert min(days) < 280
    assert max(days) > 330


def test_graphql_fields_request_review_and_comment_timestamps():
    assert "submittedAt" in PR_FIELDS
    assert "createdAt" in PR_FIELDS
    query = _batch_query([1])
    assert "submittedAt" in query
    assert "createdAt" in query
    assert "author { login __typename }" in query


def test_slim_bundle_keeps_timestamps_authors_and_disclosure_answer():
    body = (
        "#### AI usage disclosure:\n"
        "<!-- Mention YES or NO. If yes, briefly describe how AI was used. -->\n"
        "YUP\n"
    )
    bundle = _slim_bundle(
        {
            "number": 12,
            "title": "example",
            "url": "https://example.test/12",
            "body": body,
            "createdAt": "2026-10-02T00:00:00Z",
            "mergedAt": "2026-10-03T00:00:00Z",
            "closedAt": "2026-10-03T00:00:00Z",
            "additions": 1,
            "deletions": 0,
            "headRefName": "topic",
            "author": {"login": "alice", "__typename": "User"},
            "mergedBy": {"login": "bob", "__typename": "User"},
            "labels": {"nodes": []},
            "reviews": {
                "totalCount": 1,
                "nodes": [
                    {
                        "state": "APPROVED",
                        "body": "",
                        "submittedAt": "2026-10-02T12:00:00Z",
                        "author": {"login": "carol", "__typename": "User"},
                    }
                ],
            },
            "comments": {
                "totalCount": 1,
                "nodes": [
                    {
                        "body": "/lgtm",
                        "createdAt": "2026-10-02T13:00:00Z",
                        "author": {"login": "dave", "__typename": "User"},
                    }
                ],
            },
            "reviewThreads": {
                "totalCount": 1,
                "nodes": [
                    {
                        "comments": {
                            "totalCount": 1,
                            "nodes": [
                                {
                                    "body": "nit",
                                    "createdAt": "2026-10-02T14:00:00Z",
                                    "author": {"login": "erin", "__typename": "User"},
                                }
                            ],
                        }
                    }
                ],
            },
            "commits": {"totalCount": 0, "nodes": []},
            "files": {"totalCount": 0, "nodes": []},
        }
    )
    assert bundle["pull"]["user"]["login"] == "alice"
    assert bundle["pull"]["disclosure_answer"] == "YUP"
    assert bundle["reviews"][0]["submitted_at"] == "2026-10-02T12:00:00Z"
    assert bundle["reviews"][0]["user"]["login"] == "carol"
    assert bundle["issue_comments"][0]["created_at"] == "2026-10-02T13:00:00Z"
    assert bundle["issue_comments"][0]["user"]["login"] == "dave"
    assert bundle["review_comments"][0]["created_at"] == "2026-10-02T14:00:00Z"
    assert bundle["review_comments"][0]["user"]["login"] == "erin"


def test_extract_disclosure_answer_blank_and_missing():
    assert extract_disclosure_answer("no heading here") is None
    blank = extract_disclosure_answer(
        "#### AI usage disclosure:\n"
        "<!-- Mention YES or NO. If yes, briefly describe how AI was used. -->\n"
    )
    assert blank == ""
    assert extract_disclosure_answer("#### AI usage disclosure:\nYES\n") == "YES"
