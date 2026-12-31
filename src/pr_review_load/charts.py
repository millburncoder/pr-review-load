"""Simple matplotlib charts for a multi-repo run."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

_SHORT_NAMES = {
    "bitcoin/bitcoin": "bitcoin",
    "modelcontextprotocol/servers": "mcp/servers",
    "python/cpython": "cpython",
    "kubernetes/kubernetes": "kubernetes",
    "cline/cline": "cline",
}


def _short(repo: str) -> str:
    return _SHORT_NAMES.get(repo, repo.split("/", 1)[-1])


def _format_window_label(window_label: str | None) -> str | None:
    if not window_label:
        return None
    # Shorten ISO timestamps like "2026-10-01T00:00:00+00:00 to 2026-12-30T00:00:00+00:00"
    parts = [p.strip() for p in window_label.split(" to ")]
    if len(parts) == 2 and "T00:00:00" in parts[0] and "T00:00:00" in parts[1]:
        return f"{parts[0][:10]} to {parts[1][:10]} UTC"
    return window_label


def write_charts(
    summaries: list[dict[str, Any]],
    out_dir: str | Path,
    window_label: str | None = None,
) -> list[Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = [
        _agent_share_chart(summaries, out / "agent_marked_share.png", window_label),
        _human_review_chart(summaries, out / "human_review_before_merge.png", window_label),
        _comment_signal_chart(summaries, out / "comment_review_signal.png", window_label),
    ]
    return paths


def _dated_title(title: str, window_label: str | None) -> tuple[str, str]:
    short_window = _format_window_label(window_label)
    if short_window:
        subtitle = f"Merged PRs, {short_window} (complete census)  |  * small group (n < 20)"
    else:
        subtitle = "* small group (n < 20)"
    return title, subtitle


def _labels(summaries: list[dict[str, Any]]) -> list[str]:
    labels = []
    for summary in summaries:
        n = summary.get("merged_prs") or 0
        flag = "*" if summary.get("small_group") else ""
        labels.append(f"{_short(summary['repo'])}\n(n={n}{flag})")
    return labels


def _agent_share_chart(
    summaries: list[dict[str, Any]],
    path: Path,
    window_label: str | None = None,
) -> Path:
    labels = _labels(summaries)
    values = [s.get("agent_marked_pct") or 0.0 for s in summaries]
    fig, ax = plt.subplots(figsize=(9.6, 5.4))
    ax.bar(labels, values, color="#3d5a80", width=0.58)
    ax.set_ylabel("Agent-marked merged PRs (%)")
    ax.set_ylim(0, 118)
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    title, subtitle = _dated_title(
        "Share of in-scope merged PRs with a public agent mark", window_label
    )
    ax.set_title(f"{title}\n{subtitle}", fontsize=11, pad=12)

    for i, summary in enumerate(summaries):
        value = summary.get("agent_marked_pct") or 0.0
        count = summary.get("agent_marked_prs") or 0
        denom = summary.get("merged_prs") or 0
        star = "*" if (summary.get("agent_marked") or {}).get("small_group") and count > 0 else ""
        ax.text(
            i,
            value + 2.0,
            f"{value:.1f}%{star}\n({count}/{denom})",
            ha="center",
            va="bottom",
            fontsize=8.5,
        )

    fig.tight_layout()
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return path


def _grouped_chart(
    summaries: list[dict[str, Any]],
    path: Path,
    metric: str,
    count_key: str,
    ylabel: str,
    title: str,
    window_label: str | None = None,
) -> Path:
    labels = _labels(summaries)
    agent_vals: list[float] = []
    other_vals: list[float] = []
    agent_meta: list[tuple[int, int, bool]] = []
    other_meta: list[tuple[int, int, bool]] = []

    for summary in summaries:
        ag = summary["agent_marked"]
        ot = summary["not_agent_marked"]
        ag_pct = ag.get(metric)
        ot_pct = ot.get(metric)
        agent_vals.append(float("nan") if ag_pct is None else ag_pct)
        other_vals.append(float("nan") if ot_pct is None else ot_pct)
        agent_meta.append(
            (
                int(ag.get(count_key) or 0),
                int(ag.get("merged_prs") or 0),
                bool(ag.get("small_group")),
            )
        )
        other_meta.append(
            (
                int(ot.get(count_key) or 0),
                int(ot.get("merged_prs") or 0),
                bool(ot.get("small_group")),
            )
        )

    x = list(range(len(labels)))
    width = 0.38
    fig, ax = plt.subplots(figsize=(10.4, 5.6))
    ax.bar([i - width / 2 for i in x], agent_vals, width, label="Agent-marked", color="#ee6c4d")
    ax.bar([i + width / 2 for i in x], other_vals, width, label="Not agent-marked", color="#3d5a80")
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    for i, (val, (cnt, denom, small)) in enumerate(zip(agent_vals, agent_meta)):
        xpos = i - width / 2
        if denom == 0 or val != val:
            ax.text(xpos, 2.5, "n/a", ha="center", va="bottom", fontsize=8, color="#ee6c4d")
        else:
            star = "*" if small else ""
            ax.text(
                xpos,
                val + 2.0,
                f"{val:.1f}%{star}\n({cnt}/{denom})",
                ha="center",
                va="bottom",
                fontsize=7.8,
                color="#9a3412",
            )

    for i, (val, (cnt, denom, small)) in enumerate(zip(other_vals, other_meta)):
        xpos = i + width / 2
        if denom == 0 or val != val:
            ax.text(xpos, 2.5, "n/a", ha="center", va="bottom", fontsize=8, color="#3d5a80")
        else:
            star = "*" if small else ""
            ax.text(
                xpos,
                val + 2.0,
                f"{val:.1f}%{star}\n({cnt}/{denom})",
                ha="center",
                va="bottom",
                fontsize=7.8,
                color="#1d3557",
            )

    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylabel(ylabel)
    ax.set_ylim(0, 122)
    main_title, subtitle = _dated_title(title, window_label)
    ax.set_title(f"{main_title}\n{subtitle}", fontsize=11, pad=12)
    ax.legend(frameon=False, loc="upper right")
    fig.tight_layout()
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return path


def _human_review_chart(
    summaries: list[dict[str, Any]],
    path: Path,
    window_label: str | None = None,
) -> Path:
    return _grouped_chart(
        summaries,
        path,
        "human_review_pct",
        "human_review_count",
        "Merged PRs with a formal human review (%)",
        "Formal human review before merge, by agent mark",
        window_label,
    )


def _comment_signal_chart(
    summaries: list[dict[str, Any]],
    path: Path,
    window_label: str | None = None,
) -> Path:
    return _grouped_chart(
        summaries,
        path,
        "comment_review_signal_pct",
        "comment_review_signal_count",
        "Merged PRs with a human comment review signal (%)",
        "Comment review signals before merge, by agent mark",
        window_label,
    )
