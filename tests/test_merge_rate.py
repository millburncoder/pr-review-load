from pr_review_load.merge_rate import (
    closed_unmerged_record,
    is_spam_pr,
    merge_rate_summary,
)
from pr_review_load.rules import load_rules


RULES = load_rules()


def test_spam_label_and_missing_author_are_spam():
    assert is_spam_pr({"title": "fix", "user": {"login": "alice"}, "labels": ["spam"]}) is True
    assert is_spam_pr({"title": "fix", "user": {}, "labels": []}) is True
    assert is_spam_pr({"title": "fix wallet", "user": {"login": "alice"}, "labels": []}) is False


def test_dependabot_unmerged_pr_is_excluded_as_bot():
    bundle = {
        "pull": {
            "number": 9,
            "title": "Bump lodash",
            "body": "",
            "user": {"login": "dependabot[bot]", "type": "Bot"},
            "head": {"ref": "dependabot/npm_and_yarn/lodash"},
            "labels": [],
            "closed_at": "2026-12-02T00:00:00Z",
        },
        "commits": [],
    }
    record = closed_unmerged_record("example/demo", bundle, RULES)
    assert record["excluded"] is True
    assert record["in_merge_rate"] is False


def test_merge_rate_uses_settled_in_scope_prs_only():
    merged = [
        {
            "repo": "example/demo",
            "number": 1,
            "agent_marked": True,
            "excluded": False,
            "in_main_metrics": True,
        },
        {
            "repo": "example/demo",
            "number": 2,
            "agent_marked": False,
            "excluded": False,
            "in_main_metrics": True,
        },
        {
            "repo": "example/demo",
            "number": 3,
            "agent_marked": False,
            "excluded": True,
            "in_main_metrics": False,
        },
    ]
    unmerged = [
        {
            "agent_marked": True,
            "excluded": False,
            "in_merge_rate": True,
            "exclusion_reasons": [],
        },
        {
            "agent_marked": False,
            "excluded": True,
            "in_merge_rate": False,
            "exclusion_reasons": ["spam"],
        },
    ]
    summary = merge_rate_summary(merged, unmerged)
    assert summary["available"] is True
    assert summary["agent_marked"]["settled_prs"] == 2
    assert summary["agent_marked"]["merged_prs"] == 1
    assert summary["agent_marked"]["merge_rate_pct"] == 50.0
    assert summary["not_agent_marked"]["settled_prs"] == 1
    assert summary["not_agent_marked"]["merge_rate_pct"] == 100.0
    assert summary["all"]["settled_prs"] == 3
    assert summary["excluded_unmerged_spam"] == 1


def test_missing_unmerged_collection_marks_merge_rate_unavailable():
    summary = merge_rate_summary([], None)
    assert summary["available"] is False
    assert summary["all"] is None
