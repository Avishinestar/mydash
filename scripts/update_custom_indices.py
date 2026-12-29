"""
Daily updater for the 300 Custom Indices (NSE Model A Production v2.0).

Usage:
    python scripts/update_custom_indices.py                 # Daily update (auto-rebalances on quarter-end)
    python scripts/update_custom_indices.py --rebalance     # Force immediate quarterly rebalance (Pillar 7)
    python scripts/update_custom_indices.py --skip-news     # Fast price-only update
"""

import argparse
import json
import os
import sys
import time

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from custom_indices_engine import (
    MODEL_A_PATH,
    OUTPUT_PATH,
    STATE_PATH,
    build_indices_snapshot,
    fetch_nse_history_bulk,
    initialize_rebalance_state,
    is_quarterly_rebalance_due,
    load_model_a,
    perform_quarterly_rebalance,
    populate_catalysts,
)


def _save_json_atomic(path: str, payload: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp_path, path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rebalance", action="store_true", help="Force a Model A quarterly rebalance right now")
    parser.add_argument("--no-auto-rebalance", action="store_true", help="Skip automatic quarter-end rebalance check")
    parser.add_argument("--skip-news", action="store_true", help="Skip fetching news/NSE announcements")
    parser.add_argument("--catalysts-only", action="store_true", help="Refresh only catalysts on existing snapshot")
    parser.add_argument("--period", default="15mo", help="Yahoo Finance history window (default: 15mo)")
    parser.add_argument("--max-ticker-queries", type=int, default=150, help="Max Google News ticker queries")
    args = parser.parse_args()

    t0 = time.time()
    if args.catalysts_only:
        if not os.path.exists(OUTPUT_PATH):
            print("[error] No existing snapshot found at", OUTPUT_PATH)
            return 1
        print(f"[1/2] Loading existing snapshot from {OUTPUT_PATH} ...")
        with open(OUTPUT_PATH, "r", encoding="utf-8") as f:
            snapshot = json.load(f)
        for idx in snapshot["indices"]:
            idx["catalysts"] = None
        print("[2/2] Refreshing verified catalysts (last 30d, NSE/Moneycontrol/CNBC-TV18/ET/LiveMint/BS/Reuters) ...")
        populate_catalysts(snapshot, max_ticker_queries=args.max_ticker_queries)
        _save_json_atomic(OUTPUT_PATH, snapshot)
        with_art = sum(1 for i in snapshot["indices"] if i.get("catalysts") and i["catalysts"].get("articles"))
        print(f"Done in {time.time() - t0:.1f}s! {with_art} top-mover indices matched with verified recent articles.")
        return 0
    print(f"[1/5] Loading Model A baseline from {MODEL_A_PATH} ...")
    model_a = load_model_a(MODEL_A_PATH)
    all_tickers = sorted({
        c["ticker"]
        for idx in model_a["indices"]
        for c in idx["constituents"]
        if c.get("ticker")
    })
    print(f"      {len(model_a['indices'])} indices, {len(all_tickers)} unique NSE tickers")

    print(f"[2/5] Fetching {args.period} daily prices via yfinance (.NS with .BO fallback) ...")
    close_df, source_map = fetch_nse_history_bulk(all_tickers, period=args.period, chunk_size=100, pause_sec=0.25)
    if close_df.empty:
        print("[error] No price data retrieved — aborting without overwriting cached files.")
        return 1
    bse_fb = sum(1 for v in source_map.values() if v.endswith(".BO"))
    as_of_date = close_df.index[-1].date()
    print(f"      Got {len(source_map)}/{len(all_tickers)} tickers ({bse_fb} via .BO fallback), {len(close_df)} trading days, latest={as_of_date}")

    print("[3/5] Loading/updating persistent Model A rebalance state ...")
    if os.path.exists(STATE_PATH):
        with open(STATE_PATH, "r", encoding="utf-8") as f:
            state = json.load(f)
        # Ensure any newly added index exists
        missing = [i["name"] for i in model_a["indices"] if i["name"] not in state.get("indices", {})]
        if missing:
            print(f"      Re-seeding state (missing {len(missing)} indices) ...")
            state = initialize_rebalance_state(model_a, close_df)
    else:
        print("      Initializing Model A state anchored at last completed quarter-end ...")
        state = initialize_rebalance_state(model_a, close_df)

    due = (not args.no_auto_rebalance) and is_quarterly_rebalance_due(state.get("last_rebalance_date"), as_of_date)
    if args.rebalance or due:
        reason = "Manual On-Demand Rebalance" if args.rebalance else "Scheduled Quarterly Rebalance"
        print(f"      Executing {reason} (Pillar 7 divisor continuity, 33%/62% <= 1.000000 reset) ...")
        state, reb_summary = perform_quarterly_rebalance(state, close_df, rebalance_date=as_of_date, label=reason)
        print(f"      Rebalance complete: {reb_summary['indices_capped']} capped, max continuity gap={reb_summary['max_continuity_gap_pct']}%")
    else:
        print(f"      Capping factors frozen (last rebalance: {state.get('last_rebalance_date')}). Daily drift mode.")

    _save_json_atomic(STATE_PATH, state)

    print("[4/5] Building 300 Custom Indices snapshot (1D/1W/1M/3M/1Y returns & drifted weights) ...")
    snapshot, _ = build_indices_snapshot(model_a, state, close_df, source_map)
    s = snapshot["summary"]
    print(f"      Active={s['active_indices']}/{s['total_indices']} | 1D Adv={s['advancers_1d']} Dec={s['decliners_1d']} | Drift breaches={s['drift_breaches_count']}")

    if not args.skip_news:
        print("[5/5] Fetching verified catalysts (NSE Portal, Moneycontrol, CNBC-TV18, ET, LiveMint, BS, Reuters, Screener links) ...")
        populate_catalysts(snapshot, max_ticker_queries=args.max_ticker_queries)
        with_cat = sum(1 for i in snapshot["indices"] if i.get("catalysts"))
        with_art = sum(1 for i in snapshot["indices"] if i.get("catalysts") and i["catalysts"].get("articles"))
        print(f"      Populated catalysts for {with_cat} top-mover indices ({with_art} with matched articles/filings)")
    else:
        print("[5/5] Skipping catalyst fetch (--skip-news).")

    _save_json_atomic(OUTPUT_PATH, snapshot)
    size_mb = os.path.getsize(OUTPUT_PATH) / (1024 * 1024)
    print(f"Done in {time.time() - t0:.1f}s! Saved {OUTPUT_PATH} ({size_mb:.2f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
