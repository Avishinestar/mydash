"""
NSE Model A Production v2.0 Engine for 300 Custom Indices.

Implements:
- 6-decimal IWF free-float market cap calculation
- Exact NSE 33% / 62% capping solver (N >= 5) and N < 5 niche limits
- Strictly <= 1.000000 capping factor convention
- Base Divisor = Base Capped FF MCap / 1000
- Pillar 7 continuity divisor adjustment: New Divisor = Old Divisor * (Post / Pre)
- Daily live price-drift tracking (capping factors frozen between rebalances)
- Scheduled quarterly rebalancing (Mar 31, Jun 30, Sep 30, Dec 31 or on-demand)
- Multi-timeframe returns (1D, 1W, 1M, 3M, 1Y) at both index and constituent levels
- Multi-source reliable catalyst fetcher: NSE Portal, Moneycontrol, CNBC-TV18,
  Screener.in, Economic Times, LiveMint, Business Standard, Reuters India
"""

from __future__ import annotations

import calendar
import html
import json
import math
import os
import re
import ssl
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import feedparser
import numpy as np
import pandas as pd

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(ROOT_DIR, "data")
MODEL_A_PATH = os.path.join(DATA_DIR, "custom_indices_model_a.json")
STATE_PATH = os.path.join(DATA_DIR, "custom_indices_rebalance_state.json")
OUTPUT_PATH = os.path.join(DATA_DIR, "custom_indices_data.json")

BASE_INDEX_VALUE = 1000.0
TIMEFRAME_TRADING_DAYS = {
    "1D": 1,
    "1W": 5,
    "1M": 21,
    "3M": 63,
    "1Y": 252,
}
STOCK_TIMEFRAMES = ("1W", "1M", "3M", "1Y")
ALL_TIMEFRAMES = ("1D", "1W", "1M", "3M", "1Y")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

GENERAL_RSS_SOURCES = [
    ("Economic Times", "https://economictimes.indiatimes.com/markets/rssfeeds/2146842.cms"),
    ("Economic Times", "https://economictimes.indiatimes.com/markets/stocks/earnings/rssfeeds/514120.cms"),
    ("Economic Times", "https://economictimes.indiatimes.com/industry/rssfeeds/13352306.cms"),
    ("Economic Times", "https://economictimes.indiatimes.com/news/economy/macro-economy/rssfeeds/1373380680.cms"),
    ("Moneycontrol", "https://www.moneycontrol.com/rss/marketreports.xml"),
    ("Moneycontrol", "https://www.moneycontrol.com/rss/buzzingstocks.xml"),
    ("Moneycontrol", "https://www.moneycontrol.com/rss/latestnews.xml"),
    ("CNBC-TV18", "https://www.cnbctv18.com/commonfeeds/v1/cne/rss/market.xml"),
    ("CNBC-TV18", "https://www.cnbctv18.com/commonfeeds/v1/cne/rss/business.xml"),
    ("LiveMint", "https://www.livemint.com/rss/markets"),
    ("Business Standard", "https://www.business-standard.com/rss/markets-106.rss"),
    ("Reuters", "https://news.google.com/rss/search?q=site:reuters.com+India+stocks+OR+markets+when:7d&hl=en-IN&gl=IN&ceid=IN:en"),
]

# Verified NSE->Yahoo Finance symbol overrides & BSE fallbacks for renamed/migrated tickers
YF_TICKER_OVERRIDES: Dict[str, str] = {
    "ABCL": "ABCAPITAL.NS",
    "ADITYAVIS": "AVL.NS",
    "ADORWELD": "ADOR.NS",
    "ALLIEDBL": "ABDL.NS",
    "ALLSEC": "ALLDIGI.NS",
    "ANUPAMRAS": "ANURAS.NS",
    "ASIANGRAN": "ASIANTILES.NS",
    "BANNARISUG": "BANARISUG.NS",
    "BERGERPAINT": "BERGEPAINT.NS",
    "BHARATBIJ": "BBL.NS",
    "BOMBAYBURM": "BBTC.NS",
    "BOMBAYDYE": "BOMDYEING.NS",
    "BRIGHTCOM": "BCG.NS",
    "CAPRI": "CGCL.NS",
    "CEAT": "CEATLTD.NS",
    "CENTURYTEX": "ABREL.NS",
    "CHAMANLAL": "CLSEL.NS",
    "DHAMPURBIO": "DBOL.NS",
    "DRAGARWAL": "AGARWALEYE.NS",
    "DWARIKESH": "DWARKESH.NS",
    "EIHASSOC": "EIHAHOTELS.NS",
    "EMSLTD": "EMSLIMITED.NS",
    "ENTEROHC": "ENTERO.NS",
    "GMDC": "GMDCLTD.NS",
    "GMRPOWER": "GMRP&UI.NS",
    "HIL": "BIRLANU.NS",
    "HIMADRI": "HSCL.NS",
    "HPCL": "HINDPETRO.NS",
    "IBREALEST": "EMBDL.NS",
    "ITDCEM": "CEMPRO.NS",
    "KAVERI": "KSCL.NS",
    "KEYSTONE": "RUSTOMJEE.NS",
    "KHAITAN": "KHAICHEM.NS",
    "KRNHEAT": "KRN.NS",
    "LTIM": "LTM.NS",
    "MACROTECH": "LODHA.NS",
    "MAHINDHOLI": "MHRIL.NS",
    "MUSICBROAD": "RADIOCITY.NS",
    "NMDCSTEEL": "NSLNISP.NS",
    "NRAGARWAL": "NRAIL.NS",
    "ORIENTAROM": "OAL.NS",
    "ORIENTGREEN": "GREENPOWER.NS",
    "PEARLGLOBAL": "PGIL.NS",
    "PIRAMALPHR": "PPLPHARMA.NS",
    "PONDYOXIDE": "POCL.NS",
    "RAMKRISHNA": "RKFORGE.NS",
    "RATTANINDIA": "RTNINDIA.NS",
    "SAISILKS": "KALAMANDIR.NS",
    "SHEELAFOAM": "SFL.NS",
    "SHILCHAR": "SHILCTECH.BO",
    "SMLISUZU": "SMLMAH.NS",
    "STYLBAAZAR": "STYLEBAAZA.NS",
    "SUVENPHAR": "COHANCE.NS",
    "SWANENERGY": "SWANCORP.NS",
    "TANFACIND": "TANFACIND.BO",
    "TATAMOTORS": "TMPV.NS",
    "TDPS": "TDPOWERSYS.NS",
    "THIRUMALAI": "TIRUMALCHM.NS",
    "TIDEWATER": "VEEDOL.NS",
    "TIPSINDLTD": "TIPSMUSIC.NS",
    "ULTRATECH": "ULTRACEMCO.NS",
    "UNICOMMERCE": "UNIECOM.NS",
    "UTISAMC": "UTIAMC.NS",
    "VEDANTFASH": "MANYAVAR.NS",
    "WEBSOL": "WEBELSOLAR.NS",
    "ZACL": "ZUARI.NS",
}


