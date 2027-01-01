from __future__ import annotations

from pr_review_load.combine import (
    capped_weighted_rate,
    combine_summaries,
    concentration_report,
    equal_weight_mean,
    repo_is_single_author,
)


def _summary(
    repo: str,
    *,
    agent_n: int,
    agent_review_pct: float | None,
    other_n: int,
    other_review_pct: float | None,
    self_merged_pct: float | None,
    bot_merged_pct: float,
    merged_prs: int | None = None,
) -> dict:
    merged = merged_prs if merged_prs is not None else agent_n + other_n
    return {
        "repo": repo,
        "merged_prs": merged,
        "agent_marked": {
            "merged_prs": agent_n,
            "human_review_pct": agent_review_pct,
        },
        "not_agent_marked": {
            "merged_prs": other_n,
            "human_review_pct": other_review_pct,
        },
        "all": {
            "merged_prs": merged,
            "human_review_pct": 50.0,
            "self_merged_pct": self_merged_pct,
            "bot_merged_pct": bot_merged_pct,
        },
    }


def test_equal_weight_mean_ignores_volume():
    assert equal_weight_mean([0.0, 100.0]) == 50.0


def test_capped_weight_limits_a_large_repo():
    # Uncapped pool would be near 0 because the large repo dominates.
    uncapped = capped_weighted_rate([(0.0, 1000), (100.0, 10)], cap=0)
    capped = capped_weighted_rate([(0.0, 1000), (100.0, 10)], cap=10)
    assert uncapped is not None and uncapped < 5
    assert capped == 50.0


def test_single_author_share():
    records = [{"author": "alice", "in_main_metrics": True} for _ in range(9)]
    records.append({"author": "bob", "in_main_metrics": True})
    assert repo_is_single_author(records) is True
    mixed = [{"author": "alice", "in_main_metrics": True} for _ in range(5)]
    mixed += [{"author": "bob", "in_main_metrics": True} for _ in range(5)]
    assert repo_is_single_author(mixed) is False


def test_combined_agent_review_withheld_when_concentrated_in_self_merge_repo():
    summaries = [
        _summary(
            "org/self-merge",
            agent_n=90,
            agent_review_pct=0.0,
            other_n=0,
            other_review_pct=None,
            self_merged_pct=100.0,
            bot_merged_pct=0.0,
        ),
        _summary(
            "org/reviewed",
            agent_n=10,
            agent_review_pct=80.0,
            other_n=40,
            other_review_pct=75.0,
            self_merged_pct=10.0,
            bot_merged_pct=0.0,
        ),
    ]
    records = {
        "org/self-merge": [{"author": "solo", "in_main_metrics": True} for _ in range(90)],
        "org/reviewed": (
            [{"author": "a", "in_main_metrics": True} for _ in range(25)]
            + [{"author": "b", "in_main_metrics": True} for _ in range(25)]
        ),
    }
    concentration = concentration_report(summaries, records, cohort_key="agent_marked")
    assert concentration["concentrated"] is True
    assert concentration["flagged_repos"][0]["repo"] == "org/self-merge"
    combined = combine_summaries(summaries, records, cap=50)
    agent = combined["agent_human_review"]
    assert agent["withheld"] is True
    assert agent["equal_weight_pct"] is None
    assert agent["capped_pooled_pct"] is None
    # A withheld rate must not leak through the uncapped field either.
    assert agent["uncapped_pooled_pct"] is None
    # Per-repo rates stay available.
    assert agent["per_repo"][0]["rate_pct"] == 0.0
    assert agent["per_repo"][1]["rate_pct"] == 80.0
    # The other-marked cohort is not concentrated, so its combined rate is published.
    assert combined["other_human_review"]["withheld"] is False
    assert combined["other_human_review"]["equal_weight_pct"] == 75.0


def test_auto_merge_repo_can_flag_concentration():
    summaries = [
        _summary(
            "org/bot-merge",
            agent_n=80,
            agent_review_pct=60.0,
            other_n=20,
            other_review_pct=70.0,
            self_merged_pct=None,
            bot_merged_pct=100.0,
        ),
        _summary(
            "org/human-merge",
            agent_n=20,
            agent_review_pct=90.0,
            other_n=20,
            other_review_pct=90.0,
            self_merged_pct=5.0,
            bot_merged_pct=0.0,
        ),
    ]
    report = concentration_report(summaries, cohort_key="agent_marked")
    assert report["concentrated"] is True
    assert "auto_merge_heavy" in report["flagged_repos"][0]["reasons"]


def test_capped_pool_is_flagged_when_it_must_equal_the_mean():
    def pair(n):
        return [
            _summary(
                f"org/{i}",
                agent_n=0,
                agent_review_pct=None,
                other_n=n,
                other_review_pct=rate,
                self_merged_pct=5.0,
                bot_merged_pct=0.0,
            )
            for i, rate in enumerate((60.0, 90.0))
        ]

    assert combine_summaries(pair(200), cap=200)["other_human_review"]["capped_equals_equal_weight"]
    small = combine_summaries(pair(199), cap=200)["other_human_review"]
    assert small["capped_equals_equal_weight"] is False


def test_combined_rate_averages_exact_rates_not_rounded_ones():
    summaries = []
    for i, (count, n) in enumerate([(331, 372), (960, 1264), (263, 367), (204, 270)]):
        row = _summary(
            f"org/{i}",
            agent_n=0,
            agent_review_pct=None,
            other_n=n,
            other_review_pct=round(100 * count / n, 1),
            self_merged_pct=5.0,
            bot_merged_pct=0.0,
        )
        row["not_agent_marked"]["human_review_count"] = count
        summaries.append(row)
    # The rounded percentages average to 78.05, which rounds either way.
    assert combine_summaries(summaries)["other_human_review"]["equal_weight_pct"] == 78.0
