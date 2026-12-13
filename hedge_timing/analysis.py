"""The four analyses of the study.

1. Episode paths     - what each hedge did, day by day, during each sell-off.
2. Protection by depth - each hedge's return when equities were down 5%, 10%, ...
3. Horizon profile   - does a hedge protect over 1 day, 1 week, 1 month, 3 months?
4. Stress days       - when does the focus asset (gold) fall together with
                       equities, and what protected on those days?
Plus a convexity regression, the simplest numerical reading of "antifragile".
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.api as sm

from .config import EQUITY, VIX
from .episodes import Episode


# --------------------------------------------------------------------------- #
# 1. Episode paths
# --------------------------------------------------------------------------- #
def episode_path(px: pd.DataFrame, ep: Episode, assets: list[str],
                 days_after: int = 0) -> pd.DataFrame:
    """Cumulative return of each asset since the equity peak.

    Row k is k trading days after the peak. ``days_after`` extends the window
    past the trough to show the rebound.
    """
    start = px.index.get_loc(ep.peak)
    end = min(px.index.get_loc(ep.trough) + days_after, len(px) - 1)
    window = px.iloc[start:end + 1][[EQUITY] + assets]
    path = window / window.iloc[0] - 1
    path.index = pd.RangeIndex(len(path), name="Trading days since peak")
    return path


def episode_summary(px: pd.DataFrame, episodes: list[Episode],
                    assets: list[str]) -> pd.DataFrame:
    """Per episode and asset: return to the trough and worst point on the way."""
    rows = []
    for ep in episodes:
        path = episode_path(px, ep, assets)
        for a in assets:
            p = path[a]
            if p.isna().iloc[0]:
                continue  # asset not trading yet at the peak
            rows.append({
                "Episode": ep.label,
                "Asset": a,
                "Equity fall": ep.depth,
                "Return peak to trough": p.iloc[-1],
                "Worst point": p.min(),
                "Worst point (share of episode)": p.idxmin() / max(len(p) - 1, 1),
            })
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- #
# 2. Protection by depth
# --------------------------------------------------------------------------- #
def protection_by_depth(px: pd.DataFrame, episodes: list[Episode], assets: list[str],
                        levels: tuple[float, ...]) -> pd.DataFrame:
    """Each asset's return since the peak at the first day equities reach each
    drawdown level (and at the trough). Returns one row per episode/level/asset."""
    rows = []
    for ep in episodes:
        w = px.loc[ep.peak:ep.trough]
        eq_dd = w[EQUITY] / w[EQUITY].iloc[0] - 1
        checkpoints = []
        for lvl in levels:
            hit = eq_dd[eq_dd <= lvl]
            if len(hit):
                checkpoints.append((f"{lvl:.0%}", hit.index[0]))
        checkpoints.append(("Trough", ep.trough))
        for name, date in checkpoints:
            for a in assets:
                base = w[a].iloc[0]
                if pd.isna(base):
                    continue
                rows.append({"Episode": ep.label, "Level": name, "Date": date.date(),
                             "Asset": a, "Return since peak": w.at[date, a] / base - 1})
    return pd.DataFrame(rows)


def depth_summary(depth: pd.DataFrame, levels: tuple[float, ...]) -> pd.DataFrame:
    """Median return, share of episodes with a positive return, and count."""
    order = [f"{lvl:.0%}" for lvl in levels] + ["Trough"]
    g = depth.groupby(["Asset", "Level"])["Return since peak"]
    out = pd.DataFrame({
        "Median": g.median(),
        "Positive in": g.apply(lambda s: (s > 0).mean()),
        "Episodes": g.size(),
    }).reset_index()
    out["Level"] = pd.Categorical(out["Level"], categories=order, ordered=True)
    return out.sort_values(["Asset", "Level"]).reset_index(drop=True)


# --------------------------------------------------------------------------- #
# 3. Horizon profile ("term structure of protection")
# --------------------------------------------------------------------------- #
def rolling_returns(returns: pd.DataFrame, h: int) -> pd.DataFrame:
    """Compounded h-day returns ending on each day (windows overlap).
    A window with a missing day is left empty rather than guessed."""
    return np.expm1(np.log1p(returns).rolling(h, min_periods=h).sum())


def horizon_profile(returns: pd.DataFrame, assets: list[str], horizons: tuple[int, ...],
                    quantile: float) -> pd.DataFrame:
    """Average h-day return of each asset in the worst ``quantile`` of h-day
    equity returns, for each horizon h.

    Windows overlap, so observations are not independent: read the averages
    and hit rates, not significance.
    """
    rows = []
    for h in horizons:
        rh = rolling_returns(returns[[EQUITY] + assets], h)
        eq = rh[EQUITY].dropna()
        bad = eq <= eq.quantile(quantile)
        for a in assets:
            x = rh.loc[bad[bad].index, a].dropna()
            rows.append({
                "Horizon (days)": h,
                "Asset": a,
                "Equity return in those periods": rh.loc[x.index, EQUITY].mean(),
                "Average asset return": x.mean(),
                "Share positive": (x > 0).mean(),
                "Average in all periods": rh[a].mean(),
                "Observations": len(x),
            })
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- #
# 4. Convexity ("antifragility" in one number)
# --------------------------------------------------------------------------- #
def weekly_returns(returns: pd.DataFrame) -> pd.DataFrame:
    return np.expm1(np.log1p(returns).resample("W-FRI").sum(min_count=1))


def convexity(returns: pd.DataFrame, assets: list[str]) -> pd.DataFrame:
    """Weekly regressions of each asset on the equity market.

    * asset = a + b*m + c*m^2 : c > 0 means the asset gains from large equity
      moves in either direction (a convex, "antifragile" payoff).
    * asset = a + b_up*max(m,0) + b_down*min(m,0) : separate sensitivities in
      rising and falling weeks.
    Standard errors are Newey-West (4 lags).
    """
    wk = weekly_returns(returns[[EQUITY] + assets])
    rows = []
    for a in assets:
        d = wk[[EQUITY, a]].dropna()
        m, y = d[EQUITY], d[a]
        quad = sm.OLS(y, sm.add_constant(pd.DataFrame({"m": m, "m2": m ** 2}))).fit(
            cov_type="HAC", cov_kwds={"maxlags": 4})
        asym = sm.OLS(y, sm.add_constant(pd.DataFrame({
            "up": m.clip(lower=0), "down": m.clip(upper=0)}))).fit(
            cov_type="HAC", cov_kwds={"maxlags": 4})
        worst = m <= m.quantile(0.10)
        rows.append({
            "Asset": a,
            "Beta": quad.params["m"],
            "Convexity c": quad.params["m2"],
            "t-stat of c": quad.tvalues["m2"],
            "Extra return in a -10% week": quad.params["m2"] * 0.01,
            "Beta in up weeks": asym.params["up"],
            "Beta in down weeks": asym.params["down"],
            "Correlation (all weeks)": m.corr(y),
            "Correlation (worst 10% weeks)": m[worst].corr(y[worst]),
            "Weeks": len(d),
        })
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- #
# 5. Stress days and the "liquidation" of the focus asset
# --------------------------------------------------------------------------- #
def stress_days(returns: pd.DataFrame, px: pd.DataFrame, focus: str,
                assets: list[str], quantile: float,
                vix_buckets: tuple[float, ...]) -> dict[str, pd.DataFrame]:
    """Behaviour on the worst equity days, with gold (``focus``) in detail.

    Returns several small tables:
      'assets'   : each asset on stress days vs other days
      'vix'      : P(focus falls) by VIX level the evening before
      'dollar'   : P(focus falls) when the US dollar rises vs falls that day
      'extended' : P(focus falls) by how much it rose in the prior 3 months
      'cofall'   : what the other assets did when the focus asset fell
                   together with equities, vs when it held up
    """
    r = returns.dropna(subset=[EQUITY])
    eq = r[EQUITY]
    stress = eq <= eq.quantile(quantile)
    f = r[focus]
    sd = r[stress & f.notna()]
    tables: dict[str, pd.DataFrame] = {}

    tables["assets"] = pd.DataFrame([{
        "Asset": a,
        "Average on stress days": r.loc[stress, a].mean(),
        "Share of stress days up": (r.loc[stress, a].dropna() > 0).mean(),
        "Average on other days": r.loc[~stress, a].mean(),
    } for a in assets])

    def falls_table(groups: pd.Series, name: str) -> pd.DataFrame:
        g = sd[focus].groupby(groups, observed=True)
        return pd.DataFrame({
            "Stress days": g.size(),
            f"{focus} fell on": g.apply(lambda s: (s < 0).mean()),
            f"Average {focus} return": g.mean(),
        }).rename_axis(name).reset_index()

    if VIX in px.columns:
        vix_prev = px[VIX].shift(1).reindex(sd.index)
        labels = [f"{lo:.0f}-{hi:.0f}" if hi < 1000 else f"{lo:.0f}+"
                  for lo, hi in zip(vix_buckets, vix_buckets[1:])]
        buckets = pd.cut(vix_prev, bins=list(vix_buckets), labels=labels, right=False)
        tables["vix"] = falls_table(buckets, "VIX the evening before")

    if "US dollar" in r.columns and "US dollar" != focus:
        usd = np.where(sd["US dollar"] > 0, "Dollar up", "Dollar down")
        tables["dollar"] = falls_table(pd.Series(usd, index=sd.index), "Same day")

    prior = px[focus].pct_change(60, fill_method=None).shift(1).reindex(sd.index)
    if prior.notna().sum() >= 9:
        terc = pd.qcut(prior, 3, labels=["Weakest third", "Middle third", "Strongest third"])
        tables["extended"] = falls_table(terc, f"{focus} return over prior 60 days")

    cofall = sd[focus] < 0
    others = [a for a in assets if a != focus]
    tables["cofall"] = pd.DataFrame([{
        "Asset": a,
        f"When {focus} also fell": sd.loc[cofall, a].mean(),
        f"When {focus} held up": sd.loc[~cofall, a].mean(),
    } for a in others])

    tables["base_rate"] = pd.DataFrame([{
        "Stress days": int(stress.sum()),
        "Stress threshold (daily equity return)": eq.quantile(quantile),
        f"{focus} fell on (stress days)": (sd[focus] < 0).mean(),
        f"{focus} fell on (all days)": (f.dropna() < 0).mean(),
    }])
    return tables


# --------------------------------------------------------------------------- #
# 6. Has the focus asset changed? Before vs after a split date
# --------------------------------------------------------------------------- #
def regime_comparison(returns: pd.DataFrame, px: pd.DataFrame, focus: str,
                      assets: list[str], quantile: float, split: str,
                      horizon: int = 20) -> pd.DataFrame:
    """Stress-day behaviour of each asset before and after ``split``.

    Stress days use one threshold for the whole sample (the worst ``quantile``
    of daily equity returns), so both periods are judged by the same yardstick.
    Also reports the average ``horizon``-day return in the worst 10% of
    ``horizon``-day equity periods (threshold also from the whole sample).
    """
    r = returns.dropna(subset=[EQUITY])
    eq = r[EQUITY]
    stress = eq <= eq.quantile(quantile)
    rh = rolling_returns(r[[EQUITY] + assets], horizon)
    bad_h = rh[EQUITY] <= rh[EQUITY].quantile(0.10)
    split_ts = pd.Timestamp(split)
    rows = []
    for name, mask in ((f"Before {split_ts:%Y}", r.index < split_ts),
                       (f"From {split_ts:%Y}", r.index >= split_ts)):
        sd = r[stress & mask]
        hb = rh[bad_h & mask]
        for a in assets:
            x = sd[a].dropna()
            if len(x) == 0:
                continue
            rows.append({
                "Period": name,
                "Asset": a,
                "Stress days": len(x),
                "Fell on (stress days)": (x < 0).mean(),
                "Average on stress days": x.mean(),
                f"Average {horizon}-day return in worst equity periods": hb[a].mean(),
                "Correlation with equity on stress days": x.corr(sd.loc[x.index, EQUITY]),
            })
    return pd.DataFrame(rows)