def _sanitize_price_series(s: pd.Series, max_daily_ratio: float = 3.0) -> pd.Series:
    """
    Mask corrupted pre-jump historical ticks (e.g. ticker migration / unadjusted split
    causing >3x single-day jumps) so index levels and returns remain continuous.
    Scans backward from the latest valid price.
    """
    valid = s.dropna()
    if len(valid) < 2:
        return s
    vals = valid.to_numpy(dtype=float)
    idxs = valid.index
    cut_pos = -1
    for j in range(len(vals) - 1, 0, -1):
        prev_v, curr_v = vals[j - 1], vals[j]
        if prev_v <= 0 or curr_v <= 0:
            cut_pos = j - 1
            break
        ratio = curr_v / prev_v
        if ratio > max_daily_ratio or ratio < (1.0 / max_daily_ratio):
            cut_pos = j - 1
            break
    if cut_pos >= 0:
        out = s.copy()
        out.loc[idxs[: cut_pos + 1]] = np.nan
        return out
    return s


def _has_corrupt_jump(s: pd.Series, max_daily_ratio: float = 3.0) -> bool:
    valid = s.dropna()
    if len(valid) < 2:
        return False
    vals = valid.to_numpy(dtype=float)
    for j in range(1, len(vals)):
        if vals[j - 1] <= 0 or vals[j] <= 0:
            return True
        ratio = vals[j] / vals[j - 1]
        if ratio > max_daily_ratio or ratio < (1.0 / max_daily_ratio):
            return True
    return False


# ---------------------------------------------------------------------------
# 1. NSE Model A Capping Solver (strictly <= 1.000000) & Pillar 7 Divisor
# ---------------------------------------------------------------------------

def _single_cap_weights(mcaps: np.ndarray, cap: float) -> np.ndarray:
    """Iteratively cap single weights at `cap` and redistribute proportionally."""
    n = len(mcaps)
    if n == 0:
        return np.array([], dtype=float)
    total = float(mcaps.sum())
    if total <= 0:
        return np.full(n, 1.0 / n, dtype=float)
    w = mcaps.astype(float) / total
    capped = np.zeros(n, dtype=bool)
    for _ in range(n + 5):
        over = (~capped) & (w > cap + 1e-12)
        if not np.any(over):
            break
        capped[over] = True
        w[capped] = cap
        remaining_weight = 1.0 - float(w[capped].sum())
        free = ~capped
        if not np.any(free) or remaining_weight <= 0:
            break
        free_sum = float(mcaps[free].sum())
        if free_sum <= 0:
            w[free] = remaining_weight / int(free.sum())
        else:
            w[free] = remaining_weight * (mcaps[free] / free_sum)
    s = float(w.sum())
    if s > 0:
        w /= s
    return w


def solve_model_a_capping(ff_mcaps: List[float]) -> Dict[str, Any]:
    """
    Solve NSE Model A capping strictly matching Production_v2.xlsx convention:
    - N = 0: Unlisted (0 Stocks)
    - N = 1: Monopoly (1 Stock - 100%)
    - N = 2: Single <= 50%
    - N = 3: Single <= 40%
    - N = 4: Single <= 33%
    - N >= 5: Single <= 33% AND Top-3 combined <= 62%;
              any tail stock lifted above #3 is capped at #3's weight.
    - All Capping Factors satisfy 0 < cf <= 1.000000 (uncapped == 1.000000).
    """
    n = len(ff_mcaps)
    if n == 0:
        return {
            "raw_weights": [],
            "capped_weights": [],
            "capping_factors": [],
            "capped_ff_mcaps": [],
            "top1_raw": 0.0,
            "top1_capped": 0.0,
            "top3_capped": 0.0,
            "capping_status": "Unlisted (0 Stocks)",
        }

    arr = np.array([max(0.0, float(x)) for x in ff_mcaps], dtype=float)
    total = float(arr.sum())
    if total <= 0:
        arr = np.ones(n, dtype=float)
        total = float(n)

    order = np.argsort(-arr, kind="mergesort")
    m = arr[order]
    raw_sorted = m / total
    w = raw_sorted.copy()

    was_capped = False
    if n == 1:
        status = "Monopoly (1 Stock - 100%)"
    elif n == 2:
        if raw_sorted[0] > 0.50 + 1e-6:
            w = _single_cap_weights(m, 0.50)
            was_capped = True
            status = "Duopoly Cap (50% Max)"
        else:
            status = "Duopoly (Within 50% Limit)"
    elif n == 3:
        if raw_sorted[0] > 0.40 + 1e-6:
            w = _single_cap_weights(m, 0.40)
            was_capped = True
            status = "3-Stock Cap (40% Max)"
        else:
            status = "3-Stock (Within Limits)"
    elif n == 4:
        if raw_sorted[0] > 0.33 + 1e-6:
            w = _single_cap_weights(m, 0.33)
            was_capped = True
            status = "4-Stock Cap (33% Max)"
        else:
            status = "4-Stock (Within 33% Limit)"
    else:
        # Step 1: Single-stock cap <= 33%
        if w[0] > 0.33 + 1e-6:
            w = _single_cap_weights(m, 0.33)
            was_capped = True

        # Step 2: Top-3 combined <= 62%, keeping tail <= w[2] (matches Production_v2.xlsx)
        if float(w[:3].sum()) > 0.62 + 1e-6:
            was_capped = True
            scale = 0.62 / float(w[:3].sum())
            w[:3] *= scale
            cap_tail = float(w[2])
            tail_budget = 0.38
            tail_m = m[3:].copy()
            k = len(tail_m)
            # Redistribute 38% proportionally to tail, capping any stock at cap_tail (w[2])
            if cap_tail * k < tail_budget - 1e-12:
                # Set top-3 equally to 62%/3 and distribute 38% across tail (capped at 62%/3)
                w[:3] = 0.62 / 3.0
                cap_tail = float(w[2])
            tail_w = np.zeros(k, dtype=float)
            locked = np.zeros(k, dtype=bool)
            for _ in range(k + 5):
                free = ~locked
                rem = tail_budget - float(tail_w[locked].sum())
                free_sum = float(tail_m[free].sum())
                if not np.any(free) or rem <= 0:
                    break
                if free_sum <= 0:
                    tail_w[free] = rem / int(free.sum())
                else:
                    tail_w[free] = rem * (tail_m[free] / free_sum)
                over = free & (tail_w > cap_tail + 1e-12)
                if not np.any(over):
                    break
                locked[over] = True
                tail_w[locked] = cap_tail
            w[3:] = tail_w
            # Final safeguard if floating precision nudged top3 above 0.62 or single above 0.33
            if float(w.sum()) > 0:
                w /= float(w.sum())

        status = "NSE 33%/62% Capped" if was_capped else "Within NSE 33%/62% Limits"

    # Compute capping factors strictly <= 1.000000 (uncapped == 1.000000)
    ratios = np.where(m > 0, w / m, 0.0)
    max_ratio = float(ratios.max()) if n > 0 else 1.0
    if max_ratio > 0:
        cf_sorted = np.clip(ratios / max_ratio, 0.0, 1.0)
    else:
        cf_sorted = np.ones(n, dtype=float)

    # Round capping factors to 6 decimals and recompute exact capped FF MCap & weights
    cf_sorted = np.round(cf_sorted, 6)
    cf_sorted = np.minimum(cf_sorted, 1.0)
    # Guarantee positive factor for active positive-mcap constituents
    cf_sorted = np.where((m > 0) & (cf_sorted <= 0.0), 1e-6, cf_sorted)

    capped_ff_sorted = m * cf_sorted
    capped_sum = float(capped_ff_sorted.sum())
    capped_w_sorted = capped_ff_sorted / capped_sum if capped_sum > 0 else raw_sorted

    # Scatter back to original input order
    raw_out = np.zeros(n, dtype=float)
    cap_w_out = np.zeros(n, dtype=float)
    cf_out = np.zeros(n, dtype=float)
    cap_ff_out = np.zeros(n, dtype=float)
    raw_out[order] = raw_sorted
    cap_w_out[order] = capped_w_sorted
    cf_out[order] = cf_sorted
    cap_ff_out[order] = capped_ff_sorted

    w_desc = np.sort(cap_w_out)[::-1]
    return {
        "raw_weights": [round(float(x), 6) for x in raw_out],
        "capped_weights": [round(float(x), 6) for x in cap_w_out],
        "capping_factors": [round(float(x), 6) for x in cf_out],
        "capped_ff_mcaps": [round(float(x), 4) for x in cap_ff_out],
        "top1_raw": round(float(np.max(raw_out)), 6),
        "top1_capped": round(float(w_desc[0]), 6),
        "top3_capped": round(float(w_desc[:3].sum()), 6),
        "capping_status": status,
    }


