from pr_review_load.robustness import comparison_report, disclosure_prompt_report, gap_report


def _row(author, marked, reviewed, **extra):
    return {
        "author": author,
        "agent_marked": marked,
        "has_human_review": reviewed,
        "has_any_human_review": reviewed,
        "has_human_approval": reviewed,
        "human_review_count": int(reviewed),
        "hours_to_merge": 1.0,
        "review_comments_per_100_lines": None,
        "size_bucket": "s",
        "created_at": "2026-10-01T00:00:00Z",
        "in_main_metrics": True,
        **extra,
    }


def _one_author_drives_the_gap():
    rows = [_row("solo", True, False) for _ in range(30)]
    for i in range(20):
        rows += [_row(f"m{i}", True, True), _row(f"o{i}", False, i % 4 != 0)]
    return rows


def test_gap_reverses_without_the_top_marked_author():
    report = gap_report(_one_author_drives_the_gap(), "has_human_review")
    assert report["gap_points"] == -35.0
    assert report["without_top_marked_author"]["gap_points"] == 25.0
    assert report["leave_one_author_out"]["sign_changes"] == 1
    low, high = report["gap_interval_95"]
    assert low < 0 < high


def test_results_do_not_depend_on_author_names_or_row_order():
    rows = _one_author_drives_the_gap()
    renamed = [{**r, "author": f"zz-{r['author'][::-1]}"} for r in reversed(rows)]
    assert gap_report(rows, "has_human_review") == gap_report(renamed, "has_human_review")


def test_within_author_gap_uses_only_authors_with_both():
    rows = [_row("both", True, False), _row("both", False, True), _row("x", True, True)]
    within = gap_report(rows, "has_human_review")["within_author"]
    assert within == {"authors_with_both": 1, "weighted_gap_points": -100.0}


def test_small_or_empty_groups_are_not_comparable():
    rows = [_row("a", True, True)] + [_row(f"o{i}", False, True) for i in range(30)]
    assert comparison_report(rows)["comparable"] is False
    assert comparison_report(rows[1:])["comparable"] is False
    assert comparison_report(rows[1:])["gaps"]["any_human_review"] is None


def test_cohort_is_limited_to_prs_opened_after_the_prompt():
    since = "2026-10-15T00:00:00Z"
    rows = [
        _row("a", True, True, disclosure_answer="yes", created_at="2026-10-16T00:00:00Z"),
        _row("b", False, True, disclosure_answer="no", created_at="2026-10-16T00:00:00Z"),
        _row("c", False, True, disclosure_answer="absent"),
    ]
    closed = [
        {"agent_marked": False, "in_merge_rate": True, "disclosure_answer": "no", "created_at": since},
        {"agent_marked": False, "in_merge_rate": True, "disclosure_answer": "absent", "created_at": "2026-01-01T00:00:00Z"},
    ]
    assert comparison_report(rows, since)["other"]["prs"] == 1
    report = disclosure_prompt_report(rows, closed, since)
    assert report["merged_opened_before"] == 1
    assert report["answered_yes"]["merge_rate_pct"] == 100.0
    assert report["answered_no"]["merge_rate_pct"] == 50.0
    assert report["unknown"]["settled_prs"] == 0
    assert disclosure_prompt_report(rows, closed, None) is None
