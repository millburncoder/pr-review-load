from __future__ import annotations

from pr_review_load.detect import detect_agent
from pr_review_load.metrics import cohort_summary, pr_record, repo_summary
from pr_review_load.rules import load_rules
from pr_review_load.test_touch import is_test_path, touches_test_file


RULES = load_rules()


def test_common_test_paths_are_detected():
    assert is_test_path("src/test/java/AppTest.java") is True
    assert is_test_path("pkg/foo/bar_test.go") is True
    assert is_test_path("Lib/test/test_os.py") is True
    assert is_test_path("src/app.spec.ts") is True
    assert is_test_path("__tests__/button.test.js") is True
    assert is_test_path("src/wallet.cpp") is False
    assert is_test_path("docs/testing.md") is False


def test_missing_file_list_is_unknown_not_false():
    assert touches_test_file({"pull": {"number": 1}}) is None
    assert touches_test_file({"files": [{"path": "src/main.py"}]}) is False
    assert touches_test_file({"files": ["tests/test_main.py"]}) is True


def _record(number: int, agent: bool, touches: bool | None) -> dict:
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
        "head": {"ref": "claude/fix" if agent else "fix"},
        "body": "Generated with Claude Code" if agent else "",
    }
    detection = detect_agent(pull, RULES)
    record = pr_record("example/demo", pull, [], [], detection, RULES)
    record["touches_test_file"] = touches
    record["files_truncated"] = False
    return record


def test_cohort_test_touch_share_skips_unknown_rows():
    rows = [
        _record(1, True, True),
        _record(2, True, False),
        _record(3, True, None),
    ]
    summary = cohort_summary(rows)
    assert summary["test_touch_available"] is True
    assert summary["test_touch_known_prs"] == 2
    assert summary["test_touch_count"] == 1
    assert summary["test_touch_pct"] == 50.0


def test_repo_summary_marks_test_touch_unavailable_without_files():
    rows = [_record(1, False, None), _record(2, True, None)]
    summary = repo_summary("example/demo", rows, {})
    assert summary["all"]["test_touch_available"] is False
    assert summary["all"]["test_touch_pct"] is None
    assert summary["agent_marked"]["test_touch_pct"] is None
