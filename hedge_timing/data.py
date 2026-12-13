"""Loading prices: from Yahoo Finance, from a cached CSV, or from your own file."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from .config import EQUITY, TICKERS


def download_prices(tickers: dict[str, str] = TICKERS, start: str = "2007-03-01",
                    end: str | None = None) -> pd.DataFrame:
    """Download adjusted daily closes from Yahoo Finance.

    Prices are adjusted for dividends and splits, so returns are total returns.
    Columns are renamed from tickers to the display names in ``tickers``.
    """
    import yfinance as yf  # imported here so offline use does not need it

    raw = yf.download(list(tickers.values()), start=start, end=end,
                      auto_adjust=True, progress=False)
    if raw.empty:
        raise RuntimeError("Yahoo Finance returned no data. Check your connection "
                           "or run with --prices path/to/prices.csv instead.")
    close = raw["Close"] if isinstance(raw.columns, pd.MultiIndex) else raw[["Close"]]
    names = {ticker: name for name, ticker in tickers.items()}
    close = close.rename(columns=names)
    missing = [n for n in tickers if n not in close.columns]
    if missing:
        raise RuntimeError(f"No data downloaded for: {missing}")
    return clean_prices(close[list(tickers)])


def load_prices(path: str | Path) -> pd.DataFrame:
    """Read a CSV with a date column first and one column per instrument."""
    px = pd.read_csv(path, index_col=0, parse_dates=True)
    if EQUITY not in px.columns:
        raise ValueError(f"The price file must contain a column named '{EQUITY}'.")
    return clean_prices(px)


def clean_prices(px: pd.DataFrame) -> pd.DataFrame:
    """Keep equity trading days and fill short gaps such as foreign holidays.

    Only forward-filling is used (never back-filling), so no price is ever
    taken from the future. Gaps longer than three days stay missing.
    """
    px = px.sort_index()
    px.index = pd.to_datetime(px.index).tz_localize(None)
    px.index.name = "Date"
    px = px[px[EQUITY].notna()]
    return px.ffill(limit=3)


def add_series(px: pd.DataFrame, path: str | Path, name: str) -> pd.DataFrame:
    """Add your own series, for example the NAV of a fund.

    The CSV needs a date column and one value column. Weekly or monthly NAVs
    are carried forward to the next observation; this is fine for the episode
    and depth analysis, but daily statistics on such a series are meaningless.
    """
    s = pd.read_csv(path, index_col=0, parse_dates=True).iloc[:, 0].sort_index()
    s.index = pd.to_datetime(s.index).tz_localize(None)
    aligned = s.reindex(px.index.union(s.index)).ffill().reindex(px.index)
    out = px.copy()
    out[name] = aligned
    return out


def get_prices(cache: str | Path, refresh: bool = False, start: str = "2007-03-01",
               end: str | None = None) -> pd.DataFrame:
    """Use the cached CSV if it exists, otherwise download and cache it."""
    cache = Path(cache)
    if cache.exists() and not refresh:
        return load_prices(cache)
    px = download_prices(TICKERS, start=start, end=end)
    cache.parent.mkdir(parents=True, exist_ok=True)
    px.to_csv(cache)
    return px


def daily_returns(px: pd.DataFrame) -> pd.DataFrame:
    """Simple daily returns. The VIX is a level, so it is left out."""
    from .config import VIX
    cols = [c for c in px.columns if c != VIX]
    return px[cols].pct_change(fill_method=None).iloc[1:]
