"""Simple matplotlib charts for a multi-repo run."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

MARKED = "#ee6c4d"
OTHER = "#3d5a80"
MARKED_LIGHT = "#f8c4b6"
OTHER_LIGHT = "#b1bdcc"
INK = "#222222"
MUTED = "#666666"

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
        _gap_chart(summaries, out / "review_gap_robustness.png", window_label),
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
    ax.set_yticks(range(0, 101, 20))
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
    ax.set_yticks(range(0, 101, 20))
    main_title, subtitle = _dated_title(title, window_label)
    ax.set_title(f"{main_title}\n{subtitle}", fontsize=11, pad=12)
    ax.legend(frameon=False, loc="upper right")
    fig.tight_layout()
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return path


def _comparable(summaries: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], str]:
    """Repositories that can be compared, and a note on the rest."""
    kept = [s for s in summaries if (s.get("comparison") or {}).get("comparable")]
    notes = [
        f"{_short(s['repo'])} not compared: {s['comparison']['not_comparable_reason']}."
        for s in summaries
        if s.get("comparison") and not s["comparison"]["comparable"]
    ]
    notes += [
        f"{_short(s['repo'])}: only PRs opened after {s['comparison']['opened_since'][:10]}, "
        "when its template began asking about AI use."
        for s in kept
        if s["comparison"]["opened_since"]
    ]
    return kept, "\n".join(notes)


def _finish(fig: Any, path: Path, title: str, window_label: str | None, note: str) -> Path:
    window = _format_window_label(window_label)
    subtitle = f"In-scope merged PRs, {window}. " if window else ""
    subtitle += "Lines show 95% intervals from resampling authors."
    # Place the heading a fixed distance above the axes, whatever the figure height.
    inch = 1.0 / fig.get_figheight()
    fig.text(0.01, 1 + 0.62 * inch, title, ha="left", va="top", fontsize=13, color=INK)
    fig.text(0.01, 1 + 0.34 * inch, subtitle, ha="left", va="top", fontsize=9.5, color=MUTED)
    fig.text(0.01, -0.01, note, ha="left", va="top", fontsize=8.5, color=MUTED, linespacing=1.5)
    fig.savefig(path, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return path


def _human_review_chart(
    summaries: list[dict[str, Any]],
    path: Path,
    window_label: str | None = None,
) -> Path:
    """Any human review as counts and percentages, sized for social media."""
    kept, note = _comparable(summaries)
    # Saved without tight cropping, so the image is exactly 1200 by 1200 pixels.
    fig = plt.figure(figsize=(8, 8), dpi=150, facecolor="white")
    ax = fig.add_axes([0.215, 0.2, 0.725, 0.59])
    for i, summary in enumerate(kept):
        comparison = summary["comparison"]
        intervals = comparison["gaps"]["any_human_review"]
        top = i * 3.1
        ax.text(0, top - 0.62, _short(summary["repo"]), fontsize=15, weight="bold", color=INK, va="center")
        for row, (key, name, solid, light) in enumerate(
            (("marked", "Agent-marked", MARKED, MARKED_LIGHT), ("other", "Other PRs", OTHER, OTHER_LIGHT))
        ):
            group = comparison[key]["summary"]
            n = comparison[key]["prs"]
            total, formal = group["any_human_review_pct"], group["human_review_pct"]
            y = top + row
            ax.barh(y, 100, 0.86, color="#f3f3f3")
            ax.barh(y, formal, 0.86, color=solid)
            ax.barh(y, total - formal, 0.86, left=formal, color=light)
            low, high = intervals[f"{key}_rate_interval_95"]
            # The white edge keeps the line visible on the dark bars.
            for color, line in (("white", 5), (INK, 2)):
                ax.plot([low, high], [y + 0.29] * 2, color=color, linewidth=line, solid_capstyle="butt")
            ax.text(-2, y, name, ha="right", va="center", fontsize=12, color=INK)
            ax.text(
                2, y - 0.05, f"{group['any_human_review_count']:,} of {n:,} ({total:.1f}%)",
                va="center", fontsize=14, weight="bold", color="white",
            )
    ax.set_xlim(0, 100)
    ax.set_ylim(3.1 * max(len(kept), 1) - 1.4, -1.1)
    ax.set_yticks([])
    ax.set_xticks(range(0, 101, 20))
    ax.set_xticklabels([f"{tick}%" for tick in range(0, 101, 20)], fontsize=11, color=MUTED)
    ax.tick_params(axis="x", length=0)
    ax.spines[:].set_visible(False)

    fig.text(0.05, 0.955, "Was a merged PR reviewed by another person first?", fontsize=18,
             weight="bold", color=INK, va="top")
    window = _format_window_label(window_label)
    fig.text(0.05, 0.905, f"Merged PRs, {window}" if window else "Merged PRs", fontsize=12, color=MUTED, va="top")
    key = [
        (plt.Rectangle((0, 0), 1, 1, color=OTHER), "Formal GitHub review"),
        (plt.Rectangle((0, 0), 1, 1, color=OTHER_LIGHT), "Comment review only"),
        (plt.Line2D([], [], color=INK, linewidth=2), "95% interval, resampling authors"),
    ]
    fig.legend(
        [handle for handle, _ in key], [label for _, label in key], frameon=False, ncol=3,
        loc="upper left", bbox_to_anchor=(0.04, 0.88), fontsize=10.5, handlelength=1.4, columnspacing=1.4,
    )
    fig.text(0.05, 0.135, note, fontsize=10, color=MUTED, va="top", linespacing=1.6)
    fig.savefig(path, dpi=150, facecolor="white")
    plt.close(fig)
    return path


def _gap_chart(
    summaries: list[dict[str, Any]],
    path: Path,
    window_label: str | None = None,
) -> Path:
    """The marked-minus-other gap, with and without the top marked author."""
    kept, note = _comparable(summaries)
    fig, axes = plt.subplots(1, 2, figsize=(10.4, 1.4 + 0.95 * max(len(kept), 1)), sharey=True)
    for ax, name, title in (
        (axes[0], "any_human_review", "Any human review"),
        (axes[1], "formal_human_review", "Formal GitHub review only"),
    ):
        for i, summary in enumerate(kept):
            gap = summary["comparison"]["gaps"][name]
            rest = gap["without_top_marked_author"]
            for offset, row, filled in ((-0.16, gap, True), (0.16, rest, False)):
                if row["gap_points"] is None:
                    continue
                low, high = row["gap_interval_95"]
                y = i + offset
                ax.plot([low, high], [y, y], color=OTHER, linewidth=2, solid_capstyle="butt")
                ax.plot(
                    row["gap_points"], y, "o", markersize=8, color=OTHER,
                    markerfacecolor=OTHER if filled else "white", markeredgewidth=1.8,
                )
                ax.annotate(
                    f"{row['gap_points']:+.1f}" if row["gap_points"] else "0.0", (row["gap_points"], y), xytext=(0, 7),
                    textcoords="offset points", ha="center", fontsize=8.5, color=INK,
                )
        ax.axvline(0, color=MUTED, linewidth=1)
        ax.set_title(title, loc="left", fontsize=10.5, color=INK)
        ax.set_xlabel("Agent-marked minus other (percentage points)")
        ax.grid(axis="x", color="#e5e5e5", linewidth=0.8)
        ax.set_axisbelow(True)
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.tick_params(axis="y", length=0)
    axes[0].set_yticks(range(len(kept)))
    axes[0].set_yticklabels([_short(s["repo"]) for s in kept])
    axes[0].set_ylim(len(kept) - 0.45, -0.6)
    handles = [
        plt.Line2D([], [], color=OTHER, marker="o", markersize=8, linewidth=2),
        plt.Line2D([], [], color=OTHER, marker="o", markersize=8, linewidth=2,
                   markerfacecolor="white", markeredgewidth=1.8),
    ]
    fig.tight_layout()
    fig.legend(
        handles, ["All authors", "Without the top agent-marked author"],
        frameon=False, ncol=2, loc="upper right",
        bbox_to_anchor=(0.99, 1 + 0.68 / fig.get_figheight()), fontsize=9,
    )
    return _finish(fig, path, "Review gap between agent-marked and other PRs", window_label, note)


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
