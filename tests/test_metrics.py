from datetime import datetime, timezone

from pr_review_load.analyze import analyze_repo
from pr_review_load.detect import classify_exclusion, detect_agent
from pr_review_load.metrics import cohort_summary, merge_classification, pr_record
from pr_review_load.rules import load_rules


RULES = load_rules()


def test_analyze_recorded_repo(recorded_client):
    now = datetime(2026, 12, 29, tzinfo=timezone.utc)
    records, summary = analyze_repo(
        recorded_client,
        "example/demo",
        RULES,
        days=90,
        max_prs=80,
        fetch_commits=True,
        now=now,
    )
    assert [r["number"] for r in records] == [101, 102]
    assert summary["merged_prs"] == 2
    assert summary["agent_marked_prs"] == 1
    assert summary["agent_marked_pct"] == 50.0

    human = next(r for r in records if r["number"] == 101)
    agent = next(r for r in records if r["number"] == 102)
    assert human["has_human_review"] is True
    assert human["has_human_approval"] is True
    assert human["human_review_count"] == 1
    assert human["self_merged"] is False
    assert human["hours_to_merge"] == 48.0
    assert human["review_comments_per_100_lines"] == 4.0
    assert human["has_comment_review_signal"] is True

    assert agent["agent_marked"] is True
    assert agent["has_human_review"] is False
    assert agent["self_merged"] is True
    assert agent["hours_to_merge"] == 2.0
    assert agent["has_comment_review_signal"] is False

    assert summary["not_agent_marked"]["human_review_pct"] == 100.0
    assert summary["agent_marked"]["human_review_pct"] == 0.0
    assert summary["agent_marked"]["self_merged_pct"] == 100.0


def test_bot_review_does_not_count_as_human():
    pull = {
        "number": 1,
        "title": "x",
        "html_url": "https://example.test/1",
        "user": {"login": "alice", "type": "User"},
        "merged_by": {"login": "alice", "type": "User"},
        "created_at": "2026-12-01T00:00:00Z",
        "merged_at": "2026-12-01T01:00:00Z",
        "additions": 1,
        "deletions": 0,
        "head": {"ref": "x"},
        "body": "",
    }
    reviews = [
        {"state": "COMMENTED", "submitted_at": "2026-12-01T00:30:00Z", "user": {"login": "copilot-pull-request-reviewer[bot]", "type": "Bot"}}
    ]
    detection = detect_agent(pull, RULES)
    record = pr_record("example/demo", pull, reviews, [], detection, RULES)
    assert record["has_human_review"] is False
    assert record["self_merged"] is True


def test_empty_cohort_summary():
    summary = cohort_summary([])
    assert summary["merged_prs"] == 0
    assert summary["human_review_pct"] is None
    assert summary["self_merged_pct"] is None


def test_bot_merge_makes_self_merge_inapplicable():
    pull = {
        "number": 9,
        "title": "kube change",
        "html_url": "https://example.test/9",
        "user": {"login": "alice", "type": "User"},
        "merged_by": {"login": "kubernetes-prow", "type": "Bot", "__typename": "Bot"},
        "created_at": "2026-12-01T00:00:00Z",
        "merged_at": "2026-12-01T01:00:00Z",
        "additions": 4,
        "deletions": 0,
        "head": {"ref": "x"},
        "body": "",
    }
    detection = detect_agent(pull, RULES)
    info = merge_classification(pull, detection, RULES)
    assert info["bot_merged"] is True
    assert info["self_merged"] is None
    record = pr_record("example/demo", pull, [], [], detection, RULES)
    summary = cohort_summary([record])
    assert summary["bot_merged_pct"] == 100.0
    assert summary["self_merged_pct"] is None


