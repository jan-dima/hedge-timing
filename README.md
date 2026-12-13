# When do hedges hedge?

**Timing the protection of gold, Treasuries, the yen, the Swiss franc and the US dollar during equity sell-offs (2007 to today).**

Most studies ask whether an asset is a good hedge: does it go up when equities go down?
This project asks a more practical question: **when** does it start to protect?

The question matters because a hedge that pays off at the end of a sell-off is not the same as a hedge that pays off in the first days. Gold is the classic example. Over a full crisis it has often protected portfolios. But in the most acute days, as in October 2008 or March 2020, it was sold together with everything else, because investors facing margin calls sell what is liquid. In those two crashes the liquidation came at the climax, close to the equity low, exactly when protection was needed most. A portfolio built around gold therefore has a window of vulnerability. This project measures that window and asks what protected during it.

All data is public and the whole study runs with one command.

## What the study does

| # | Analysis | Question it answers |
|---|---|---|
| 1 | **Episodes** | When did the equity market fall by 10% or more? (peak-to-trough, zigzag filter) |
| 2 | **Day-by-day paths** | What did each hedge do, day by day, in the deepest sell-off of each crisis? |
| 3 | **Protection by depth** | Where did each hedge stand when equities were down 5%, 10%, 15%... and at the low? |
| 4 | **Protection by horizon** | In the worst 10% of equity periods, does the hedge help over 1 day, 1 week, 1 month, 3 months? |
| 5 | **Stress days** | On the worst 5% of equity days, how often does gold fall too? Does it depend on the VIX, on the dollar, on how far gold had run up before? What protected when gold did not? |
| 6 | **Convexity** | Does the asset gain from large equity moves in either direction (a convex, "antifragile" payoff)? |
| 7 | **Before vs after 2022** | Central-bank gold buying roughly doubled from 2022. Has gold been sold less often on the worst equity days since then? |

## Results (data to December 2026)

17 equity sell-offs of at least 10% since 2007, including one still under way since October 2026.

![Episodes](output/figures/1_episodes.png)

**1. Gold is a slow hedge.** In the worst 10% of equity days gold returned on average -0.1%; in the worst 10% of 3-month periods, +4.7%. On average, long Treasuries were the best protection at every horizon. The Swiss franc, measured in US dollars, did not protect.

![Protection by horizon](output/figures/4_protection_by_horizon.png)

**2. Gold is often sold close to the climax.** Gold fell 5% or more at some point in 10 of the 17 episodes, and its worst point came at a median of 75% of the way from the equity peak to the equity low. On the worst 5% of equity days gold fell 57% of the time, against 47% on all days.

![Episode paths](output/figures/2_episode_paths.png)

**3. Since 2022 the classic hedges have protected less.** On stress days since 2022, gold fell 69% of the time (54% before). Its average return in the worst one-month equity periods went from +2.3% to -1.4%, and long Treasuries went from +3.5% to -3.0%. Only the US dollar held up (+1.3% before, +1.4% after). With 49 stress days since 2022, this is a first indication, not a proof.

![Gold on stress days](output/figures/5_focus_on_stress_days.png)

All tables are in [`output/report.md`](output/report.md).

## Quick start

```bash
git clone <this repo>
cd hedge-timing
pip install -r requirements.txt
python run_analysis.py
```

The first run downloads daily prices from Yahoo Finance and caches them in `data/prices.csv`.
Results are written to:

- `output/report.md`: all tables, charts and a list of key findings computed from the numbers
- `output/figures/`: the charts
- `output/tables/`: every table as CSV

Useful options:

```bash
python run_analysis.py --refresh                  # download the latest data again
python run_analysis.py --min-decline 0.15         # only sell-offs of 15% or more
python run_analysis.py --focus "Long Treasuries"  # study another asset in detail
python run_analysis.py --prices my_prices.csv     # use your own price file
python run_analysis.py --extra "My fund=nav.csv"  # add a fund NAV and see it in every analysis
python run_analysis.py --split 2020-01-01         # change the before/after date
```

The `--extra` option adds any series, for example the NAV of a fund, and runs it through the same analysis next to the standard hedges. Weekly NAVs work for the episode and depth analyses. The daily statistics need daily data.

## Data

| Series | Instrument | Why this one |
|---|---|---|
| Equity | SPY (S&P 500, total return) | the market whose sell-offs define the episodes |
| Gold, Silver | GLD, SLV | physical metal |
| Gold miners | GDX | equity exposure to gold |
| Long Treasuries | TLT | duration, the traditional hedge |
| Japanese yen, Swiss franc | FXY, FXF | the two classic "safe-haven" currencies |
| US dollar | UUP | the funding currency that tends to rise in a scramble for liquidity |
| VIX | ^VIX | regime indicator only (not traded) |

All instruments are US-listed and close at 16:00 New York time. This matters: mixing a gold future that settles at 13:30 with an equity index that closes at 16:00 would create artificial lead-lag effects in daily data. Returns are total returns in US dollars. The sample starts in March 2007, when all ETFs exist.

## Method notes

- **Episodes** use a zigzag filter. An episode starts at a peak and ends at a low that is confirmed by a 10% rebound. A bear market with small rallies counts as one episode; two sell-offs separated by a real recovery count as two. This uses hindsight, which is fine for describing history but means it is not a trading signal.
- **Protection by depth** records each hedge's return since the equity peak on the first day equities reach each drawdown level. Deeper levels are reached by fewer episodes. The chart shows only levels reached by at least 5 episodes; the table shows all of them with the count.
- **Protection by horizon** uses overlapping windows (one per day). The averages are meaningful but the observations are not independent, so no significance tests are reported. The chart shows each hedge's return in bad periods minus its own average over all periods, so that a strong trend (gold since 2019, for example) is not mistaken for protection.
- **Convexity** is a weekly regression `asset = a + b*m + c*m^2` with Newey-West standard errors. A positive and significant `c` is the simplest numerical reading of Taleb's antifragility.
- Tests for the building blocks are in `tests/` (`python -m pytest`).

## Limits

- About 15 to 20 episodes since 2007: enough to describe patterns, not to estimate precise probabilities or to build a trading rule. The 2008 crisis contributes several episodes.
- ETFs carry fees and small tracking differences. FXY and FXF reflect spot currency moves plus a small interest component.
- Everything is in US dollars. For a Swiss-franc-based investor the picture for gold and the franc changes and should be recomputed in CHF.

## Possible next steps

1. Recompute everything in CHF for a Swiss investor.
2. Option-based protection: price simple put and collar strategies on equities and gold from implied volatility (VIX, GVZ) and compare cost in quiet years with payoff in crises.
3. Test a simple overlay designed only for the vulnerable window (for example, a yen or Treasury position switched on when the VIX jumps) and measure how much of gold's early drawdown it would have offset, net of its cost in normal times.
4. Run real portfolios or fund NAVs through the same framework with `--extra`.

## Author

Jan Díaz Mangas, MSc Financial Engineering, EPFL. Feedback is very welcome.

## License

MIT
