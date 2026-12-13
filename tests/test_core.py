"""Small checks that the building blocks do what they claim."""

import numpy as np
import pandas as pd
import pytest

from hedge_timing import analysis
from hedge_timing.config import EQUITY
from hedge_timing.data import clean_prices, download_prices
from hedge_timing.episodes import find_episodes, zigzag_pivots


def series(values):
    return pd.Series(values, index=pd.bdate_range("2020-01-01", periods=len(values)),
                     dtype=float)


def test_zigzag_finds_peak_and_trough():
    s = series([100, 105, 110, 100, 95, 99, 106, 112])
    pivots = zigzag_pivots(s, 0.10)
    assert pivots[0] == (2, "peak")      # 110 confirmed when price hits 95 (-13.6%)
    assert pivots[1] == (4, "trough")    # 95 confirmed when price hits 106 (+11.6%)


def test_small_dip_is_not_an_episode():
    s = series([100, 104, 97, 105, 110])          # -6.7%: below the 10% threshold
    assert find_episodes(s, 0.10) == []


def test_bear_market_rally_below_reversal_stays_one_episode():
    s = series([100, 90, 80, 85, 70, 80, 90])     # rally 80->85 is only +6%
    eps = find_episodes(s, 0.10)
    assert len(eps) == 1
    assert eps[0].depth == pytest.approx(-0.30)
    assert eps[0].length == 4


def test_ongoing_episode_is_flagged():
    s = series([100, 110, 95, 92])
    eps = find_episodes(s, 0.10)
    assert len(eps) == 1 and eps[0].ongoing


def test_protection_by_depth_reads_the_right_day():
    px = pd.DataFrame({EQUITY: [100, 94, 89, 85, 95],
                       "Gold": [50, 51, 49, 52, 50]},
                      index=pd.bdate_range("2020-01-01", periods=5))
    eps = find_episodes(px[EQUITY], 0.10)
    d = analysis.protection_by_depth(px, eps, ["Gold"], (-0.05, -0.10))
    got = d.set_index("Level")["Return since peak"]
    assert got["-5%"] == pytest.approx(0.02)    # first day at or below -5%: day 1
    assert got["-10%"] == pytest.approx(-0.02)  # first day at or below -10%: day 2
    assert got["Trough"] == pytest.approx(0.04)


def test_rolling_returns_compound_correctly():
    r = pd.DataFrame({"a": [0.10, -0.10, 0.05]})
    rr = analysis.rolling_returns(r, 2)
    assert rr["a"].iloc[1] == pytest.approx(1.1 * 0.9 - 1)
    assert rr["a"].iloc[2] == pytest.approx(0.9 * 1.05 - 1)


def test_clean_prices_never_backfills():
    px = pd.DataFrame({EQUITY: [1.0, 1.1, 1.2], "Late": [np.nan, np.nan, 5.0]},
                      index=pd.bdate_range("2020-01-01", periods=3))
    assert clean_prices(px)["Late"].isna().sum() == 2


def test_download_renames_tickers(monkeypatch):
    idx = pd.bdate_range("2020-01-01", periods=3)
    cols = pd.MultiIndex.from_product([["Close", "Open"], ["SPY", "GLD"]])
    fake = pd.DataFrame(np.ones((3, 4)), index=idx, columns=cols)
    import yfinance
    monkeypatch.setattr(yfinance, "download", lambda *a, **k: fake)
    px = download_prices({"Equity": "SPY", "Gold": "GLD"})
    assert list(px.columns) == ["Equity", "Gold"]


def test_regime_comparison_splits_periods():
    idx = pd.bdate_range("2021-12-01", periods=60)
    rng = np.random.default_rng(1)
    r = pd.DataFrame({EQUITY: rng.normal(0, 0.01, 60), "Gold": rng.normal(0, 0.01, 60)},
                     index=idx)
    out = analysis.regime_comparison(r, r, "Gold", ["Gold"], 0.2, "2022-01-01")
    assert set(out["Period"]) == {"Before 2022", "From 2022"}
    assert out["Stress days"].sum() == (r[EQUITY] <= r[EQUITY].quantile(0.2)).sum()