def test_comment_review_signals_from_ack_and_inline():
    early = "2026-12-01T12:00:00Z"
    pull = {
        "number": 3,
        "title": "wallet fix",
        "html_url": "https://example.test/3",
        "user": {"login": "alice", "type": "User"},
        "merged_by": {"login": "erin", "type": "User"},
        "created_at": "2026-12-01T00:00:00Z",
        "merged_at": "2026-12-02T00:00:00Z",
        "additions": 10,
        "deletions": 0,
        "head": {"ref": "x"},
        "body": "",
    }
    detection = detect_agent(pull, RULES)
    record = pr_record(
        "example/demo",
        pull,
        [],
        [{"created_at": early, "user": {"login": "erin", "type": "User"}, "body": "nit"}],
        detection,
        RULES,
        issue_comments=[{"created_at": early, "user": {"login": "erin", "type": "User"}, "body": "ACK"}],
    )
    assert record["has_human_review"] is False
    assert record["has_comment_review_signal"] is True

    k8s = pr_record(
        "example/demo",
        pull,
        [],
        [],
        detection,
        RULES,
        issue_comments=[{"created_at": early, "user": {"login": "erin", "type": "User"}, "body": "/lgtm\n/approve"}],
    )
    assert k8s["has_comment_review_signal"] is True

    chatter = pr_record(
        "example/demo",
        pull,
        [],
        [],
        detection,
        RULES,
        issue_comments=[{"created_at": early, "user": {"login": "erin", "type": "User"}, "body": "thanks"}],
    )
    assert chatter["has_comment_review_signal"] is False


def test_backport_excluded_from_main_metrics():
    pull = {
        "number": 4,
        "title": "[3.14] gh-1: docs (GH-2)",
        "html_url": "https://example.test/4",
        "user": {"login": "miss-islington", "type": "User"},
        "merged_by": {"login": "maintainer", "type": "User"},
        "created_at": "2026-12-01T00:00:00Z",
        "merged_at": "2026-12-01T01:00:00Z",
        "additions": 4,
        "deletions": 0,
        "head": {"ref": "backport"},
        "body": "Co-authored-by: Claude <noreply@anthropic.com>",
    }
    detection = detect_agent(pull, RULES)
    exclusion = classify_exclusion(pull, RULES)
    record = pr_record(
        "python/cpython",
        pull,
        [],
        [],
        detection,
        RULES,
        exclusion=exclusion,
    )
    assert record["excluded"] is True
    assert record["in_main_metrics"] is False
    from pr_review_load.metrics import repo_summary

    summary = repo_summary("python/cpython", [record], {})
    assert summary["collected_prs"] == 1
    assert summary["excluded_backports"] == 1
    assert summary["merged_prs"] == 0
    assert summary["agent_marked_prs"] == 0


def _merged_pull():
    return {
        "number": 5,
        "title": "fix",
        "user": {"login": "alice", "type": "User"},
        "merged_by": {"login": "alice", "type": "User"},
        "created_at": "2026-12-01T00:00:00Z",
        "merged_at": "2026-12-02T00:00:00Z",
        "additions": 10,
        "deletions": 0,
        "head": {"ref": "x"},
        "body": "",
    }


def test_reviews_after_the_merge_do_not_count():
    pull = _merged_pull()
    erin = {"login": "erin", "type": "User"}
    late = "2026-12-02T00:00:01Z"
    record = pr_record(
        "example/demo",
        pull,
        [{"state": "APPROVED", "submitted_at": late, "user": erin}],
        [{"created_at": late, "body": "nit", "user": erin}],
        detect_agent(pull, RULES),
        RULES,
        issue_comments=[{"created_at": late, "body": "LGTM", "user": erin}],
    )
    assert record["has_human_review"] is False
    assert record["has_human_approval"] is False
    assert record["has_any_human_review"] is False
    assert record["human_review_comments"] == 0
    assert record["formal_review_only_after_merge"] is True
    assert record["review_timing_checked"] is True


def test_comment_only_review_counts_as_any_review():
    pull = _merged_pull()
    record = pr_record(
        "example/demo",
        pull,
        [],
        [],
        detect_agent(pull, RULES),
        RULES,
        issue_comments=[
            {
                "created_at": "2026-12-01T12:00:00Z",
                "body": "/lgtm",
                "user": {"login": "erin", "type": "User"},
            }
        ],
    )
    assert record["has_human_review"] is False
    assert record["has_any_human_review"] is True


def test_reviews_without_timestamps_do_not_count_and_are_flagged():
    pull = _merged_pull()
    record = pr_record(
        "example/demo",
        pull,
        [{"state": "APPROVED", "user": {"login": "erin", "type": "User"}}],
        [],
        detect_agent(pull, RULES),
        RULES,
    )
    assert record["has_human_review"] is False
    assert record["has_any_human_review"] is False
    assert record["formal_review_only_after_merge"] is False
    assert record["review_timing_checked"] is False
