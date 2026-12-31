from pr_review_load.detect import detect_agent
from pr_review_load.metrics import cohort_summary, pr_record
from pr_review_load.rules import load_rules


RULES = load_rules()


def _record(number: int, hours: float, reviewed: bool) -> dict:
    pull = {
        "number": number,
        "title": "change",
        "html_url": f"https://example.test/{number}",
        "user": {"login": "alice", "type": "User"},
        "merged_by": {"login": "erin", "type": "User"},
        "created_at": "2026-12-01T00:00:00Z",
        "merged_at": "2026-12-01T01:00:00Z",
        "additions": 4,
        "deletions": 0,
        "head": {"ref": "fix"},
        "body": "",
    }
    detection = detect_agent(pull, RULES)
    reviews = []
    if reviewed:
        reviews = [{"state": "APPROVED", "user": {"login": "erin", "type": "User"}}]
    record = pr_record("example/demo", pull, reviews, [], detection, RULES)
    record["hours_to_merge"] = hours
    record["has_human_review"] = reviewed
    return record


def test_median_hours_split_by_formal_human_review():
    rows = [
        _record(1, 10.0, True),
        _record(2, 30.0, True),
        _record(3, 2.0, False),
        _record(4, 4.0, False),
        _record(5, 6.0, False),
    ]
    summary = cohort_summary(rows)
    assert summary["median_hours_to_merge"] == 6.0
    assert summary["reviewed_prs"] == 2
    assert summary["unreviewed_prs"] == 3
    assert summary["median_hours_to_merge_reviewed"] == 20.0
    assert summary["median_hours_to_merge_unreviewed"] == 4.0
    assert summary["reviewed_hours_small_group"] is True
    assert summary["unreviewed_hours_small_group"] is True


def test_empty_review_split_has_no_median():
    summary = cohort_summary([_record(1, 5.0, False)])
    assert summary["median_hours_to_merge_reviewed"] is None
    assert summary["median_hours_to_merge_unreviewed"] == 5.0
