"""When do hedges hedge? Run the whole study with one command.

    python run_analysis.py                    # download data (first run) and analyse
    python run_analysis.py --refresh          # re-download the latest data
    python run_analysis.py --prices my.csv    # use your own price file
    python run_analysis.py --extra "My fund=nav.csv"   # add a fund NAV to the study

Results: output/report.md, output/figures/*.png, output/tables/*.csv
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from hedge_timing import analysis, config, plots
from hedge_timing.data import add_series, daily_returns, get_prices, load_prices
from hedge_timing.episodes import episodes_table, find_episodes
from hedge_timing.report import write_report


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--prices", help="CSV of daily prices (date + one column per asset; "
                                    f"must include '{config.EQUITY}')")
    p.add_argument("--cache", default="data/prices.csv", help="where downloaded data is kept")
    p.add_argument("--refresh", action="store_true", help="download fresh data")
    p.add_argument("--start", default=config.START)
    p.add_argument("--end", default=None)
    p.add_argument("--out", default="output")
    p.add_argument("--min-decline", type=float, default=config.MIN_DECLINE)
    p.add_argument("--reversal", type=float, default=config.REVERSAL)
    p.add_argument("--focus", default=config.FOCUS_ASSET)
    p.add_argument("--extra", action="append", default=[], metavar="NAME=FILE.csv",
                   help="add your own series (e.g. a fund NAV); can be repeated")
    p.add_argument("--split", default=config.SPLIT_DATE,
                   help="date for the before/after comparison (default: 2022-01-01)")
    p.add_argument("--panels", type=int, default=6, help="episodes shown in the panel chart")
    return p.parse_args()


def pick_assets(px: pd.DataFrame, extras: list[str]) -> tuple[list[str], list[str]]:
    """All hedges (for tables) and the ones drawn in the charts."""
    all_assets = [c for c in px.columns if c not in (config.EQUITY, config.VIX)]
    core = [a for a in config.CORE_HEDGES if a in all_assets]
    custom = [a for a in all_assets if a not in config.TICKERS]
    chart = core + [a for a in custom if a not in core]
    ordered = chart + [a for a in all_assets if a not in chart]
    return ordered, chart or ordered[:5]


def main() -> None:
    args = parse_args()
    out = Path(args.out)
    (out / "figures").mkdir(parents=True, exist_ok=True)
    (out / "tables").mkdir(parents=True, exist_ok=True)

    # ---------------- data ----------------
    if args.prices:
        px, source = load_prices(args.prices), args.prices
    else:
        px, source = get_prices(args.cache, refresh=args.refresh, start=args.start,
                                end=args.end), "Yahoo Finance (adjusted closes)"
    for item in args.extra:
        name, path = item.split("=", 1)
        px = add_series(px, path, name)
    px = px.loc[args.start:args.end] if args.end else px.loc[args.start:]
    assets, chart_assets = pick_assets(px, args.extra)
    focus = args.focus if args.focus in assets else assets[0]
    rets = daily_returns(px)

    # ---------------- analyses ----------------
    episodes = find_episodes(px[config.EQUITY], args.min_decline, args.reversal)
    ep_table = episodes_table(episodes)
    summary = analysis.episode_summary(px, episodes, assets)
    depth = analysis.protection_by_depth(px, episodes, assets, config.DEPTH_LEVELS)
    depth_sum = analysis.depth_summary(depth, config.DEPTH_LEVELS)
    horizon = analysis.horizon_profile(rets, assets, config.HORIZONS, config.HORIZON_QUANTILE)
    convex = analysis.convexity(rets, assets)
    stress = analysis.stress_days(rets, px, focus, assets, config.STRESS_QUANTILE,
                                  config.VIX_BUCKETS)
    regime = analysis.regime_comparison(rets, px, focus, assets, config.STRESS_QUANTILE,
                                        args.split)

    # ---------------- save tables ----------------
    tables = {"episodes": ep_table, "episode_summary": summary, "protection_by_depth": depth,
              "protection_by_depth_summary": depth_sum, "horizon_profile": horizon,
              "convexity": convex, "regime_comparison": regime, **{f"stress_{k}": v for k, v in stress.items()}}
    for name, t in tables.items():
        t.to_csv(out / "tables" / f"{name}.csv", index=False)

    # ---------------- charts ----------------
    fig = out / "figures"
    plots.plot_overview(px, episodes, fig / "1_episodes.png")
    plots.plot_episode_panels(px, episodes, chart_assets, fig / "2_episode_paths.png",
                              n=args.panels)
    plots.plot_depth(depth_sum[depth_sum["Asset"].isin(chart_assets)], chart_assets,
                     fig / "3_protection_by_depth.png")
    plots.plot_horizon(horizon[horizon["Asset"].isin(chart_assets)], chart_assets,
                       fig / "4_protection_by_horizon.png")
    base = stress["base_rate"].iloc[0]
    if "vix" in stress:
        plots.plot_liquidation(stress["vix"], base[f"{focus} fell on (all days)"], focus,
                               fig / "5_focus_on_stress_days.png")

    # ---------------- report ----------------
    findings = key_findings(episodes, summary, depth_sum, horizon, stress, convex, focus)
    findings += regime_findings(regime, focus)
    settings = (f"episodes = equity falls of at least {args.min_decline:.0%}, ended by a "
                f"{args.reversal:.0%} rebound; stress days = worst "
                f"{config.STRESS_QUANTILE:.0%} of daily equity returns")
    write_report(out / "report.md", meta={
        "title": "When do hedges hedge? Gold, Treasuries, yen, franc and dollar "
                 "in equity sell-offs",
        "data": source, "start": px.index[0].date(), "end": px.index[-1].date(),
        "settings": settings,
    }, findings=findings, sections=sections_text(ep_table, summary, depth_sum, horizon,
                                                  convex, stress, focus, regime, args.split))
    print(f"Done. {len(episodes)} episodes. Report: {out / 'report.md'}")
    print("\nKey findings:")
    for f in findings:
        print(" -", f)


def key_findings(episodes, summary, depth_sum, horizon, stress, convex, focus) -> list[str]:
    """Plain sentences built only from the computed numbers."""
    out = []
    deepest = min(episodes, key=lambda e: e.depth)
    out.append(f"{len(episodes)} equity sell-offs of at least 10%; the deepest started in "
               f"{deepest.label} ({deepest.depth:.0%} in {deepest.length} trading days).")

    d = depth_sum[depth_sum["Asset"] == focus].set_index("Level")
    if "-10%" in d.index and "Trough" in d.index:
        t = d.loc["Trough"]
        out.append(f"{focus}: median return since the equity peak was "
                   f"{d.loc['-10%', 'Median']:.1%} when equities first reached -10%, and "
                   f"{t['Median']:.1%} at the equity low; positive at the low in "
                   f"{t['Positive in']:.0%} of {t['Episodes']:.0f} episodes.")

    s = summary[summary["Asset"] == focus]
    if len(s):
        deep_dip = s[s["Worst point"] <= -0.05]
        out.append(f"{focus} was down 5% or more at some point during {len(deep_dip)} of "
                   f"{len(s)} episodes"
                   + (f" ({', '.join(deep_dip['Episode'])})." if len(deep_dip) else "."))
        if len(deep_dip):
            pos = deep_dip["Worst point (share of episode)"]
            out.append(f"In those episodes, {focus.lower()}'s worst point came on average "
                       f"{pos.mean():.0%} of the way from the equity peak to the equity low "
                       f"(median {pos.median():.0%}; 0% = at the peak, 100% = at the low).")

    names = {1: "1 day", 5: "1 week", 20: "1 month", 60: "3 months"}
    h = horizon[horizon["Asset"] == focus].set_index("Horizon (days)")["Average asset return"]
    if len(h) >= 2:
        out.append(f"In the worst 10% of equity periods, {focus.lower()} returned on average "
                   f"{h.iloc[0]:.1%} over {names.get(h.index[0], h.index[0])} and "
                   f"{h.iloc[-1]:.1%} over {names.get(h.index[-1], h.index[-1])}.")
    for hz in (h.index[0], h.index[-1]) if len(h) else ():
        sub = horizon[horizon["Horizon (days)"] == hz].copy()
        sub["Extra"] = sub["Average asset return"] - sub["Average in all periods"]
        best = sub.sort_values("Extra").iloc[-1]
        out.append(f"Best protection over {names.get(hz, hz)} (return in the worst 10% of "
                   f"equity periods, above the asset's own average): {best['Asset']} "
                   f"({best['Extra']:+.1%}).")

    b = stress["base_rate"].iloc[0]
    out.append(f"On the worst {config.STRESS_QUANTILE:.0%} of equity days "
               f"({b['Stress days']:.0f} days), {focus.lower()} fell on "
               f"{b[f'{focus} fell on (stress days)']:.0%} of them, vs "
               f"{b[f'{focus} fell on (all days)']:.0%} of all days.")
    if "vix" in stress:
        v = stress["vix"]
        v = v[v["Stress days"] >= 5]
        if len(v) >= 2:
            parts = [f"VIX {row.iloc[0]}: {row[f'{focus} fell on']:.0%} (n={row['Stress days']})"
                     for _, row in v.iterrows()]
            out.append(f"Share of stress days on which {focus.lower()} fell, by VIX level the "
                       "evening before: " + "; ".join(parts) + ".")
    c = stress["cofall"].sort_values(f"When {focus} also fell")
    if len(c):
        best = c.iloc[-1]
        out.append(f"On stress days when {focus.lower()} also fell, the best of the other "
                   f"hedges was {best['Asset']} (average {best[f'When {focus} also fell']:.2%}).")
    sig = convex[(convex["t-stat of c"] > 2)].sort_values("Convexity c", ascending=False)
    if len(sig):
        out.append("Statistically convex (t > 2) against weekly equity moves: "
                   + ", ".join(sig["Asset"]) + ".")
    else:
        out.append("No asset shows statistically significant convexity (t > 2) against "
                   "weekly equity moves.")
    return out


def regime_findings(regime, focus) -> list[str]:
    g = regime[regime["Asset"] == focus]
    if g["Period"].nunique() < 2:
        return []
    parts = [f"{row['Period'].lower()}: fell on {row['Fell on (stress days)']:.0%} of "
             f"{row['Stress days']} stress days (average {row['Average on stress days']:+.2%})"
             for _, row in g.iterrows()]
    return [f"{focus}, before vs after the split: " + "; ".join(parts) + "."]


def sections_text(ep_table, summary, depth_sum, horizon, convex, stress, focus, regime, split):
    focus_summary = summary[summary["Asset"] == focus].drop(columns=["Asset"])
    secs = [
        ("1. The episodes",
         "Every fall of the equity benchmark of at least 10% from a peak, ended by a "
         "rebound of at least 10% from the low.", ep_table, "1_episodes.png"),
        ("2. Day by day in the deepest sell-offs",
         "Each line is rebased to 0 at the equity peak. The question is not only whether "
         f"a hedge ended up positive, but when it started to protect. Below: {focus.lower()} "
         "in every episode (worst point = lowest return since the peak, and when it "
         "happened as a share of the episode).",
         focus_summary, "2_episode_paths.png"),
        ("3. Protection by depth",
         "Median return of each hedge, since the equity peak, at the first day equities "
         "were down 5%, 10%, 15%... and at the low. 'Positive in' is the share of "
         "episodes in which the hedge was above its level at the peak.",
         depth_sum, "3_protection_by_depth.png"),
        ("4. Protection by horizon",
         "For each horizon, the worst 10% of equity returns over that horizon (windows "
         "overlap, so observations are not independent) and the average return of each "
         "hedge over the same windows.", horizon, "4_protection_by_horizon.png"),
        (f"5. Stress days: when does {focus.lower()} fall with equities?",
         f"Stress days are the worst {config.STRESS_QUANTILE:.0%} of daily equity returns.",
         stress["assets"], "5_focus_on_stress_days.png" if "vix" in stress else None),
    ]
    for key, title in (("vix", "By VIX level the evening before"),
                       ("dollar", "By the US dollar on the same day"),
                       ("extended", f"By how much {focus.lower()} had risen in the prior 3 months"),
                       ("cofall", f"What the other hedges did when {focus.lower()} fell too")):
        if key in stress:
            secs.append((f"5. {title}", "", stress[key], None))
    secs.append(("6. Convexity: antifragility in numbers",
                 "Weekly regression of each asset on equities with a squared term. A positive "
                 "convexity c means the asset gains from large equity moves in either "
                 "direction. 'Extra return in a -10% week' is c x 0.01. Newey-West t-stats.",
                 convex, None))
    secs.append((f"7. Has {focus.lower()} changed? Before and after {split[:4]}",
                 "Central-bank gold purchases roughly doubled from 2022. If gold's demand has "
                 "become more structural, it should be sold less often on the worst equity "
                 "days. Same stress threshold for both periods. The second period is short: "
                 "read it as a first indication, not a proof.",
                 regime, None))
    secs.append(("Limits of this study",
                 "- About 15-20 episodes: enough to describe patterns, not to estimate "
                 "precise probabilities or to build a trading rule.\n"
                 "- ETFs carry fees and small tracking differences; FXY and FXF reflect "
                 "spot currency moves plus a small interest component.\n"
                 "- Episodes are defined with hindsight (a low is known only after the "
                 "rebound). This is a description of history, not a real-time signal.\n"
                 "- All returns are in US dollars. For a Swiss-franc investor the picture "
                 "for gold and the franc changes and should be redone in CHF.",
                 None, None))
    return secs


if __name__ == "__main__":
    main()
