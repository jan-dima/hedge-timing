"""Charts. One fixed colour per asset, thin lines, recessive grid."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

from .analysis import episode_path  # noqa: E402
from .config import COLORS, EQUITY, EQUITY_COLOR, EXTRA_COLORS  # noqa: E402
from .episodes import Episode  # noqa: E402

TEXT = "#3d3d3d"
MUTED = "#8a8a8a"
GRID = "#e6e6e6"
PCT = FuncFormatter(lambda y, _: f"{y:.0%}")

plt.rcParams.update({
    "font.size": 9, "axes.titlesize": 10, "axes.titleweight": "bold",
    "axes.edgecolor": MUTED, "axes.labelcolor": TEXT, "xtick.color": TEXT,
    "ytick.color": TEXT, "text.color": TEXT, "axes.spines.top": False,
    "axes.spines.right": False, "axes.grid": True, "grid.color": GRID,
    "grid.linewidth": 0.8, "axes.axisbelow": True, "legend.frameon": False,
    "figure.dpi": 150, "savefig.bbox": "tight",
})


def color_of(asset: str, assets: list[str]) -> str:
    if asset == EQUITY:
        return EQUITY_COLOR
    if asset in COLORS:
        return COLORS[asset]
    unknown = [a for a in assets if a not in COLORS and a != EQUITY]
    return EXTRA_COLORS[unknown.index(asset) % len(EXTRA_COLORS)]


def _label_line_ends(ax, ends: dict[str, float], assets: list[str], x: float) -> None:
    """Write each series name at the end of its line, nudged apart if crowded."""
    lo, hi = ax.get_ylim()
    gap = (hi - lo) * 0.045
    placed: list[float] = []
    for name, y in sorted(ends.items(), key=lambda kv: kv[1]):
        if np.isnan(y):
            continue
        y_txt = max(y, placed[-1] + gap) if placed else y
        placed.append(y_txt)
        ax.annotate(name, xy=(x, y_txt), xytext=(8, 0), textcoords="offset points",
                    va="center", fontsize=8, color=TEXT)


def deepest_per_cluster(episodes: list[Episode], n: int, gap_days: int = 365) -> list[Episode]:
    """The deepest episodes, keeping only one per crisis (peaks at least a year apart)."""
    picked: list[Episode] = []
    for ep in sorted(episodes, key=lambda e: e.depth):
        if all(abs((ep.peak - p.peak).days) >= gap_days for p in picked):
            picked.append(ep)
        if len(picked) == n:
            break
    return sorted(picked, key=lambda e: e.peak)


def plot_overview(px: pd.DataFrame, episodes: list[Episode], path: Path) -> None:
    fig, ax = plt.subplots(figsize=(9, 3.6))
    level = px[EQUITY] / px[EQUITY].dropna().iloc[0] * 100
    ax.plot(px.index, level, color=EQUITY_COLOR, lw=1.2)
    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(FuncFormatter(lambda y, _: f"{y:,.0f}"))
    ax.yaxis.set_minor_formatter(FuncFormatter(lambda y, _: f"{y:,.0f}"
                                               if f"{y:.0f}"[0] in "25" else ""))
    for ep in episodes:
        ax.axvspan(ep.peak, ep.trough, color="#ec4647", alpha=0.12, lw=0)
    for ep in deepest_per_cluster(episodes, n=len(episodes)):
        ax.annotate(f"{ep.depth:.0%}", xy=(ep.trough, level.at[ep.trough]),
                    xytext=(0, -12), textcoords="offset points",
                    ha="center", fontsize=7.5, color=TEXT)
    ax.set_title(f"Equity benchmark and the {len(episodes)} sell-off episodes "
                 "(shaded, peak to trough)", loc="left")
    ax.set_ylabel("Growth of 100 (log scale)")
    fig.savefig(path)
    plt.close(fig)


def plot_episode_panels(px: pd.DataFrame, episodes: list[Episode], assets: list[str],
                        path: Path, n: int = 6) -> None:
    """Small multiples: the deepest episode of up to n different crises,
    every line rebased to 0 at the equity peak."""
    deepest = deepest_per_cluster(episodes, n)
    cols = 3
    rows = int(np.ceil(len(deepest) / cols))
    fig, axes = plt.subplots(rows, cols, figsize=(11, 3.2 * rows), squeeze=False)
    series = [EQUITY] + assets
    for ax, ep in zip(axes.flat, deepest):
        p = episode_path(px, ep, assets)
        for a in series:
            if p[a].notna().any():
                ax.plot(p.index, p[a], color=color_of(a, assets),
                        lw=1.6 if a == EQUITY else 1.3,
                        ls="--" if a == EQUITY else "-", label=a)
        ax.axhline(0, color=MUTED, lw=0.8)
        ax.yaxis.set_major_formatter(PCT)
        ax.set_title(f"{ep.label}: equity {ep.depth:.0%} in {ep.length} days", loc="left")
        ax.set_xlabel("Trading days since equity peak")
    for ax in axes.flat[len(deepest):]:
        ax.set_visible(False)
    handles, labels = axes.flat[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=len(series),
               bbox_to_anchor=(0.5, 1.02))
    fig.suptitle("What each hedge did during the deepest sell-off of each crisis "
                 "(return since the equity peak)", y=1.07, fontweight="bold")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def plot_depth(summary: pd.DataFrame, assets: list[str], path: Path, min_n: int = 5) -> None:
    """Median return by equity drawdown level. Levels reached by fewer than
    ``min_n`` episodes are left out of the chart (they stay in the table)."""
    fig, ax = plt.subplots(figsize=(8, 4.2))
    counts_all = summary.groupby("Level", observed=True)["Episodes"].max()
    levels = [lvl for lvl in summary["Level"].cat.categories
              if counts_all.get(lvl, 0) >= min_n]
    x = np.arange(len(levels))
    ends = {}
    for a in assets:
        s = summary[summary["Asset"] == a].set_index("Level")["Median"].reindex(levels)
        ax.plot(x, s.values, color=color_of(a, assets), lw=2, marker="o", ms=5, label=a)
        valid = s.dropna()
        if len(valid):
            ends[a] = valid.iloc[-1]
    ax.axhline(0, color=MUTED, lw=0.8)
    ax.set_xticks(x, [f"Equity {lvl}" if lvl != "Trough" else "Equity at trough"
                      for lvl in levels])
    ax.yaxis.set_major_formatter(PCT)
    ax.set_ylabel("Median return since the equity peak")
    ax.set_title("Protection by depth: where each hedge stood as the sell-off deepened",
                 loc="left")
    _label_line_ends(ax, ends, assets, x[-1])
    ax.set_xlim(-0.3, x[-1] + 1.3)
    counts = summary.groupby("Level", observed=True)["Episodes"].max().reindex(levels)
    for xi, c in zip(x, counts):
        ax.annotate(f"n={c:.0f}", xy=(xi, 0), xycoords=("data", "axes fraction"),
                    xytext=(0, 3), textcoords="offset points", ha="center",
                    fontsize=7, color=MUTED)
    fig.savefig(path)
    plt.close(fig)


def plot_horizon(profile: pd.DataFrame, assets: list[str], path: Path) -> None:
    fig, ax = plt.subplots(figsize=(8, 4.2))
    hs = sorted(profile["Horizon (days)"].unique())
    x = np.arange(len(hs))
    ends = {}
    for a in assets:
        t = profile[profile["Asset"] == a].set_index("Horizon (days)").reindex(hs)
        s = t["Average asset return"] - t["Average in all periods"]
        ax.plot(x, s.values, color=color_of(a, assets), lw=2, marker="o", ms=5, label=a)
        ends[a] = s.iloc[-1]
    ax.axhline(0, color=MUTED, lw=0.8)
    names = {1: "1 day", 5: "1 week", 20: "1 month", 60: "3 months"}
    ax.set_xticks(x, [names.get(h, f"{h} days") for h in hs])
    ax.yaxis.set_major_formatter(FuncFormatter(lambda y, _: f"{y:.1%}"))
    ax.set_ylabel("Extra return in the worst 10% of equity periods\n"
                  "(vs the asset's average over all periods)")
    ax.set_title("Protection by horizon: does the hedge work over a day, a week, "
                 "a month, a quarter?", loc="left")
    _label_line_ends(ax, ends, assets, x[-1])
    ax.set_xlim(-0.3, x[-1] + 1.2)
    fig.savefig(path)
    plt.close(fig)


def plot_liquidation(vix_table: pd.DataFrame, base_rate: float, focus: str,
                     path: Path) -> None:
    fig, ax = plt.subplots(figsize=(7, 3.8))
    t = vix_table[vix_table["Stress days"] > 0]
    x = np.arange(len(t))
    col = f"{focus} fell on"
    ax.bar(x, t[col], width=0.55, color=COLORS.get(focus, EXTRA_COLORS[0]), zorder=3)
    for xi, (share, n) in enumerate(zip(t[col], t["Stress days"])):
        ax.annotate(f"{share:.0%}\n(n={n})", xy=(xi, share), xytext=(0, -5),
                    textcoords="offset points", ha="center", va="top", fontsize=8,
                    color=TEXT, fontweight="bold", zorder=4)
    ax.axhline(base_rate, color=EQUITY_COLOR, lw=1, ls="--", zorder=2)
    ax.text(0.0, 0.97, f"Dashed line: {focus.lower()} falls on {base_rate:.0%} of all days",
            transform=ax.transAxes, fontsize=8, va="top")
    ax.set_xticks(x, t.iloc[:, 0].astype(str))
    ax.set_xlabel("VIX level the evening before the stress day")
    ax.yaxis.set_major_formatter(PCT)
    ax.set_ylim(0, 1)
    ax.set_ylabel(f"Share of stress days on which {focus.lower()} fell")
    ax.set_title(f"On the worst equity days, does {focus.lower()} fall too?", loc="left")
    fig.savefig(path)
    plt.close(fig)
