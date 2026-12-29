# ROADMAP — Custom Indices

- **Phase 1**: Extract `Production_v2.xlsx` to `data/custom_indices_model_a.json` & verify workbook integrity.
- **Phase 2**: Implement `custom_indices_engine.py` (6-dec IWF, iterative NSE 33%/62% capping solver `<= 1.000000`, N<5 edge cases, Pillar 7 divisor continuity, daily drift, quarterly rebalance, 1D/1W/1M/3M/1Y returns, multi-source catalyst engine).
- **Phase 3**: Implement `scripts/update_custom_indices.py` and run live ingestion for all 1,359 NSE tickers + catalysts to populate `data/custom_indices_rebalance_state.json` and `data/custom_indices_data.json`.
- **Phase 4**: Add `"📊 Custom Indices"` tab (Part 1: Top 15 Gainers & Top 15 Losers across 1D/1W/1M/3M/1Y + catalysts; Part 2: Top 5 Gainers & Top 3 Losers per custom index + drill-down & rebalance audit) to `pro_dashboard.py`.
- **Phase 5**: Add `.github/workflows/update_custom_indices.yml` daily post-market schedule with quarterly rebalance trigger.
- **Phase 6**: Run unit tests, empirical data validation, Streamlit smoke/UI check, and commit cleanly.