def adjust_divisor_pillar7(
    old_divisor: float,
    pre_change_capped_mcap: float,
    post_change_capped_mcap: float,
) -> float:
    """Pillar 7 Continuity Formula: New Divisor = Old Divisor * (Post / Pre)."""
    if old_divisor <= 0 or pre_change_capped_mcap <= 0:
        return post_change_capped_mcap / BASE_INDEX_VALUE if post_change_capped_mcap > 0 else 0.0
    return old_divisor * (post_change_capped_mcap / pre_change_capped_mcap)


# ---------------------------------------------------------------------------
# 2. Quarterly Rebalance Schedule Helpers
# ---------------------------------------------------------------------------

def _last_weekday_of_month(year: int, month: int) -> date:
    last_day = calendar.monthrange(year, month)[1]
    d = date(year, month, last_day)
    while d.weekday() >= 5:  # Sat=5, Sun=6
        d -= timedelta(days=1)
    return d


def last_completed_quarter_end(ref_date: date) -> date:
    """Return the most recent quarterly rebalance date <= ref_date."""
    q_ends = [
        _last_weekday_of_month(ref_date.year - 1, 12),
        _last_weekday_of_month(ref_date.year, 3),
        _last_weekday_of_month(ref_date.year, 6),
        _last_weekday_of_month(ref_date.year, 9),
        _last_weekday_of_month(ref_date.year, 12),
    ]
    past = [d for d in q_ends if d <= ref_date]
    return max(past)


def next_quarterly_rebalance_date(ref_date: date) -> date:
    """Return the next upcoming quarterly rebalance date > ref_date."""
    q_ends = [
        _last_weekday_of_month(ref_date.year, 3),
        _last_weekday_of_month(ref_date.year, 6),
        _last_weekday_of_month(ref_date.year, 9),
        _last_weekday_of_month(ref_date.year, 12),
        _last_weekday_of_month(ref_date.year + 1, 3),
    ]
    future = [d for d in q_ends if d > ref_date]
    return min(future)


def is_quarterly_rebalance_due(last_rebalance_iso: Optional[str], as_of: date) -> bool:
    """True if a quarter-end date has passed since last_rebalance_iso."""
    latest_qe = last_completed_quarter_end(as_of)
    if not last_rebalance_iso:
        return True
    try:
        last_d = date.fromisoformat(last_rebalance_iso[:10])
    except ValueError:
        return True
    return last_d < latest_qe


# ---------------------------------------------------------------------------
# 3. Live Price History Fetcher (Yahoo Finance .NS with .BO fallback)
# ---------------------------------------------------------------------------

def _extract_close_frame(raw_df: pd.DataFrame, syms: List[str]) -> pd.DataFrame:
    if raw_df is None or raw_df.empty:
        return pd.DataFrame()
    if isinstance(raw_df.columns, pd.MultiIndex):
        if "Close" in raw_df.columns.get_level_values(0):
            close = raw_df["Close"].copy()
        elif "Adj Close" in raw_df.columns.get_level_values(0):
            close = raw_df["Adj Close"].copy()
        else:
            return pd.DataFrame()
    else:
        col = "Close" if "Close" in raw_df.columns else ("Adj Close" if "Adj Close" in raw_df.columns else None)
        if not col:
            return pd.DataFrame()
        close = raw_df[[col]].copy()
        close.columns = [syms[0]]
    close.index = pd.to_datetime(close.index).tz_localize(None).normalize()
    close = close.groupby(close.index).last().sort_index()
    return close


def fetch_nse_history_bulk(
    tickers: List[str],
    period: str = "15mo",
    chunk_size: int = 100,
    pause_sec: float = 0.25,
    try_bse_fallback: bool = True,
) -> Tuple[pd.DataFrame, Dict[str, str]]:
    """
    Download split/dividend-adjusted daily Close history for all NSE tickers.
    Returns (close_df keyed by NSE ticker, source_map ticker -> yahoo_symbol).
    """
    import yfinance as yf

    clean_tickers = sorted({t.strip().upper() for t in tickers if t and t.strip()})
    frames: List[pd.DataFrame] = []
    source_map: Dict[str, str] = {}
    failed: List[str] = []

    for i in range(0, len(clean_tickers), chunk_size):
        batch = clean_tickers[i : i + chunk_size]
        sym_to_tickers: Dict[str, List[str]] = {}
        for t in batch:
            ysym = YF_TICKER_OVERRIDES.get(t, f"{t}.NS")
            sym_to_tickers.setdefault(ysym, []).append(t)
        yf_syms = sorted(sym_to_tickers.keys())
        try:
            raw = yf.download(
                yf_syms,
                period=period,
                auto_adjust=True,
                progress=False,
                threads=True,
                timeout=30,
            )
            close = _extract_close_frame(raw, yf_syms)
            if not close.empty:
                sub_cols: Dict[str, pd.Series] = {}
                for col in close.columns:
                    col_s = str(col)
                    s_raw = close[col]
                    if isinstance(s_raw, pd.DataFrame):
                        s_raw = s_raw.iloc[:, 0]
                    s = s_raw.dropna()
                    # Reject ultra-short or jump-corrupted .NS histories so .BO fallback can recover clean series
                    if len(s) >= 2 and (col_s.endswith(".BO") or (len(s) >= 20 and not _has_corrupt_jump(s))):
                        for base_t in sym_to_tickers.get(col_s, [col_s.replace(".NS", "").replace(".BO", "")]):
                            sub_cols[base_t] = s_raw
                            source_map[base_t] = col_s
                if sub_cols:
                    frames.append(pd.DataFrame(sub_cols, index=close.index))
        except Exception as exc:
            print(f"[warn] chunk {i}-{i+len(batch)} failed: {exc}")

        for t in batch:
            if t not in source_map:
                failed.append(t)
        if pause_sec > 0 and i + chunk_size < len(clean_tickers):
            time.sleep(pause_sec)

    # Retry failed tickers once on BSE (.BO) if NSE returned 404/empty
    if try_bse_fallback and failed:
        for i in range(0, len(failed), 50):
            batch = failed[i : i + 50]
            bo_syms = [f"{t}.BO" for t in batch]
            sym_to_t = dict(zip(bo_syms, batch))
            try:
                raw = yf.download(
                    bo_syms,
                    period=period,
                    auto_adjust=True,
                    progress=False,
                    threads=True,
                    timeout=30,
                )
                close = _extract_close_frame(raw, bo_syms)
                if not close.empty:
                    renamed = {}
                    for col in close.columns:
                        col_s = str(col)
                        base_t = sym_to_t.get(col_s, col_s.replace(".BO", ""))
                        if close[col].dropna().shape[0] >= 2:
                            renamed[col] = base_t
                            source_map[base_t] = col_s
                    if renamed:
                        frames.append(close[list(renamed.keys())].rename(columns=renamed))
            except Exception:
                pass

    if not frames:
        return pd.DataFrame(), source_map

    combined = pd.concat(frames, axis=1)
    combined = combined.loc[:, ~combined.columns.duplicated()]
    combined = combined.sort_index()
    # Replace non-positive values with NaN
    combined = combined.where(combined > 0)
    # Remove rows where <5% of stocks traded (phantom holiday/weekend rows)
    min_valid = max(5, int(0.05 * combined.shape[1])) if combined.shape[1] >= 20 else 1
    combined = combined.dropna(thresh=min_valid)
    # Sanitize any remaining >3x single-day corporate-action/migration jumps
    for col in combined.columns:
        if _has_corrupt_jump(combined[col]):
            combined[col] = _sanitize_price_series(combined[col])
    # Forward-fill gaps up to 10 trading days so holidays/illiquid ticks don't drop stocks
    combined = combined.ffill(limit=10)
    return combined, source_map


