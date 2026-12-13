"""Default settings for the study.

Everything that a reader might want to change lives here, so the analysis
code itself never hides an assumption.
"""

# Column names used throughout the code.
EQUITY = "Equity"  # the equity benchmark whose sell-offs define the episodes
VIX = "VIX"        # optional: used only to describe the volatility regime

# Display name -> Yahoo Finance ticker.
# All instruments are US-listed ETFs that close at 16:00 New York time, like
# SPY. Using instruments with the same closing time matters: mixing, say, a
# gold future that settles at 13:30 with an equity index that closes at 16:00
# creates artificial lead-lag effects in daily data.
TICKERS = {
    "Equity": "SPY",            # S&P 500, total return (dividends reinvested)
    "Gold": "GLD",              # physical gold
    "Silver": "SLV",            # physical silver
    "Gold miners": "GDX",       # gold mining equities
    "Long Treasuries": "TLT",   # 20+ year US Treasuries
    "Japanese yen": "FXY",      # long JPY vs USD
    "Swiss franc": "FXF",       # long CHF vs USD
    "US dollar": "UUP",         # long USD vs a basket of currencies
    "VIX": "^VIX",              # implied volatility index (level, not traded)
}

# The hedges shown in the main charts (the others appear in the tables).
CORE_HEDGES = ["Gold", "Long Treasuries", "Japanese yen", "Swiss franc", "US dollar"]

# The asset whose "liquidation" behaviour is studied in detail.
FOCUS_ASSET = "Gold"

# First date with data for every default instrument (FXY and UUP start in 2007).
START = "2007-03-01"

# An episode is a fall of at least MIN_DECLINE from a peak; it ends when the
# equity market rebounds by at least REVERSAL from its low.
MIN_DECLINE = 0.10
REVERSAL = 0.10

# Equity drawdown levels at which each hedge is evaluated.
DEPTH_LEVELS = (-0.05, -0.10, -0.15, -0.20, -0.30)

# Horizons (trading days) for the "term structure of protection".
HORIZONS = (1, 5, 20, 60)
HORIZON_QUANTILE = 0.10   # worst 10% of equity returns at each horizon

# A "stress day" is a day in the worst STRESS_QUANTILE of daily equity returns.
STRESS_QUANTILE = 0.05

# Regime split for the focus asset. Central-bank gold purchases roughly doubled
# from 2022 (World Gold Council data), which may have changed how gold behaves
# in sell-offs. The stress-day statistics are compared before and after.
SPLIT_DATE = "2022-01-01"

# VIX buckets used to describe the regime going into a stress day.
VIX_BUCKETS = (0, 20, 30, 40, 1000)

# Colours: one fixed colour per asset, the same in every chart.
# Categorical palette checked for colour-blind separation.
EQUITY_COLOR = "#3d3d3d"
COLORS = {
    "Gold": "#f2a600",
    "Long Treasuries": "#257de0",
    "Japanese yen": "#00b894",
    "Swiss franc": "#ec4647",
    "US dollar": "#008a17",
    "Silver": "#6a4ce2",
    "Gold miners": "#f47230",
}
EXTRA_COLORS = ["#6a4ce2", "#f47230", "#ee7fac", "#257de0", "#00b894"]
