# SPEC — Custom Indices Tab (NSE Model A Production v2.0)

Status: FINALIZED

## Source of Truth
- Excel Workbook: `C:\Users\COPA1\Downloads\India_300_Custom_Indices_ModelA_NSE_Production_v2.xlsx`
  - Normalized repo snapshot: `data/custom_indices_model_a.json` (300 indices, 3,333 constituent mappings, 1,359 unique NSE tickers, 268 unique F&O tickers)
  - Sheets analyzed: `Executive Dashboard`, `300 Indices Summary`, `Model A Constituents`, `F&O Derivatives Directory`, `Methodology & Guide`

## Methodology Requirements (100% NSE Model A Compliant)
1. **Free-Float Market Cap (6-decimal IWF)**: `FF MCap = Full MCap * IWF` (`IWF` rounded to 6 decimals).
2. **Raw Free-Float Weight**: `Raw Weight = Stock FF MCap / Index Total FF MCap`.
3. **NSE 33% / 62% Capping Rule (`N >= 5`)**: Single stock `<= 33.00%` AND Top 3 combined `<= 62.00%`, iteratively enforced with excess weight redistributed proportionally to uncapped constituents.
4. **Capping Factor Convention**: Strictly `<= 1.000000` (uncapped = `1.000000`, capped leaders `< 1.000000`).
5. **Niche Index Edge Cases (`N < 5`)**: `0` -> Unlisted (`Securitisation`); `1` -> `100%`; `2` -> `50%` max; `3` -> `40%` max; `4` -> `33%` max.
6. **Base Divisor & Live Index Engine**: `Base Divisor = Base Capped FF MCap / 1000`; `Live Index = Live Capped FF MCap / Base Divisor`.
7. **Pillar 7 Continuity Formula**: `New Divisor = Old Divisor * (Post-Change Capped FF MCap / Pre-Change Capped FF MCap)` — zero artificial gap on rebalance/corporate actions.
8. **Daily Tracking vs. Scheduled Quarterly Rebalance**:
   - **Daily**: Update daily NSE prices for all unique tickers; capping factors stay frozen between rebalances; weights drift naturally; index levels & multi-timeframe returns (`1D`, `1W`, `1M`, `3M`, `1Y`) update daily.
   - **Scheduled Quarterly Rebalance** (Mar 31 / Jun 30 / Sep 30 / Dec 31 or manual/on-demand trigger): Refresh free-float MCaps, re-solve capping factors (`<= 1.000000`) resetting all 300 indices cleanly back to NSE `33% / 62%` (or `N < 5`) limits, apply Pillar 7 divisor adjustment, and log the rebalance event in `rebalance_history`.

## Portal UI Requirements (`Custom Indices` Tab in `pro_dashboard.py`)
Two separate parts on the `"Custom Indices"` tab:
- **Part 1 — Index Movers & Reliable Catalysts**
  - Timeframe selector: `Daily (1D)`, `Weekly (1W)`, `Monthly (1M)`, `Quarterly (3M)`, `Yearly (1Y)` (all 5 return columns visible in both tables).
  - **Table 2 (Top 15 Gainer Indices)**: Top 15 indices for the selected timeframe with valid reasons / insights and clickable links from reliable sources.
  - **Table 3 (Top 15 Loser Indices)**: Bottom 15 indices for the selected timeframe with valid reasons / insights and clickable links from reliable sources.
  - **Reliable Sources**: NSE Portal (`nseindia.com` announcements/filings), Moneycontrol News, Screener.in Portal, CNBC-TV18, and other popular sources (Economic Times, LiveMint, Business Standard, Reuters India, Yahoo Finance). Zero hallucinated reasons — every insight is backed by fetched articles/filings or explicit constituent-return attribution + Screener/NSE links.
  - Optional collapsible directory showing all 300 indices, Model A capping compliance, drift, F&O depth, and rebalance history / on-demand quarterly rebalance control.
- **Part 2 — Per-Index Stock Performers (All 300 Custom Indices)**
  - Search/filter controls: Sector (Tier 2), Classification Wave, F&O tier, Index/Ticker search, and return sort timeframe (`1W`/`1M`/`3M`/`1Y`).
  - **Table 4 (Top 5 Performing Stocks per Custom Index)**: Weekly (`1W`), Monthly (`1M`), Quarterly (`3M`), and Yearly (`1Y`) returns for top 5 stocks of each custom index (+ CSV export).
  - **Table 5 (Top 3 Loser Stocks per Custom Index)**: Weekly (`1W`), Monthly (`1M`), Quarterly (`3M`), and Yearly (`1Y`) returns for bottom 3 stocks of each custom index (+ CSV export).
  - Interactive Single-Index Deep-Dive viewer with Plotly weight/return chart, Base vs Live drifted weights, Capping Factor `<= 1.000000`, Divisor, and F&O badge.

## Automation & Files
- `data/custom_indices_model_a.json`: Normalized Excel baseline
- `data/custom_indices_rebalance_state.json`: Persistent Model A rebalance state + history
- `data/custom_indices_data.json`: Pre-computed daily market snapshot, returns, & verified catalysts
- `scripts/extract_model_a_excel.py`: One-time / repeatable workbook extractor
- `custom_indices_engine.py`: Core NSE Model A engine, solver, fetcher, catalyst engine
- `scripts/update_custom_indices.py`: CLI daily updater (`--rebalance`, `--skip-news`, etc.)
- `.github/workflows/update_custom_indices.yml`: Weekday post-market (~4:30 PM IST / 11:00 UTC) job with automatic quarter-end rebalance detection
- `pro_dashboard.py`: New `"📊 Custom Indices"` tab
- `tests/test_custom_indices_engine.py`: Empirical math & continuity tests