def _safe_pct_return(new_val: float, old_val: float) -> Optional[float]:
    if new_val is None or old_val is None:
        return None
    if not (math.isfinite(new_val) and math.isfinite(old_val)) or old_val <= 0:
        return None
    return round((new_val / old_val - 1.0) * 100.0, 2)


def compute_series_returns(series: pd.Series) -> Dict[str, Optional[float]]:
    """Compute 1D, 1W, 1M, 3M, 1Y percentage returns using trading-day offsets."""
    s = series.dropna()
    out: Dict[str, Optional[float]] = {tf: None for tf in ALL_TIMEFRAMES}
    if len(s) < 2:
        return out
    last = float(s.iloc[-1])
    for tf, offset in TIMEFRAME_TRADING_DAYS.items():
        if len(s) > offset:
            ref = float(s.iloc[-1 - offset])
            out[tf] = _safe_pct_return(last, ref)
        elif tf == "1Y" and len(s) >= 180:
            # Recently listed or 1-year window slightly shorter than 252 trading days
            out[tf] = _safe_pct_return(last, float(s.iloc[0]))
    return out


# ---------------------------------------------------------------------------
# 4. Model A State Initialization, Daily Drift & Quarterly Rebalance
# ---------------------------------------------------------------------------

def load_model_a(path: str = MODEL_A_PATH) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _price_on_or_before(close_df: pd.DataFrame, target_date: date) -> Tuple[pd.Timestamp, pd.Series]:
    ts = pd.Timestamp(target_date)
    elig = close_df.index[close_df.index <= ts]
    if len(elig) == 0:
        dt = close_df.index[0]
    else:
        dt = elig[-1]
    return dt, close_df.loc[dt]


def initialize_rebalance_state(
    model_a: Dict[str, Any],
    close_df: pd.DataFrame,
    base_date_override: Optional[date] = None,
) -> Dict[str, Any]:
    """
    Create the initial persistent Model A state anchored at the last completed
    quarter-end date so live indices show real QTD drift from Base = 1000.00.
    """
    as_of = close_df.index[-1].date()
    base_target = base_date_override or last_completed_quarter_end(as_of)
    base_ts, base_prices = _price_on_or_before(close_df, base_target)
    base_iso = base_ts.date().isoformat()

    indices_state: Dict[str, Any] = {}
    capped_count = 0
    for idx in model_a["indices"]:
        name = idx["name"]
        cons = idx["constituents"]
        if not cons:
            indices_state[name] = {
                "base_date": base_iso,
                "base_index_value": BASE_INDEX_VALUE,
                "base_divisor": 0.0,
                "capping_status": "Unlisted (0 Stocks)",
                "top1_raw": 0.0,
                "top1_capped": 0.0,
                "top3_capped": 0.0,
                "constituents": {},
            }
            continue

        ff_mcaps = [round(c["est_full_mcap"] * c["iwf"], 4) for c in cons]
        solved = solve_model_a_capping(ff_mcaps)
        if "Capped" in solved["capping_status"] or "Cap (" in solved["capping_status"]:
            capped_count += 1

        total_capped_ff = sum(solved["capped_ff_mcaps"])
        base_divisor = total_capped_ff / BASE_INDEX_VALUE if total_capped_ff > 0 else 0.0

        c_map: Dict[str, Any] = {}
        for i, c in enumerate(cons):
            t = c["ticker"]
            bp_raw = base_prices.get(t, np.nan)
            bp = float(bp_raw) if pd.notna(bp_raw) and bp_raw > 0 else None
            # Fallback to first valid price if stock didn't exist on base_date
            if bp is None and t in close_df.columns:
                valid = close_df[t].dropna()
                if len(valid) > 0:
                    bp = float(valid.iloc[0])
            c_map[t] = {
                "est_full_mcap": round(float(c["est_full_mcap"]), 4),
                "iwf": round(float(c["iwf"]), 6),
                "ff_mcap": round(ff_mcaps[i], 4),
                "raw_weight": solved["raw_weights"][i],
                "capping_factor": solved["capping_factors"][i],
                "base_capped_ff_mcap": solved["capped_ff_mcaps"][i],
                "base_capped_weight": solved["capped_weights"][i],
                "base_price": round(bp, 4) if bp else None,
            }

        indices_state[name] = {
            "base_date": base_iso,
            "base_index_value": BASE_INDEX_VALUE,
            "base_divisor": round(base_divisor, 6),
            "capping_status": solved["capping_status"],
            "top1_raw": solved["top1_raw"],
            "top1_capped": solved["top1_capped"],
            "top3_capped": solved["top3_capped"],
            "constituents": c_map,
        }

    return {
        "schema_version": "2.0",
        "initialized_at": datetime.now(timezone.utc).isoformat(),
        "last_rebalance_date": base_iso,
        "rebalance_schedule": "Quarterly (Mar 31, Jun 30, Sep 30, Dec 31)",
        "rebalance_history": [
            {
                "date": base_iso,
                "type": "Initial Model A Base Seed",
                "indices_total": len(model_a["indices"]),
                "indices_capped": capped_count,
                "note": "Seeded from Production_v2.xlsx with 6-dec IWF, <=1.000000 capping factors, Base = 1000.00.",
            }
        ],
        "indices": indices_state,
    }


