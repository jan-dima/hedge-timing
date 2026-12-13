"""Finding equity sell-off episodes.

An episode starts at a market peak and ends at the following low. The low is
confirmed only once the market has rebounded by a set amount (10% by default),
so a bear market interrupted by a small rally counts as one episode, while two
sell-offs separated by a real recovery count as two.

This is the classic "zigzag" swing filter. It uses hindsight (a low is only
known to be a low after the rebound), which is fine here: the goal is to
describe what happened during sell-offs, not to trade them in real time.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Episode:
    peak: pd.Timestamp
    trough: pd.Timestamp
    depth: float          # equity return from peak to trough, e.g. -0.34
    length: int           # trading days from peak to trough
    ongoing: bool = False  # True if the market has not yet rebounded enough

    @property
    def label(self) -> str:
        return f"{self.peak:%b %Y}" + (" (ongoing)" if self.ongoing else "")


def zigzag_pivots(prices: pd.Series, reversal: float) -> list[tuple[int, str]]:
    """Return alternating peaks and troughs as (position, kind) pairs.

    A peak is confirmed when the price falls ``reversal`` below it; a trough is
    confirmed when the price rises ``reversal`` above it. The last extreme,
    not yet confirmed, is returned with kind 'peak?' or 'trough?'.
    """
    v = prices.to_numpy(dtype=float)
    if len(v) < 2:
        return []
    pivots: list[tuple[int, str]] = []
    trend = None          # 'up' = searching for a peak, 'down' = for a trough
    hi = lo = ext = 0
    for i in range(1, len(v)):
        if trend is None:
            hi = i if v[i] > v[hi] else hi
            lo = i if v[i] < v[lo] else lo
            if v[i] <= v[hi] * (1 - reversal):
                pivots.append((hi, "peak"))
                trend, ext = "down", i
            elif v[i] >= v[lo] * (1 + reversal):
                pivots.append((lo, "trough"))
                trend, ext = "up", i
        elif trend == "up":
            if v[i] >= v[ext]:
                ext = i
            elif v[i] <= v[ext] * (1 - reversal):
                pivots.append((ext, "peak"))
                trend, ext = "down", i
        else:
            if v[i] <= v[ext]:
                ext = i
            elif v[i] >= v[ext] * (1 + reversal):
                pivots.append((ext, "trough"))
                trend, ext = "up", i
    if trend == "down":
        pivots.append((ext, "trough?"))
    elif trend == "up":
        pivots.append((ext, "peak?"))
    return pivots


def find_episodes(prices: pd.Series, min_decline: float = 0.10,
                  reversal: float | None = None) -> list[Episode]:
    """Equity sell-offs of at least ``min_decline`` from peak to trough."""
    prices = prices.dropna()
    reversal = min_decline if reversal is None else reversal
    pivots = zigzag_pivots(prices, reversal)
    episodes = []
    for (i, kind), (j, next_kind) in zip(pivots, pivots[1:]):
        if kind != "peak" or not next_kind.startswith("trough"):
            continue
        depth = prices.iloc[j] / prices.iloc[i] - 1
        if depth <= -min_decline:
            episodes.append(Episode(peak=prices.index[i], trough=prices.index[j],
                                    depth=float(depth), length=int(j - i),
                                    ongoing=next_kind.endswith("?")))
    return episodes


def drawdown(prices: pd.Series) -> pd.Series:
    """Fall from the running maximum (0 at a new high, negative otherwise)."""
    return prices / prices.cummax() - 1


def episodes_table(episodes: list[Episode]) -> pd.DataFrame:
    return pd.DataFrame([{
        "Episode": e.label,
        "Peak": e.peak.date(),
        "Trough": e.trough.date(),
        "Equity fall": e.depth,
        "Trading days": e.length,
    } for e in episodes])


def in_episode_mask(index: pd.DatetimeIndex, episodes: list[Episode]) -> np.ndarray:
    mask = np.zeros(len(index), dtype=bool)
    for e in episodes:
        mask |= (index >= e.peak) & (index <= e.trough)
    return mask
