from datetime import datetime, timedelta, timezone

from pr_review_load.collect import PR_FIELDS, _slim_bundle, sample_spread, week_slices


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


def test_bundles_keep_review_and_comment_times():
    who = {"login": "erin", "__typename": "User"}
    node = {
        "number": 1,
        "reviews": {"nodes": [{"state": "APPROVED", "submittedAt": "T1", "author": who}]},
        "comments": {"nodes": [{"createdAt": "T2", "body": "ACK", "author": who}]},
        "reviewThreads": {
            "nodes": [{"comments": {"nodes": [{"createdAt": "T3", "body": "nit", "author": who}]}}]
        },
    }
    bundle = _slim_bundle(node)
    assert bundle["reviews"][0]["submitted_at"] == "T1"
    assert bundle["issue_comments"][0]["created_at"] == "T2"
    assert bundle["review_comments"][0]["created_at"] == "T3"
    assert PR_FIELDS.count("submittedAt") == 1
    assert PR_FIELDS.count("createdAt") == 3
