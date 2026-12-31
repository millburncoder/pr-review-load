import json
from pathlib import Path

from pr_review_load.charts import write_charts
from pr_review_load.cli import _write_pr_csv, _write_summary_csv, _write_summary_md, build_parser


def _cohort(**overrides):
    base = {
        "merged_prs": 1,
        "small_group": True,
        "human_review_pct": 0.0,
        "human_review_count": 0,
        "human_approval_pct": 0.0,
        "comment_review_signal_pct": 0.0,
        "comment_review_signal_count": 0,
        "median_human_reviews": 0.0,
        "median_hours_to_merge": 2.0,
        "bot_merged_pct": 0.0,
        "bot_merged_count": 0,
        "self_merged_pct": 100.0,
    }
    base.update(overrides)
    return base


def test_collect_parser_defaults_to_portfolio_snapshots():
    parser = build_parser()
    args = parser.parse_args(["collect"])
    assert args.command == "collect"
    assert args.days == 90
    assert args.snapshots == "snapshots"
    assert args.max_prs == 0
    assert args.skip_existing is False
    assert args.min_stars == 10
    assert args.significant_only is True


def test_analyze_parser_can_disable_significant_filter():
    parser = build_parser()
    args = parser.parse_args(["analyze", "--no-significant-filter", "--min-stars", "25"])
    assert args.significant_only is False
    assert args.min_stars == 25


def test_summary_writers(tmp_path: Path):
    summary = {
        "repo": "example/demo",
        "collected_prs": 3,
        "excluded_prs": 1,
        "excluded_backports": 1,
        "excluded_automation": 0,
        "merged_prs": 2,
        "small_group": True,
        "agent_marked_prs": 1,
        "agent_marked_pct": 50.0,
        "agent_marked": _cohort(),
        "not_agent_marked": _cohort(
            human_review_pct=100.0,
            human_review_count=1,
            human_approval_pct=100.0,
            comment_review_signal_pct=100.0,
            comment_review_signal_count=1,
            median_human_reviews=1.0,
            median_hours_to_merge=48.0,
            self_merged_pct=0.0,
        ),
        "all": {
            "human_review_pct": 50.0,
            "comment_review_signal_pct": 50.0,
            "bot_merged_pct": 0.0,
            "bot_merged_count": 0,
            "merged_prs": 2,
            "self_merged_pct": 50.0,
        },
    }
    records = [
        {
            "repo": "example/demo",
            "number": 101,
            "author": "alice",
            "merged_by": "erin",
            "merged_at": "2026-12-20T12:00:00Z",
            "hours_to_merge": 48.0,
            "changed_lines": 50,
            "size_bucket": "m",
            "excluded": False,
            "exclusion_kind": None,
            "in_main_metrics": True,
            "agent_marked": False,
            "agent_reasons": [],
            "triggering_user": None,
            "human_review_count": 1,
            "has_human_review": True,
            "has_human_approval": True,
            "has_comment_review_signal": True,
            "human_review_comments": 2,
            "review_comments_per_100_lines": 4.0,
            "bot_merged": False,
            "merge_kind": "other_human",
            "self_merged": False,
            "html_url": "https://github.com/example/demo/pull/101",
            "title": "Human change",
        }
    ]
    csv_path = tmp_path / "prs.csv"
    _write_pr_csv(csv_path, records)
    text = csv_path.read_text(encoding="utf-8")
    assert "alice" in text
    assert "example/demo" in text

    summary_csv = tmp_path / "summary.csv"
    _write_summary_csv(summary_csv, [summary])
    assert "50.0" in summary_csv.read_text(encoding="utf-8")

    md = tmp_path / "summary.md"
    _write_summary_md(
        md,
        [summary],
        {
            "run_at": "2026-12-29T00:00:00+00:00",
            "days": 90,
            "max_prs": None,
            "authenticated": False,
            "since": "2026-10-01T00:00:00+00:00",
            "until": "2026-12-30T00:00:00+00:00",
        },
        {
            "note": "Per-repo results are primary.",
            "agent_human_review": {
                "withheld": True,
                "withheld_reason": "Combined rate withheld.",
            },
            "other_human_review": {
                "withheld": False,
                "equal_weight_pct": 75.0,
                "capped_pooled_pct": 75.0,
                "combine_cap": 200,
            },
            "agent_marked_concentration": {"concentrated": False},
        },
    )
    body = md.read_text(encoding="utf-8")
    assert "example/demo" in body
    assert "small group" in body
    assert "withheld" in body
    assert "Per-repo results remain primary." in body
    assert "2026-10-01T00:00:00+00:00" in body
    assert "2026-12-30T00:00:00+00:00" in body
    assert "Minimum-count caveat" in body

    charts = write_charts([summary], tmp_path / "charts")
    assert all(path.exists() and path.stat().st_size > 0 for path in charts)

    payload = {"summary": summary, "pull_requests": records}
    (tmp_path / "demo.json").write_text(json.dumps(payload), encoding="utf-8")
