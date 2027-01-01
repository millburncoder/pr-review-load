"""Simple matplotlib charts for a multi-repo run."""

from __future__ import annotations

import math
import textwrap
from datetime import datetime
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from matplotlib.transforms import blended_transform_factory

from pr_review_load.metrics import SMALL_GROUP_N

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


_REVIEW_NAMES = {
    "bitcoin/bitcoin": "Bitcoin Core",
    "modelcontextprotocol/servers": "MCP servers",
    "python/cpython": "CPython",
    "kubernetes/kubernetes": "Kubernetes",
    "cline/cline": "Cline",
}


def _wilson_interval(count: int, n: int) -> tuple[float, float]:
    """95% Wilson score interval, expressed as percentages."""
    z = 1.959963984540054
    p = count / n
    denominator = 1 + z**2 / n
    center = (p + z**2 / (2 * n)) / denominator
    margin = z * math.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / denominator
    lower = 0.0 if count == 0 else max(0.0, center - margin) * 100
    upper = 100.0 if count == n else min(1.0, center + margin) * 100
    return lower, upper


def _review_window(window_label: str | None) -> str | None:
    short = _format_window_label(window_label)
    if not short:
        return None
    parts = short[:-4].split(" to ")
    if len(parts) == 2 and short.endswith(" UTC"):
        try:
            start, end = (datetime.strptime(part, "%Y-%m-%d") for part in parts)
        except ValueError:
            return short
        if start.year == end.year:
            return f"{start:%b} {start.day} to {end:%b} {end.day}, {end.year} (UTC)"
    return short


def _human_review_chart(
    summaries: list[dict[str, Any]],
    path: Path,
    window_label: str | None = None,
) -> Path:
    # Horizontal bars leave room for counts and uncertainty labels on LinkedIn.
    groups = max(len(summaries), 1)
    height = 12.0 if groups <= 5 else 3.0 + 1.8 * groups
    fig = plt.figure(figsize=(12, height), dpi=100, facecolor="white")
    top = 1 - 2.25 / height
    bottom = 1.85 / height
    ax = fig.add_axes((0.205, bottom, 0.435, top - bottom))

    ink = "#20252b"
    muted = "#5f6670"
    series = [
        ("agent_marked", "Agent-marked", "#D55E00", "#FBE9DC"),
        ("not_agent_marked", "Not agent-marked", "#0072B2", "#DDEEF6"),
    ]

    fig.text(
        0.045, 1 - 0.48 / height,
        "Formal human review before merge",
        fontsize=32, fontweight="bold", color=ink, va="top",
    )
    window = _review_window(window_label)
    subtitle = "Share of merged PRs, by agent mark"
    if window:
        subtitle += f"  |  {window}"
    fig.text(0.045, 1 - 1.12 / height, subtitle, fontsize=17, color="#444b54", va="top")

    handles = [Patch(facecolor=color, label=name) for _, name, color, _ in series]
    handles.append(
        Patch(
            facecolor="#eeeeee", edgecolor="#777777", hatch="///",
            linewidth=1, label=f"Fewer than {SMALL_GROUP_N} PRs",
        )
    )
    fig.legend(
        handles=handles, loc="upper left",
        bbox_to_anchor=(0.035, 1 - 1.48 / height),
        ncol=3, frameon=False, fontsize=16, handlelength=1.6,
        columnspacing=1.6, borderaxespad=0,
    )

    for i, summary in enumerate(summaries):
        if i % 2 == 0:
            ax.axhspan(i - 0.48, i + 0.48, color="#f5f6f7", zorder=0, clip_on=False)
        for j, (key, _, color, pale) in enumerate(series):
            group = summary[key]
            y = i + (-0.19 if j == 0 else 0.19)
            value = group.get("human_review_pct")
            count = int(group.get("human_review_count") or 0)
            n = int(group.get("merged_prs") or 0)
            label_x = 0.665

            def label_text(text: str, color_: str = ink, size: float = 17, weight: str = "normal") -> None:
                ax.text(
                    label_x, y, text,
                    transform=blended_transform_factory(fig.transFigure, ax.transData),
                    ha="left", va="center", fontsize=size, color=color_,
                    fontweight=weight, linespacing=1.05, clip_on=False,
                )

            if n == 0 or value is None:
                ax.text(
                    1.5, y, "n/a (no PRs)" if n == 0 else "n/a",
                    ha="left", va="center", fontsize=17, color=muted, zorder=3,
                )
                continue

            small = n < SMALL_GROUP_N
            ax.barh(
                y, value, height=0.30, zorder=2,
                color=pale if small else color,
                edgecolor="#777777" if small else "none",
                hatch="///" if small else None,
                linewidth=1 if small else 0,
            )
            lower, upper = _wilson_interval(count, n)
            # Draw the interval itself, independently of the rounded bar value.
            ax.plot(
                [lower, upper], [y, y], color=ink, linewidth=2,
                solid_capstyle="butt", zorder=4, clip_on=False,
                path_effects=[pe.Stroke(linewidth=4.5, foreground="white"), pe.Normal()],
            )
            for bound in (lower, upper):
                ax.plot(
                    [bound, bound], [y - 0.085, y + 0.085],
                    color=ink, linewidth=2, zorder=4, clip_on=False,
                )

            if small:
                label_text(f"{count:,} of {n:,}, too few\nto compare", color_=muted, size=16)
            else:
                label_text(f"{count:,} of {n:,} ({value:.1f}%)", weight="bold")

    ax.set_yticks(list(range(len(summaries))))
    ax.set_yticklabels(
        [_REVIEW_NAMES.get(s["repo"], _short(s["repo"])) for s in summaries],
        fontsize=17, fontweight="bold", color=ink,
    )
    for tick in ax.get_yticklabels():
        if len(tick.get_text()) > 13:
            tick.set_text(textwrap.fill(tick.get_text(), width=13, break_long_words=True))
    ax.set_xlim(0, 100)
    ax.set_ylim(groups - 0.5, -0.5)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.set_xticklabels(["0%", "25%", "50%", "75%", "100%"], fontsize=15, color="#444b54")
    ax.tick_params(axis="both", length=0, pad=8)
    ax.grid(axis="x", linestyle="-", color="#dfe2e5", linewidth=0.8)
    ax.set_axisbelow(True)
    for spine in ax.spines.values():
        spine.set_visible(False)

    footer_window = f"{window}  |  " if window else ""
    fig.add_artist(
        plt.Line2D([0.045, 0.96], [1.15 / height, 1.15 / height],
                   transform=fig.transFigure, color="#dfe2e5", linewidth=1)
    )
    fig.text(
        0.045, 0.98 / height,
        f"{footer_window}Lines show 95% range (Wilson score interval)",
        fontsize=15, color="#444b54", va="top",
    )
    fig.text(
        0.045, 0.62 / height,
        f"Pale hatched bars: groups under {SMALL_GROUP_N} PRs are too small to compare.",
        fontsize=15, color="#444b54", va="top",
    )

    fig.savefig(path, dpi=100, facecolor="white")
    plt.close(fig)
    return path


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
