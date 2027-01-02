from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from pr_review_load.public_data import check_public_tree
from pr_review_load.slim import COLUMNS, write_slim
from pr_review_load.weekly_scan import (
    choose_sample_cap,
    copy_public_outputs,
    run_weekly_scan,
    week_readme,
)

DAY = date(2027, 1, 3)


class FakeClient:
    def __init__(self) -> None:
        self.rest_requests = 0
        self.search_requests = 0
        self.graphql_requests = 0
        self.graphql_points = 0
        self.last_rate_limit = {}

    def usage_snapshot(self):
        return {
            "rest_requests": self.rest_requests,
            "search_requests": self.search_requests,
            "graphql_requests": self.graphql_requests,
            "graphql_points": self.graphql_points,
            "rate_limit": {},
        }

    def get(self, path, params=None):
        params = params or {}
        if path == "/rate_limit":
            return {
                "resources": {
                    "core": {"limit": 5000, "remaining": 4900, "used": 100, "reset": 1},
                    "search": {"limit": 30, "remaining": 30, "used": 0, "reset": 1},
                    "graphql": {"limit": 5000, "remaining": 4900, "used": 100, "reset": 1},
                }
            }
        if path.startswith("/repos/"):
            return {
                "private": False,
                "visibility": "public",
                "fork": False,
                "archived": False,
                "owner": {"type": "Organization"},
            }
        if path == "/search/issues":
            return {"total_count": 8}
        raise AssertionError(path)


def _slim_row(**extra):
    row = {name: None for name in COLUMNS}
    row["exclusion_reasons"] = []
    row.update(extra)
    return row


def test_sample_cap_triggers_when_census_exceeds_budget():
    populations = {
        "a/one": {"merged": 800, "unmerged": 200},
        "b/two": {"merged": 800, "unmerged": 200},
        "c/three": {"merged": 800, "unmerged": 200},
        "d/four": {"merged": 800, "unmerged": 200},
        "e/five": {"merged": 800, "unmerged": 200},
    }
    rate = {"graphql": {"limit": 1000, "remaining": 1000}}
    sampling = {
        "batch_size": 8,
        "graphql_points_per_batch": 4,
        "pagination_fudge": 1.5,
        "budget_fraction": 0.8,
        "min_merged_sample": 20,
        "github_token_graphql_limit": 1000,
    }
    cap, sampled, reason = choose_sample_cap(populations, rate, sampling)
    assert sampled is True
    assert cap >= 20
    assert "sampled" in reason


def test_public_data_check_flags_names_and_text(tmp_path: Path):
    week = tmp_path / "week"
    week.mkdir()
    (week / "summary.json").write_text(json.dumps({"repos": [{"author": "alice"}]}), encoding="utf-8")
    (week / "notes.md").write_text("contact user@example.com\n", encoding="utf-8")
    problems = check_public_tree(week)
    assert any("forbidden key author" in item for item in problems)
    assert any("email address" in item for item in problems)


def test_public_data_check_accepts_slim_aggregates(tmp_path: Path):
    week = tmp_path / "week"
    week.mkdir()
    (week / "summary.json").write_text(json.dumps({"run": {"repos": ["o/r"]}, "repos": []}), encoding="utf-8")
    (week / "README.md").write_text("Groups smaller than 20 are small groups.\n", encoding="utf-8")
    write_slim(
        week / "prs.csv.gz",
        [_slim_row(repo="o/r", number=1, state="merged", author_cluster="a0001")],
    )
    assert check_public_tree(week) == []


def test_week_folder_layout_and_readme_caveats(tmp_path: Path):
    analyze = tmp_path / "analyze"
    analyze.mkdir()
    (analyze / "charts").mkdir()
    (analyze / "summary.md").write_text("summary\n", encoding="utf-8")
    (analyze / "summary.csv").write_text("repo\n", encoding="utf-8")
    (analyze / "summary.json").write_text(
        json.dumps({"run": {"from_snapshots": "/tmp/secret-snapshots"}}),
        encoding="utf-8",
    )
    (analyze / "charts" / "human_review_before_merge.png").write_bytes(b"png")
    (analyze / "o__r.json").write_text(json.dumps({"pull_requests": [{"author": "alice"}]}), encoding="utf-8")
    slim = tmp_path / "prs.csv.gz"
    write_slim(slim, [_slim_row(repo="o/r", number=1, state="merged")])
    week = tmp_path / "weekly" / "2026-W53"
    copy_public_outputs(analyze, slim, week)
    (week / "README.md").write_text(
        week_readme("2026-W53", "2026-10-05T00:00:00+00:00", "2027-01-03T00:00:00+00:00", False, "census"),
        encoding="utf-8",
    )
    (week / "run.json").write_text("{}\n", encoding="utf-8")
    names = {path.name for path in week.iterdir()}
    assert {"README.md", "summary.md", "summary.json", "summary.csv", "charts", "prs.csv.gz", "run.json"} <= names
    assert not (week / "o__r.json").exists()
    summary = json.loads((week / "summary.json").read_text(encoding="utf-8"))
    assert summary["run"]["from_snapshots"] == "snapshots"
    readme = (week / "README.md").read_text(encoding="utf-8")
    assert "minimums" in readme
    assert "Small groups" in readme
    assert "Clustered intervals" in readme
    assert "Descriptive, not causal" in readme


def test_runner_keeps_going_when_one_repo_fails(tmp_path: Path):
    collected = []

    def collect_fn(args):
        repo = args.repos[0]
        collected.append(repo)
        if repo == "bad/repo":
            raise RuntimeError("boom")
        Path(args.snapshots).mkdir(parents=True, exist_ok=True)
        (Path(args.snapshots) / f"{repo.replace('/', '__')}.json.gz").write_bytes(b"snapshot")
        return 0

    def analyze_fn(args):
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / "charts").mkdir()
        (out / "summary.md").write_text("ok\n", encoding="utf-8")
        (out / "summary.csv").write_text("repo\n", encoding="utf-8")
        (out / "summary.json").write_text(json.dumps({"run": {"repos": args.repos}, "repos": []}), encoding="utf-8")
        (out / "charts" / "human_review_before_merge.png").write_bytes(b"png")
        write_slim(args.slim_out, [_slim_row(repo=args.repos[0], number=1, state="merged")])
        return 0

    result = run_weekly_scan(
        day=DAY,
        repos=["good/repo", "bad/repo"],
        max_prs=8,
        out_root=tmp_path / "out",
        collect_fn=collect_fn,
        analyze_fn=analyze_fn,
        client=FakeClient(),
        check_public=True,
    )
    week_dir = Path(result["week_dir"])
    assert collected == ["good/repo", "bad/repo"]
    assert result["run"]["succeeded"] == ["good/repo"]
    assert result["run"]["failed"][0]["repo"] == "bad/repo"
    assert (week_dir / "summary.md").exists()
    assert (week_dir / "run.json").exists()
    assert check_public_tree(week_dir) == []
