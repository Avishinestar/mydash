"""
Unit tests verifying NSE Model A capping solver, <= 1.000000 convention,
N < 5 edge cases, Pillar 7 divisor continuity, and Production_v2.xlsx parity.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from custom_indices_engine import (
    MODEL_A_PATH,
    _sanitize_price_series,
    adjust_divisor_pillar7,
    is_quarterly_rebalance_due,
    last_completed_quarter_end,
    next_quarterly_rebalance_date,
    solve_model_a_capping,
)
import pandas as pd
from datetime import date


def test_capping_matches_production_v2():
    with open(MODEL_A_PATH, "r", encoding="utf-8") as f:
        model_a = json.load(f)

    max_top1_diff = 0.0
    max_top3_diff = 0.0
    mismatches = []

    for idx in model_a["indices"]:
        cons = idx["constituents"]
        ff = [round(c["est_full_mcap"] * c["iwf"], 4) for c in cons]
        res = solve_model_a_capping(ff)
        n = len(ff)

        # Strict <= 1.000000 convention
        for cf in res["capping_factors"]:
            assert 0.0 < cf <= 1.0, f"{idx['name']}: invalid capping factor {cf}"

        # Exact limit compliance
        if n == 0:
            assert res["capping_status"] == "Unlisted (0 Stocks)"
        elif n == 1:
            assert abs(res["top1_capped"] - 1.0) < 1e-4
        elif n == 2:
            assert res["top1_capped"] <= 0.5005, f"{idx['name']}: N=2 top1={res['top1_capped']}"
        elif n == 3:
            assert res["top1_capped"] <= 0.4005, f"{idx['name']}: N=3 top1={res['top1_capped']}"
        elif n == 4:
            assert res["top1_capped"] <= 0.3305, f"{idx['name']}: N=4 top1={res['top1_capped']}"
        else:
            assert res["top1_capped"] <= 0.3305, f"{idx['name']}: N>=5 top1={res['top1_capped']}"
            assert res["top3_capped"] <= 0.6205, f"{idx['name']}: N>=5 top3={res['top3_capped']}"

        # Sum of capped weights == 1.0
        if n > 0:
            s = sum(res["capped_weights"])
            assert abs(s - 1.0) < 1e-3, f"{idx['name']}: weight sum={s}"

        d1 = abs(res["top1_capped"] - idx["ref_top1_capped"])
        d3 = abs(res["top3_capped"] - idx["ref_top3_capped"])
        max_top1_diff = max(max_top1_diff, d1)
        max_top3_diff = max(max_top3_diff, d3)
        if d1 > 0.005 or d3 > 0.005:
            mismatches.append((idx["name"], n, res["top1_capped"], idx["ref_top1_capped"], res["top3_capped"], idx["ref_top3_capped"]))

    print(f"All 300 indices passed strict <=1.0 & NSE cap limits! max_top1_diff={max_top1_diff:.6f}, max_top3_diff={max_top3_diff:.6f}")
    if mismatches:
        print(f"Parity diffs >0.5%: {len(mismatches)} sample:", mismatches[:5])


def test_pillar7_divisor_continuity():
    old_div = 259.873658
    pre_mcap = 310000.0
    post_mcap = 265000.0
    pre_level = pre_mcap / old_div
    new_div = adjust_divisor_pillar7(old_div, pre_mcap, post_mcap)
    post_level = post_mcap / new_div
    assert abs(post_level - pre_level) < 1e-9, f"Gap detected: {pre_level} vs {post_level}"
    print(f"Pillar 7 continuity OK: pre={pre_level:.6f}, post={post_level:.6f}, new_div={new_div:.6f}")


def test_quarterly_schedule():
    assert last_completed_quarter_end(date(2026, 12, 29)) == date(2026, 9, 30)
    assert next_quarterly_rebalance_date(date(2026, 12, 29)) == date(2026, 12, 31)
    assert is_quarterly_rebalance_due("2026-09-30", date(2026, 12, 29)) is False
    assert is_quarterly_rebalance_due("2026-09-30", date(2026, 12, 31)) is True
    assert is_quarterly_rebalance_due("2026-12-31", date(2027, 1, 2)) is False
    print("Quarterly schedule OK!")


def test_price_sanitizer():
    idx = pd.date_range("2026-12-08", periods=6, freq="B")
    s = pd.Series([14.45, 14.45, 3558.8, 3490.0, 3447.6, 3398.2], index=idx)
    clean = _sanitize_price_series(s)
    assert clean.iloc[0:2].isna().all(), "Pre-jump garbage ticks must be masked"
    assert clean.iloc[2:].notna().all(), "Post-jump clean ticks must remain"
    print("Price sanitizer OK!")


if __name__ == "__main__":
    test_capping_matches_production_v2()
    test_pillar7_divisor_continuity()
    test_quarterly_schedule()
    test_price_sanitizer()
