from pr_review_load.agents import agent_breakdown, assign_agent, classify_reason


def test_reliability_order_prefers_bot_over_disclosure():
    assigned = assign_agent(["body:ai_disclosure", "author:copilot", "branch:copilot/"])
    assert assigned["agent"] == "Copilot"
    assert assigned["signal_reliability"] == "exact_bot_or_app"


def test_branch_prefix_beats_body_marker():
    assigned = assign_agent(["body:generated with claude code", "branch:cursor/"])
    assert assigned["agent"] == "Cursor"
    assert assigned["signal_reliability"] == "branch_prefix"


def test_disclosure_only_is_unspecified():
    assigned = assign_agent(["body:ai_disclosure"])
    assert assigned["agent"] == "other/unspecified AI disclosure"
    assert assigned["signal_reliability"] == "self_reported_disclosure"
    assert classify_reason("commit:co-authored-by: claude") == (
        "Claude Code",
        "commit_trailer",
    )


def test_breakdown_counts_reliability_and_small_groups():
    records = [
        {
            "in_main_metrics": True,
            "excluded": False,
            "agent_marked": True,
            "agent_reasons": ["author:devin-ai-integration"],
            "has_human_review": False,
            "has_any_human_review": False,
            "has_human_approval": False,
            "has_comment_review_signal": False,
            "human_review_count": 0,
            "hours_to_merge": 1.0,
            "bot_merged": False,
            "merge_kind": "author",
            "self_merged": True,
            "review_comments_per_100_lines": None,
            "size_bucket": "xs",
            "touches_test_file": None,
            "files_truncated": False,
        },
        {
            "in_main_metrics": True,
            "excluded": False,
            "agent_marked": True,
            "agent_reasons": ["body:ai_disclosure"],
            "has_human_review": True,
            "has_any_human_review": True,
            "has_human_approval": True,
            "has_comment_review_signal": True,
            "human_review_count": 1,
            "hours_to_merge": 12.0,
            "bot_merged": True,
            "merge_kind": "bot",
            "self_merged": None,
            "review_comments_per_100_lines": None,
            "size_bucket": "s",
            "touches_test_file": None,
            "files_truncated": False,
        },
    ]
    breakdown = agent_breakdown(records)
    assert breakdown["agents"]["Devin"]["merged_prs"] == 1
    assert breakdown["agents"]["Devin"]["signal_reliability"]["exact_bot_or_app"] == 1
    disclosure = breakdown["agents"]["other/unspecified AI disclosure"]
    assert disclosure["merged_prs"] == 1
    assert disclosure["signal_reliability"]["self_reported_disclosure"] == 1
    assert disclosure["small_group"] is True
    assert "disclosure-only" in breakdown["disclosure_note"]