def perform_quarterly_rebalance(
    state: Dict[str, Any],
    close_df: pd.DataFrame,
    rebalance_date: Optional[date] = None,
    live_mcaps: Optional[Dict[str, float]] = None,
    label: str = "Scheduled Quarterly Rebalance",
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """
    Execute a full Model A Quarterly Rebalance across all 300 custom indices:
    1. Update each constituent's FF MCap (live MCap * IWF if available, else
       previous FF MCap scaled by price return since last rebalance).
    2. Re-solve NSE 33%/62% capping factors (strictly <= 1.000000).
    3. Apply Pillar 7 Divisor Continuity:
       New Divisor = Old Divisor * (Post-Change Capped FF MCap / Pre-Change Capped FF MCap)
    4. Freeze new capping factors & reset base_price = rebalance_price until next quarter.
    """
    as_of = close_df.index[-1].date()
    reb_target = rebalance_date or as_of
    reb_ts, reb_prices = _price_on_or_before(close_df, reb_target)
    reb_iso = reb_ts.date().isoformat()

    live_mcaps = live_mcaps or {}
    recapped_count = 0
    max_gap_pct = 0.0
    sample_adjustments: List[Dict[str, Any]] = []

    for name, idx_state in state["indices"].items():
        c_map = idx_state["constituents"]
        if not c_map:
            idx_state["base_date"] = reb_iso
            continue

        tickers = list(c_map.keys())
        pre_capped_total = 0.0
        new_ff_mcaps: List[float] = []
        new_full_mcaps: List[float] = []
        new_prices: List[Optional[float]] = []

        for t in tickers:
            cs = c_map[t]
            bp = cs.get("base_price")
            p_raw = reb_prices.get(t, np.nan)
            cp = float(p_raw) if pd.notna(p_raw) and p_raw > 0 else bp
            prf = (cp / bp) if (cp and bp and bp > 0) else 1.0
            pre_capped_total += cs["base_capped_ff_mcap"] * prf

            if t in live_mcaps and live_mcaps[t] and live_mcaps[t] > 0:
                updated_full = float(live_mcaps[t])
            else:
                updated_full = cs["est_full_mcap"] * prf
            updated_ff = round(updated_full * cs["iwf"], 4)
            new_full_mcaps.append(round(updated_full, 4))
            new_ff_mcaps.append(updated_ff)
            new_prices.append(cp)

        old_divisor = float(idx_state["base_divisor"])
        pre_level = (pre_capped_total / old_divisor) if old_divisor > 0 else BASE_INDEX_VALUE

        solved = solve_model_a_capping(new_ff_mcaps)
        post_capped_total = sum(solved["capped_ff_mcaps"])
        new_divisor = adjust_divisor_pillar7(old_divisor, pre_capped_total, post_capped_total)
        post_level = (post_capped_total / new_divisor) if new_divisor > 0 else pre_level

        gap_pct = abs((post_level / pre_level - 1.0) * 100.0) if pre_level > 0 else 0.0
        max_gap_pct = max(max_gap_pct, gap_pct)

        if "Capped" in solved["capping_status"] or "Cap (" in solved["capping_status"]:
            recapped_count += 1

        # Compute pre-rebalance drifted top-1 for audit log
        pre_weights = [
            (
                (c_map[t]["base_capped_ff_mcap"] * ((new_prices[i] / c_map[t]["base_price"]) if (new_prices[i] and c_map[t].get("base_price")) else 1.0))
                / pre_capped_total
            )
            if pre_capped_total > 0
            else 0.0
            for i, t in enumerate(tickers)
        ]
        pre_top1 = max(pre_weights) if pre_weights else 0.0

        if len(sample_adjustments) < 10 and abs(pre_top1 - solved["top1_capped"]) > 0.005:
            sample_adjustments.append({
                "index": name,
                "pre_top1_pct": round(pre_top1 * 100, 2),
                "post_top1_pct": round(solved["top1_capped"] * 100, 2),
                "post_top3_pct": round(solved["top3_capped"] * 100, 2),
                "old_divisor": round(old_divisor, 6),
                "new_divisor": round(new_divisor, 6),
                "continuity_level": round(post_level, 2),
            })

        for i, t in enumerate(tickers):
            c_map[t] = {
                "est_full_mcap": new_full_mcaps[i],
                "iwf": c_map[t]["iwf"],
                "ff_mcap": new_ff_mcaps[i],
                "raw_weight": solved["raw_weights"][i],
                "capping_factor": solved["capping_factors"][i],
                "base_capped_ff_mcap": solved["capped_ff_mcaps"][i],
                "base_capped_weight": solved["capped_weights"][i],
                "base_price": round(new_prices[i], 4) if new_prices[i] else c_map[t].get("base_price"),
            }

        idx_state["base_date"] = reb_iso
        idx_state["base_divisor"] = round(new_divisor, 6)
        idx_state["capping_status"] = solved["capping_status"]
        idx_state["top1_raw"] = solved["top1_raw"]
        idx_state["top1_capped"] = solved["top1_capped"]
        idx_state["top3_capped"] = solved["top3_capped"]

    summary = {
        "date": reb_iso,
        "type": label,
        "indices_total": len(state["indices"]),
        "indices_capped": recapped_count,
        "max_continuity_gap_pct": round(max_gap_pct, 8),
        "sample_adjustments": sample_adjustments,
    }
    state["last_rebalance_date"] = reb_iso
    state.setdefault("rebalance_history", []).append(summary)
    return state, summary


# ---------------------------------------------------------------------------
# 5. Live Index Series & Snapshot Builder
# ---------------------------------------------------------------------------

def build_indices_snapshot(
    model_a: Dict[str, Any],
    state: Dict[str, Any],
    close_df: pd.DataFrame,
    source_map: Dict[str, str],
) -> Tuple[Dict[str, Any], Dict[str, Dict[str, Optional[float]]]]:
    """
    Compute live index levels, drifted weights, multi-timeframe returns (1D/1W/1M/3M/1Y),
    sparklines, and per-index constituent returns for all 300 custom indices.
    """
    as_of_ts = close_df.index[-1]
    as_of_date = as_of_ts.date()
    latest_prices = close_df.iloc[-1]

    # Precompute constituent returns once for all unique tickers
    ticker_returns: Dict[str, Dict[str, Optional[float]]] = {}
    ticker_ltp: Dict[str, Optional[float]] = {}
    for col in close_df.columns:
        s = close_df[col].dropna()
        if len(s) >= 2:
            ticker_returns[col] = compute_series_returns(s)
            ticker_ltp[col] = round(float(s.iloc[-1]), 2)

    indices_out: List[Dict[str, Any]] = []
    advancers_1d = 0
    decliners_1d = 0
    unchanged_1d = 0
    active_count = 0
    total_drifted_breaches = 0

    for meta in model_a["indices"]:
        name = meta["name"]
        idx_state = state["indices"].get(name, {})
        c_state_map = idx_state.get("constituents", {})
        cons_meta = meta["constituents"]

        if not cons_meta or not c_state_map:
            indices_out.append({
                "sr_no": meta["sr_no"],
                "name": name,
                "wave": meta["wave"],
                "sector": meta["sector"],
                "industry": meta["industry"],
                "total_stocks": 0,
                "priced_stocks": 0,
                "fo_stocks": 0,
                "fo_weight_pct": 0.0,
                "derivatives_tier": "Cash-Only",
                "capping_status": "Unlisted (0 Stocks)",
                "total_ff_mcap": 0.0,
                "base_divisor": 0.0,
                "live_level": None,
                "returns": {tf: None for tf in ALL_TIMEFRAMES},
                "top1_raw_pct": 0.0,
                "top1_capped_pct": 0.0,
                "top3_capped_pct": 0.0,
                "live_top1_pct": 0.0,
                "live_top3_pct": 0.0,
                "drift_breach": False,
                "sparkline": [],
                "sparkline_dates": [],
                "constituents": [],
                "top_movers_by_tf": {tf: [] for tf in ALL_TIMEFRAMES},
                "catalysts": None,
            })
            continue

        divisor = float(idx_state.get("base_divisor", 0.0))
        tickers = [c["ticker"] for c in cons_meta]

        # Build historical index level series using frozen capping factors & base prices
        # Missing stock prices on historical dates stay neutral (price_return_factor = 1.0)
        # so partial IPO history doesn't cause phantom divisor jumps.
        num_series = pd.Series(0.0, index=close_df.index, dtype=float)
        priced_count = 0
        total_live_capped_ff = 0.0
        total_base_ff = 0.0
        fo_count = 0
        fo_live_ff = 0.0
        cons_rows: List[Dict[str, Any]] = []

        for c in cons_meta:
            t = c["ticker"]
            cs = c_state_map[t]
            bp = cs.get("base_price")
            bcf = float(cs["base_capped_ff_mcap"])
            total_base_ff += float(cs["ff_mcap"])
            if c["fo_eligible"]:
                fo_count += 1

            has_price = t in close_df.columns and pd.notna(latest_prices.get(t))
            if has_price and bp and bp > 0:
                p_series = close_df[t].ffill().bfill()
                prf_series = (p_series / bp).replace([np.inf, -np.inf], np.nan).fillna(1.0)
                num_series = num_series + (bcf * prf_series)
                ltp = float(latest_prices[t])
                prf_live = ltp / bp
                live_capped_ff = bcf * prf_live
                priced_count += 1
            else:
                num_series = num_series + bcf
                ltp = ticker_ltp.get(t)
                prf_live = 1.0
                live_capped_ff = bcf

            total_live_capped_ff += live_capped_ff
            if c["fo_eligible"]:
                fo_live_ff += live_capped_ff

            t_ret = ticker_returns.get(t, {tf: None for tf in ALL_TIMEFRAMES})
            cons_rows.append({
                "ticker": t,
                "yf_symbol": source_map.get(t, f"{t}.NS"),
                "fo_eligible": bool(c["fo_eligible"]),
                "fo_status": c["fo_status"],
                "iwf": round(float(cs["iwf"]), 6),
                "ff_mcap": round(float(cs["ff_mcap"]), 2),
                "raw_weight_pct": round(float(cs["raw_weight"]) * 100.0, 2),
                "capping_factor": round(float(cs["capping_factor"]), 6),
                "base_weight_pct": round(float(cs["base_capped_weight"]) * 100.0, 2),
                "base_price": round(float(bp), 2) if bp else None,
                "ltp": round(float(ltp), 2) if ltp is not None else None,
                "live_capped_ff_mcap": round(float(live_capped_ff), 2),
                "returns": t_ret,
                "priced": bool(has_price),
            })

        # Compute live drifted weights
        for row in cons_rows:
            lw = (row["live_capped_ff_mcap"] / total_live_capped_ff * 100.0) if total_live_capped_ff > 0 else 0.0
            row["live_weight_pct"] = round(lw, 2)
            row["drift_pct_pt"] = round(lw - row["base_weight_pct"], 2)

        cons_rows.sort(key=lambda x: -x["live_weight_pct"])
        live_weights_sorted = [r["live_weight_pct"] for r in cons_rows]
        live_top1 = round(live_weights_sorted[0], 2) if live_weights_sorted else 0.0
        live_top3 = round(sum(live_weights_sorted[:3]), 2) if live_weights_sorted else 0.0

        n_stocks = len(cons_rows)
        if n_stocks >= 5:
            drift_breach = (live_top1 > 33.05) or (live_top3 > 62.05)
        elif n_stocks == 4:
            drift_breach = live_top1 > 33.05
        elif n_stocks == 3:
            drift_breach = live_top1 > 40.05
        elif n_stocks == 2:
            drift_breach = live_top1 > 50.05
        else:
            drift_breach = False
        if drift_breach:
            total_drifted_breaches += 1

        # Index level series & returns
        if divisor > 0 and priced_count > 0:
            lvl_series = num_series / divisor
            live_level = round(float(lvl_series.iloc[-1]), 2)
            idx_returns = compute_series_returns(lvl_series)
            spark_tail = lvl_series.tail(65)
            sparkline = [round(float(x), 2) for x in spark_tail.tolist()]
            spark_dates = [d.strftime("%Y-%m-%d") for d in spark_tail.index]
            active_count += 1
            r1d = idx_returns.get("1D")
            if r1d is not None:
                if r1d > 0:
                    advancers_1d += 1
                elif r1d < 0:
                    decliners_1d += 1
                else:
                    unchanged_1d += 1
        else:
            live_level = BASE_INDEX_VALUE
            idx_returns = {tf: None for tf in ALL_TIMEFRAMES}
            sparkline = []
            spark_dates = []

        fo_wt_pct = round((fo_live_ff / total_live_capped_ff * 100.0) if total_live_capped_ff > 0 else 0.0, 2)
        if fo_count == 0:
            deriv_tier = "Cash-Only"
        elif fo_wt_pct >= 70.0:
            deriv_tier = "High F&O Depth (>=70%)"
        elif fo_wt_pct >= 35.0:
            deriv_tier = "Moderate F&O"
        else:
            deriv_tier = "Low F&O"

        # Compute exact weighted return-contribution drivers per timeframe (for news attribution!)
        top_movers_by_tf: Dict[str, List[Dict[str, Any]]] = {}
        for tf in ALL_TIMEFRAMES:
            contribs = []
            for r in cons_rows:
                rv = r["returns"].get(tf)
                if rv is not None:
                    # Approx weight-contribution points = (live_weight% / 100) * return%
                    contrib = round((r["live_weight_pct"] / 100.0) * rv, 3)
                    contribs.append({
                        "ticker": r["ticker"],
                        "ret_pct": rv,
                        "wt_pct": r["live_weight_pct"],
                        "contrib_pct": contrib,
                    })
            if idx_returns.get(tf) is not None and idx_returns[tf] < 0:
                contribs.sort(key=lambda x: x["contrib_pct"])
            else:
                contribs.sort(key=lambda x: -x["contrib_pct"])
            top_movers_by_tf[tf] = contribs[:3]

        indices_out.append({
            "sr_no": meta["sr_no"],
            "name": name,
            "wave": meta["wave"],
            "sector": meta["sector"],
            "industry": meta["industry"],
            "total_stocks": n_stocks,
            "priced_stocks": priced_count,
            "fo_stocks": fo_count,
            "fo_weight_pct": fo_wt_pct,
            "derivatives_tier": deriv_tier,
            "capping_status": idx_state.get("capping_status", ""),
            "total_ff_mcap": round(total_base_ff, 2),
            "base_divisor": round(divisor, 6),
            "live_level": live_level,
            "returns": idx_returns,
            "top1_raw_pct": round(float(idx_state.get("top1_raw", 0.0)) * 100.0, 2),
            "top1_capped_pct": round(float(idx_state.get("top1_capped", 0.0)) * 100.0, 2),
            "top3_capped_pct": round(float(idx_state.get("top3_capped", 0.0)) * 100.0, 2),
            "live_top1_pct": live_top1,
            "live_top3_pct": live_top3,
            "drift_breach": drift_breach,
            "sparkline": sparkline,
            "sparkline_dates": spark_dates,
            "constituents": cons_rows,
            "top_movers_by_tf": top_movers_by_tf,
            "catalysts": None,
        })

    unique_in_model = model_a["stats"]["unique_tickers"]
    priced_unique = len(ticker_returns)
    snapshot = {
        "schema_version": "2.0",
        "source_workbook": model_a["source_file"],
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "as_of_date": as_of_date.isoformat(),
        "base_date": state["last_rebalance_date"],
        "last_rebalance_date": state["last_rebalance_date"],
        "next_rebalance_date": next_quarterly_rebalance_date(as_of_date).isoformat(),
        "rebalance_schedule": state.get("rebalance_schedule", "Quarterly (Mar 31, Jun 30, Sep 30, Dec 31)"),
        "rebalance_history": state.get("rebalance_history", [])[-12:],
        "summary": {
            "total_indices": len(indices_out),
            "active_indices": active_count,
            "advancers_1d": advancers_1d,
            "decliners_1d": decliners_1d,
            "unchanged_1d": unchanged_1d,
            "unique_tickers_total": unique_in_model,
            "unique_tickers_priced": priced_unique,
            "drift_breaches_count": total_drifted_breaches,
            "nse_capped_count": sum(1 for i in indices_out if "33%/62% Capped" in i["capping_status"]),
            "bse_fallback_count": sum(1 for v in source_map.values() if v.endswith(".BO")),
        },
        "methodology": model_a.get("methodology", []),
        "indices": indices_out,
    }
    return snapshot, ticker_returns


# ---------------------------------------------------------------------------
# 6. Reliable Multi-Source Catalyst Fetcher
#    (NSE Portal, Moneycontrol, Screener.in, CNBC-TV18, ET, LiveMint, BS, Reuters)
# ---------------------------------------------------------------------------

def _clean_text(s: str) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", s or ""))
    return re.sub(r"\s+", " ", txt).strip()


def _detect_source_label(url: str, fallback: str = "Financial News") -> str:
    low = (url or "").lower()
    if "nseindia.com" in low:
        return "NSE Portal"
    if "moneycontrol.com" in low:
        return "Moneycontrol"
    if "cnbctv18.com" in low:
        return "CNBC-TV18"
    if "screener.in" in low:
        return "Screener.in"
    if "economictimes" in low:
        return "Economic Times"
    if "livemint.com" in low:
        return "LiveMint"
    if "business-standard.com" in low:
        return "Business Standard"
    if "reuters.com" in low:
        return "Reuters"
    if "bloomberg.com" in low:
        return "Bloomberg"
    return fallback


def _fetch_nse_announcements_map(days_back: int = 30) -> Dict[str, List[Dict[str, str]]]:
    """Fetch recent corporate announcements from NSE India portal."""
    ann_map: Dict[str, List[Dict[str, str]]] = {}
    try:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        req_home = urllib.request.Request("https://www.nseindia.com", headers=HEADERS)
        with urllib.request.urlopen(req_home, timeout=10, context=ctx) as resp:
            cookies = resp.headers.get_all("Set-Cookie") or []
            cookie_hdr = "; ".join(c.split(";")[0] for c in cookies)
        to_d = date.today()
        from_d = to_d - timedelta(days=days_back)
        url = (
            "https://www.nseindia.com/api/corporate-announcements"
            f"?index=equities&from_date={from_d.strftime('%d-%m-%Y')}&to_date={to_d.strftime('%d-%m-%Y')}"
        )
        hdrs = dict(HEADERS)
        hdrs["Cookie"] = cookie_hdr
        hdrs["Referer"] = "https://www.nseindia.com/companies-listing/corporate-filings-announcements"
        hdrs["Accept"] = "application/json,text/plain,*/*"
        req = urllib.request.Request(url, headers=hdrs)
        with urllib.request.urlopen(req, timeout=15, context=ctx) as resp:
            items = json.loads(resp.read().decode("utf-8", errors="replace"))
        if isinstance(items, list):
            for it in items:
                sym = (it.get("symbol") or "").strip().upper()
                desc = _clean_text(it.get("desc") or it.get("attchmntText") or "")
                if not sym or not desc:
                    continue
                low_desc = desc.lower()
                # Skip routine low-signal filings
                if any(skip in low_desc for skip in ("trading window", "loss of share", "copy of newspaper")):
                    continue
                link = (it.get("attchmntFile") or "").strip()
                if not link.startswith("http"):
                    link = f"https://www.nseindia.com/get-quotes/equity?symbol={urllib.parse.quote(sym)}"
                ann_map.setdefault(sym, []).append({
                    "title": f"{sym}: {desc[:110]}",
                    "source": "NSE Portal",
                    "url": link,
                    "published": (it.get("an_dt") or "")[:11],
                })
    except Exception as exc:
        print(f"[warn] NSE announcements fetch skipped: {exc}")
    return ann_map


def _fetch_rss_articles() -> List[Dict[str, str]]:
    """Fetch articles in parallel from ET, Moneycontrol, CNBC-TV18, LiveMint, BS, Reuters."""
    articles: List[Dict[str, str]] = []

    def _one(pair: Tuple[str, str]) -> List[Dict[str, str]]:
        src_name, url = pair
        out = []
        try:
            req = urllib.request.Request(url, headers={"User-Agent": HEADERS["User-Agent"]})
            with urllib.request.urlopen(req, timeout=10) as resp:
                raw = resp.read()
            parsed = feedparser.parse(raw)
            for e in (parsed.entries or [])[:45]:
                title = _clean_text(getattr(e, "title", ""))
                link = (getattr(e, "link", "") or "").strip()
                summary = _clean_text(getattr(e, "summary", ""))
                pub = (getattr(e, "published", "") or "")[:16]
                if title and link:
                    out.append({
                        "title": title,
                        "summary": summary[:220],
                        "source": _detect_source_label(link, src_name),
                        "url": link,
                        "published": pub,
                        "blob": f"{title} {summary}".upper(),
                    })
        except Exception:
            pass
        return out

    with ThreadPoolExecutor(max_workers=8) as ex:
        for res in ex.map(_one, GENERAL_RSS_SOURCES):
            articles.extend(res)
    return articles


_BOILERPLATE_TITLE_PATTERNS = (
    "f&o quote",
    "companies stock starting with",
    "moneycontrol pro panorama",
    "share price,",
    "stock price,",
    "share price today",
    "stock price today",
    "share price live",
    "stock price live",
    "share price, news",
    "swot analysis",
    "company profile",
    "registered address",
    "contact details",
    "stock research report",
    "business news live",
    "share market news",
    "videos: watch",
    "news video",
    "bonus >",
    " > ",
    "read latest fin",
    "financial news",
    "expectations for the indian economy",
    "blind spots for investors",
    "top stock picks for 202",
    "lock-in expiry",
    "moneycontrol -",
    "nse live updates",
    "stocks to watch",
    "trade setup",
    "sensex today",
    "nifty today",
    "sensex jumps",
    "nifty crosses",
    "board meeting outcome",
    "quarterly results archive",
    "screener",
)


def _is_relevant_catalyst_title(title: str) -> bool:
    low = (title or "").strip().lower()
    if len(low) < 28 or len(low.split()) < 5:
        return False
    if any(p in low for p in _BOILERPLATE_TITLE_PATTERNS):
        return False
    if low.endswith(" ltd") or low.endswith(" ltd.") or low.endswith(" limited"):
        if len(low.split()) <= 5:
            return False
    return True


def _fetch_ticker_google_news(ticker: str) -> List[Dict[str, str]]:
    """Query Google News RSS (last 30 days) restricted to reliable Indian finance portals."""
    yf_sym = YF_TICKER_OVERRIDES.get(ticker, ticker).replace(".NS", "").replace(".BO", "")
    terms = f'"{ticker}"' if yf_sym == ticker else f'("{ticker}" OR "{yf_sym}")'
    q = (
        f'{terms} (shares OR stock OR results OR Q1 OR Q2 OR Q3 OR Q4 OR profit OR revenue OR order OR target OR rally OR fall OR surge OR slump OR dividend) '
        '(site:moneycontrol.com OR site:cnbctv18.com OR site:economictimes.indiatimes.com '
        'OR site:livemint.com OR site:business-standard.com OR site:reuters.com OR site:nseindia.com) when:30d'
    )
    url = f"https://news.google.com/rss/search?q={urllib.parse.quote(q)}&hl=en-IN&gl=IN&ceid=IN:en"
    out: List[Dict[str, str]] = []
    try:
        req = urllib.request.Request(url, headers={"User-Agent": HEADERS["User-Agent"]})
        with urllib.request.urlopen(req, timeout=8) as resp:
            raw = resp.read()
        parsed = feedparser.parse(raw)
        for e in (parsed.entries or [])[:8]:
            raw_title = _clean_text(getattr(e, "title", ""))
            link = (getattr(e, "link", "") or "").strip()
            src_obj = getattr(e, "source", None)
            src_title = getattr(src_obj, "title", "") if src_obj else ""
            src_href = getattr(src_obj, "href", "") if src_obj else ""
            src = _detect_source_label(src_href or link or src_title, src_title or "News")
            title = re.sub(r"\s+-\s+[^-]+$", "", raw_title).strip() or raw_title
            if not _is_relevant_catalyst_title(title):
                continue
            pub = (getattr(e, "published", "") or "")[:16]
            if title and link:
                out.append({
                    "title": title[:135],
                    "source": src,
                    "url": link,
                    "published": pub,
                })
            if len(out) >= 4:
                break
    except Exception:
        pass
    return out


def _collect_top15_index_names(snapshot: Dict[str, Any]) -> set:
    """Return set of custom index names appearing in Top 15 Gainer or Loser for any timeframe."""
    wanted = set()
    indices = [i for i in snapshot["indices"] if i["total_stocks"] > 0]
    for tf in ALL_TIMEFRAMES:
        valid = [i for i in indices if i["returns"].get(tf) is not None]
        valid.sort(key=lambda x: x["returns"][tf], reverse=True)
        for i in valid[:15]:
            wanted.add(i["name"])
        for i in valid[-15:]:
            wanted.add(i["name"])
    return wanted


def populate_catalysts(snapshot: Dict[str, Any], max_ticker_queries: int = 150) -> None:
    """
    Populate verified reasons/insights for every index in Top 15 Gainer / Loser
    across Daily, Weekly, Monthly, Quarterly, and Yearly timeframes.
    """
    wanted_names = _collect_top15_index_names(snapshot)
    if not wanted_names:
        return

    ann_map = _fetch_nse_announcements_map(days_back=30)
    general_articles = _fetch_rss_articles()

    # Collect highest-priority driver tickers across wanted indices
    lead_tickers: List[str] = []
    seen_t = set()
    for idx in snapshot["indices"]:
        if idx["name"] not in wanted_names:
            continue
        for tf in ALL_TIMEFRAMES:
            for m in idx["top_movers_by_tf"].get(tf, [])[:2]:
                t = m["ticker"]
                if t not in seen_t:
                    seen_t.add(t)
                    lead_tickers.append(t)

    ticker_news: Dict[str, List[Dict[str, str]]] = {}
    query_targets = lead_tickers[:max_ticker_queries]
    with ThreadPoolExecutor(max_workers=8) as ex:
        fut_map = {ex.submit(_fetch_ticker_google_news, t): t for t in query_targets}
        for fut in as_completed(fut_map):
            t = fut_map[fut]
            try:
                ticker_news[t] = fut.result()
            except Exception:
                ticker_news[t] = []

    # Match verified headlines + NSE filings + Screener.in / NSE direct links to each index
    for idx in snapshot["indices"]:
        if idx["name"] not in wanted_names:
            continue

        # Collect sector/index keywords (skip generic stopwords)
        stop = {"and", "the", "for", "with", "services", "systems", "products", "india", "other", "misc", "ltd"}
        kw = [w for w in re.findall(r"[A-Za-z0-9]+", f"{idx['name']} {idx['industry']}".lower()) if len(w) >= 4 and w not in stop]

        # Build catalyst entries per timeframe (attribution + matched headlines)
        tf_reasons: Dict[str, Dict[str, Any]] = {}
        seen_idx_articles: List[Dict[str, str]] = []
        used_titles = set()

        # Gather all unique matched news across the lead movers + NSE announcements + general RSS
        candidate_tickers = []
        for tf in ALL_TIMEFRAMES:
            for m in idx["top_movers_by_tf"].get(tf, [])[:2]:
                if m["ticker"] not in candidate_tickers:
                    candidate_tickers.append(m["ticker"])

        for t in candidate_tickers[:3]:
            for item in ann_map.get(t, [])[:1]:
                if item["title"] not in used_titles:
                    used_titles.add(item["title"])
                    seen_idx_articles.append(item)
            for item in ticker_news.get(t, [])[:2]:
                if item["title"] not in used_titles:
                    used_titles.add(item["title"])
                    seen_idx_articles.append(item)

        if len(seen_idx_articles) < 2 and general_articles:
            for art in general_articles:
                if not _is_relevant_catalyst_title(art["title"]):
                    continue
                title_up = art["title"].upper()
                hit = any(
                    re.search(rf"\b{re.escape(t)}\b", title_up) for t in candidate_tickers[:3] if len(t) >= 3
                )
                if hit and art["title"] not in used_titles:
                    used_titles.add(art["title"])
                    seen_idx_articles.append({
                        "title": art["title"][:135],
                        "source": art["source"],
                        "url": art["url"],
                        "published": art["published"],
                    })
                if len(seen_idx_articles) >= 3:
                    break

        lead_ticker = candidate_tickers[0] if candidate_tickers else None
        quick_links = []
        if lead_ticker:
            canonical_t = YF_TICKER_OVERRIDES.get(lead_ticker, lead_ticker).replace(".NS", "").replace(".BO", "")
            qt = urllib.parse.quote(canonical_t)
            quick_links = [
                {"label": "NSE Portal", "url": f"https://www.nseindia.com/get-quotes/equity?symbol={qt}"},
                {"label": "Screener.in", "url": f"https://www.screener.in/company/{qt}/consolidated/"},
                {"label": "Moneycontrol", "url": f"https://www.moneycontrol.com/news/tags/{canonical_t.lower()}.html"},
                {"label": "CNBC-TV18", "url": f"https://www.cnbctv18.com/search/?q={qt}"},
            ]

        for tf in ALL_TIMEFRAMES:
            movers = idx["top_movers_by_tf"].get(tf, [])[:2]
            if movers:
                drv_parts = [f"{m['ticker']} ({m['ret_pct']:+.1f}%, {m['wt_pct']:.1f}% wt)" for m in movers]
                attribution = "Led by " + " & ".join(drv_parts)
            else:
                attribution = "Insufficient constituent price history"

            # Prefer an article mentioning the timeframe's lead ticker if available
            best_art = None
            lead_t = movers[0]["ticker"] if movers else ""
            if lead_t:
                for a in seen_idx_articles:
                    if lead_t in a["title"].upper():
                        best_art = a
                        break
            if not best_art and seen_idx_articles:
                best_art = seen_idx_articles[0]

            tf_reasons[tf] = {
                "attribution": attribution,
                "headline": best_art["title"] if best_art else None,
                "source": best_art["source"] if best_art else None,
                "url": best_art["url"] if best_art else None,
                "published": best_art["published"] if best_art else None,
            }

        idx["catalysts"] = {
            "lead_ticker": lead_ticker,
            "by_tf": tf_reasons,
            "articles": seen_idx_articles[:4],
            "quick_links": quick_links,
        }
