"""
Streamlit UI renderer for the "Custom Indices" tab (NSE Model A Production v2.0).

Two distinct parts:
- Part 1: Index Overview (Table 1) + Top 15 Gainer Indices (Table 2) +
          Top 15 Loser Indices (Table 3) across 1D/1W/1M/3M/1Y with verified
          reasons/insights (NSE Portal, Moneycontrol, Screener.in, CNBC-TV18,
          Economic Times, LiveMint, Business Standard, Reuters)
- Part 2: Top 5 Performing Stocks per Custom Index (Table 4) +
          Top 3 Loser Stocks per Custom Index (Table 5) with 1W/1M/3M/1Y returns,
          plus Single-Index Deep-Dive Inspector with Plotly charts.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.parse
from typing import Any, Callable, Dict, List, Optional

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(ROOT_DIR, "data", "custom_indices_data.json")
UPDATER_SCRIPT = os.path.join(ROOT_DIR, "scripts", "update_custom_indices.py")

TF_OPTIONS = {
    "Daily (1D)": "1D",
    "Weekly (1W)": "1W",
    "Monthly (1M)": "1M",
    "Quarterly (3M)": "3M",
    "Yearly (1Y)": "1Y",
}
STOCK_TF_OPTIONS = {
    "Weekly (1W)": "1W",
    "Monthly (1M)": "1M",
    "Quarterly (3M)": "3M",
    "Yearly (1Y)": "1Y",
}


@st.cache_data(ttl=300, show_spinner=False)
def _load_snapshot(path: str, mtime: float) -> Optional[Dict[str, Any]]:
    del mtime  # used purely as cache-buster key
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _fmt_pct(val: Optional[float]) -> str:
    if val is None:
        return "—"
    return f"{val:+.2f}%"


def _style_pct_cols(df: pd.DataFrame, pct_cols: List[str]):
    def _color(v):
        if v is None or pd.isna(v):
            return "color:#64748b"
        try:
            num = float(str(v).replace("%", "").replace("+", "").replace(",", "").strip())
            if num > 0:
                return "color:#00e676;font-weight:600"
            if num < 0:
                return "color:#ff5252;font-weight:600"
        except Exception:
            pass
        return "color:#94a3b8"

    existing = [c for c in pct_cols if c in df.columns]
    styler = df.style
    if existing:
        styler = styler.map(_color, subset=existing)
    return styler


def _escape_md(text: str) -> str:
    return (text or "").replace("[", "\\[").replace("]", "\\]")


def _build_movers_df(indices: List[Dict[str, Any]], tf_key: str) -> pd.DataFrame:
    rows = []
    for rank, idx in enumerate(indices, start=1):
        ret = idx.get("returns", {})
        cat = idx.get("catalysts") or {}
        by_tf = (cat.get("by_tf") or {}).get(tf_key) or {}
        attrib = by_tf.get("attribution")
        if not attrib:
            movers = (idx.get("top_movers_by_tf") or {}).get(tf_key, [])[:2]
            if movers:
                attrib = "Led by " + " & ".join(
                    f"{m['ticker']} ({m['ret_pct']:+.1f}%, {m['wt_pct']:.1f}% wt)" for m in movers
                )
            else:
                attrib = "Constituent price attribution unavailable"

        headline = by_tf.get("headline")
        source = by_tf.get("source")
        url = by_tf.get("url")
        if headline and source:
            reason = f"{attrib} | [{source}] {headline}"
        else:
            reason = f"{attrib} | Check NSE/Screener links below"

        if not url and cat.get("lead_ticker"):
            url = f"https://www.nseindia.com/get-quotes/equity?symbol={urllib.parse.quote(cat['lead_ticker'])}"

        rows.append({
            "Rank": rank,
            "Custom Index Name": idx["name"],
            "Sector": idx["sector"],
            "Wave": idx["wave"].replace("Official NSE 197", "NSE 197").replace("Wave 1: Emerging (+48)", "Wave 1").replace("Wave 2: Deep-Dive (+55)", "Wave 2"),
            "F&O Tier": idx["derivatives_tier"].replace("High F&O Depth (>=70%)", "High F&O"),
            "Live Level": round(float(idx["live_level"]), 2) if idx["live_level"] is not None else None,
            "1D %": ret.get("1D"),
            "1W %": ret.get("1W"),
            "1M %": ret.get("1M"),
            "3M %": ret.get("3M"),
            "1Y %": ret.get("1Y"),
            "Top-1 %": idx["live_top1_pct"],
            "Top-3 %": idx["live_top3_pct"],
            "Valid Reason / Insight": reason,
            "Source Link": url or "",
        })
    return pd.DataFrame(rows)


def _render_catalyst_details(indices: List[Dict[str, Any]], tf_key: str, title: str) -> None:
    with st.expander(f"🔎 {title} — Verified Source Headlines & Portal Links (NSE / Screener / Moneycontrol / CNBC-TV18)", expanded=False):
        for rank, idx in enumerate(indices, start=1):
            cat = idx.get("catalysts") or {}
            by_tf = (cat.get("by_tf") or {}).get(tf_key) or {}
            r_val = idx.get("returns", {}).get(tf_key)
            color = "#00e676" if (r_val is not None and r_val >= 0) else "#ff5252"
            r_str = _fmt_pct(r_val)
            attrib = by_tf.get("attribution", "")

            st.markdown(
                f"<div style='padding:8px 12px;margin:6px 0;background:rgba(255,255,255,.03);"
                f"border:1px solid rgba(255,255,255,.08);border-radius:10px;'>"
                f"<b>#{rank} {idx['name']}</b> "
                f"<span style='color:{color};font-weight:700;'>({r_str})</span> "
                f"<span style='color:#94a3b8;font-size:12px;'>· {idx['sector']} · {idx['total_stocks']} stocks · "
                f"Live Top-1: {idx['live_top1_pct']:.1f}% | Top-3: {idx['live_top3_pct']:.1f}%</span><br/>"
                f"<span style='color:#cbd5e1;font-size:12.5px;'>{attrib}</span>"
                f"</div>",
                unsafe_allow_html=True,
            )

            articles = cat.get("articles") or []
            if articles:
                lines = []
                for art in articles[:3]:
                    pub = f" · *{art['published']}*" if art.get("published") else ""
                    lines.append(f"  - **`{art['source']}`** [{_escape_md(art['title'])}]({art['url']}){pub}")
                st.markdown("\n".join(lines))

            qlinks = cat.get("quick_links") or []
            if qlinks:
                link_md = " · ".join(f"[{q['label']}]({q['url']})" for q in qlinks)
                st.caption(f"Direct Portals ({cat.get('lead_ticker', '')}): {link_md}")


def _build_stock_extremes_dfs(
    filtered_indices: List[Dict[str, Any]],
    rank_tf: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    gainer_rows: List[Dict[str, Any]] = []
    loser_rows: List[Dict[str, Any]] = []

    for idx in filtered_indices:
        cons = idx.get("constituents") or []
        n = len(cons)
        if n == 0:
            gainer_rows.append({
                "Custom Index": idx["name"],
                "Sector": idx["sector"],
                "Rank": None,
                "NSE Ticker": "—",
                "F&O": "—",
                "Base Wt %": None,
                "Live Wt %": None,
                "LTP (₹)": None,
                "Weekly (1W %)": None,
                "Monthly (1M %)": None,
                "Quarterly (3M %)": None,
                "Yearly (1Y %)": None,
                "Note": "Unlisted (0 stocks)",
            })
            continue

        priced = [c for c in cons if c.get("returns", {}).get(rank_tf) is not None]
        if not priced:
            # Fall back to any constituent sorted by live weight so index is still visible
            fallback_note = f"No {rank_tf} price history"
            for i, c in enumerate(cons[:5], start=1):
                r = c.get("returns", {})
                gainer_rows.append({
                    "Custom Index": idx["name"],
                    "Sector": idx["sector"],
                    "Rank": i,
                    "NSE Ticker": c["ticker"],
                    "F&O": "F&O" if c["fo_eligible"] else "Cash",
                    "Base Wt %": c["base_weight_pct"],
                    "Live Wt %": c["live_weight_pct"],
                    "LTP (₹)": c["ltp"],
                    "Weekly (1W %)": r.get("1W"),
                    "Monthly (1M %)": r.get("1M"),
                    "Quarterly (3M %)": r.get("3M"),
                    "Yearly (1Y %)": r.get("1Y"),
                    "Note": fallback_note,
                })
            continue

        sorted_desc = sorted(priced, key=lambda c: c["returns"][rank_tf], reverse=True)
        top5 = sorted_desc[:5]
        # Avoid overlapping stocks between Top 5 & Top 3 when possible (show exact remaining for N=2..7)
        top5_tickers = {c["ticker"] for c in top5}
        if len(sorted_desc) == 1:
            bot3 = []
            note_g = "Monopoly (1 stock)"
        elif len(sorted_desc) <= 8:
            rem = [c for c in reversed(sorted_desc) if c["ticker"] not in top5_tickers]
            bot3 = rem[:3]
            note_g = f"Micro-index ({n} stocks)"
        else:
            bot3 = list(reversed(sorted_desc))[:3]
            note_g = ""

        for rank, c in enumerate(top5, start=1):
            r = c.get("returns", {})
            gainer_rows.append({
                "Custom Index": idx["name"],
                "Sector": idx["sector"],
                "Rank": rank,
                "NSE Ticker": c["ticker"],
                "F&O": "F&O" if c["fo_eligible"] else "Cash",
                "Base Wt %": c["base_weight_pct"],
                "Live Wt %": c["live_weight_pct"],
                "LTP (₹)": c["ltp"],
                "Weekly (1W %)": r.get("1W"),
                "Monthly (1M %)": r.get("1M"),
                "Quarterly (3M %)": r.get("3M"),
                "Yearly (1Y %)": r.get("1Y"),
                "Note": note_g,
            })

        note_l = f"Micro-index ({n} stocks — non-overlapping)" if (0 < len(sorted_desc) <= 8 and bot3) else ""
        for rank, c in enumerate(bot3, start=1):
            r = c.get("returns", {})
            loser_rows.append({
                "Custom Index": idx["name"],
                "Sector": idx["sector"],
                "Rank": rank,
                "NSE Ticker": c["ticker"],
                "F&O": "F&O" if c["fo_eligible"] else "Cash",
                "Base Wt %": c["base_weight_pct"],
                "Live Wt %": c["live_weight_pct"],
                "LTP (₹)": c["ltp"],
                "Weekly (1W %)": r.get("1W"),
                "Monthly (1M %)": r.get("1M"),
                "Quarterly (3M %)": r.get("3M"),
                "Yearly (1Y %)": r.get("1Y"),
                "Note": note_l,
            })

    return pd.DataFrame(gainer_rows), pd.DataFrame(loser_rows)


def _run_local_update(rebalance: bool = False) -> tuple[bool, str]:
    cmd = [sys.executable, UPDATER_SCRIPT]
    if rebalance:
        cmd.append("--rebalance")
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600, cwd=ROOT_DIR)
        out = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
        return proc.returncode == 0, out.strip()
    except Exception as exc:
        return False, str(exc)


def _render_kpi_strip(snapshot: Dict[str, Any]) -> None:
    s = snapshot["summary"]
    as_of = snapshot.get("as_of_date", "—")
    last_reb = snapshot.get("last_rebalance_date", "—")
    next_reb = snapshot.get("next_rebalance_date", "—")
    breaches = s.get("drift_breaches_count", 0)

    c1, c2, c3, c4, c5, c6 = st.columns(6)
    c1.metric("Custom Indices", f"{s['total_indices']}", f"{s['active_indices']} live")
    c2.metric("1D Breadth (A / D)", f"{s['advancers_1d']} / {s['decliners_1d']}", f"{s.get('unchanged_1d', 0)} flat")
    c3.metric("Priced NSE Tickers", f"{s['unique_tickers_priced']:,} / {s['unique_tickers_total']:,}", f"{s.get('bse_fallback_count', 0)} BSE fallback")
    c4.metric("Price As-Of Date", as_of, "Base = 1000.00")
    c5.metric("Last Q-Rebalance", last_reb, f"Next: {next_reb}")
    c6.metric("Drift Above Cap*", f"{breaches}", "Resets at Q-Rebalance", delta_color="inverse" if breaches else "normal")


def _render_sector_summary_table(indices: List[Dict[str, Any]]) -> None:
    sector_map: Dict[str, Dict[str, Any]] = {}
    for idx in indices:
        sec = idx["sector"]
        d = sector_map.setdefault(sec, {
            "Sector": sec,
            "Indices": 0,
            "Total Stocks": 0,
            "F&O Mappings": 0,
            "Capped (33/62)": 0,
            "r1d": [], "r1w": [], "r1m": [], "r3m": [], "r1y": [],
        })
        d["Indices"] += 1
        d["Total Stocks"] += idx["total_stocks"]
        d["F&O Mappings"] += idx["fo_stocks"]
        if "33%/62% Capped" in idx["capping_status"]:
            d["Capped (33/62)"] += 1
        for k, key in (("1D", "r1d"), ("1W", "r1w"), ("1M", "r1m"), ("3M", "r3m"), ("1Y", "r1y")):
            v = idx["returns"].get(k)
            if v is not None:
                d[key].append(v)

    rows = []
    for d in sector_map.values():
        avg = lambda xs: round(sum(xs) / len(xs), 2) if xs else None
        rows.append({
            "NSE Tier-2 Sector": d["Sector"],
            "Custom Indices": d["Indices"],
            "Stock Mappings": d["Total Stocks"],
            "F&O Mappings": d["F&O Mappings"],
            "F&O %": round(d["F&O Mappings"] / d["Total Stocks"] * 100, 1) if d["Total Stocks"] else 0.0,
            "33/62 Capped": d["Capped (33/62)"],
            "Avg 1D %": avg(d["r1d"]),
            "Avg 1W %": avg(d["r1w"]),
            "Avg 1M %": avg(d["r1m"]),
            "Avg 3M %": avg(d["r3m"]),
            "Avg 1Y %": avg(d["r1y"]),
        })
    df_sec = pd.DataFrame(rows).sort_values("Avg 1D %", ascending=False, na_position="last")
    st.dataframe(
        _style_pct_cols(df_sec, ["Avg 1D %", "Avg 1W %", "Avg 1M %", "Avg 3M %", "Avg 1Y %"]),
        width="stretch",
        hide_index=True,
        column_config={
            "F&O %": st.column_config.NumberColumn(format="%.1f%%"),
            "Avg 1D %": st.column_config.NumberColumn(format="%+.2f%%"),
            "Avg 1W %": st.column_config.NumberColumn(format="%+.2f%%"),
            "Avg 1M %": st.column_config.NumberColumn(format="%+.2f%%"),
            "Avg 3M %": st.column_config.NumberColumn(format="%+.2f%%"),
            "Avg 1Y %": st.column_config.NumberColumn(format="%+.2f%%"),
        },
    )


def _render_index_deep_dive(indices: List[Dict[str, Any]]) -> None:
    names = [i["name"] for i in indices]
    selected_name = st.selectbox(
        "Inspect any Custom Index (Model A Weights, Capping Factors ≤ 1.000000 & 65D Chart)",
        options=names,
        index=0,
        key="ci_deep_dive_select",
    )
    idx = next((i for i in indices if i["name"] == selected_name), None)
    if not idx:
        return

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Live Index Level", f"{idx['live_level']:,.2f}" if idx["live_level"] is not None else "—", f"Divisor: {idx['base_divisor']:.4f}")
    m2.metric("1D / 1W", f"{_fmt_pct(idx['returns'].get('1D'))} / {_fmt_pct(idx['returns'].get('1W'))}")
    m3.metric("1M / 3M", f"{_fmt_pct(idx['returns'].get('1M'))} / {_fmt_pct(idx['returns'].get('3M'))}")
    m4.metric("1Y Return", _fmt_pct(idx["returns"].get("1Y")))
    m5.metric("Top-1 / Top-3 (Live)", f"{idx['live_top1_pct']:.2f}% / {idx['live_top3_pct']:.2f}%", idx["capping_status"])

    cons = idx.get("constituents") or []
    if not cons:
        st.info("`Securitisation` currently has 0 listed NSE constituents (Unlisted).")
        return

    col_chart1, col_chart2 = st.columns(2)
    with col_chart1:
        spark = idx.get("sparkline") or []
        sdates = idx.get("sparkline_dates") or []
        if spark and sdates:
            line_col = "#00e676" if spark[-1] >= spark[0] else "#ff5252"
            fig = go.Figure()
            fig.add_trace(go.Scatter(
                x=sdates, y=spark, mode="lines", name=idx["name"],
                line=dict(color=line_col, width=2.2),
                fill="tozeroy",
                fillcolor="rgba(0,230,118,0.08)" if spark[-1] >= spark[0] else "rgba(255,82,82,0.08)",
            ))
            fig.add_hline(y=1000, line_dash="dot", line_color="#94a3b8", annotation_text="Base 1000")
            fig.update_layout(
                title=f"{idx['name']} — Recent Level History",
                template="plotly_dark",
                height=310,
                margin=dict(l=10, r=10, t=40, b=10),
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(15,23,42,0.4)",
            )
            st.plotly_chart(fig, width="stretch")

    with col_chart2:
        top_c = cons[:10]
        fig_w = go.Figure()
        fig_w.add_trace(go.Bar(
            name="Base Capped Wt %",
            x=[c["ticker"] for c in top_c],
            y=[c["base_weight_pct"] for c in top_c],
            marker_color="#3b82f6",
        ))
        fig_w.add_trace(go.Bar(
            name="Live Drifted Wt %",
            x=[c["ticker"] for c in top_c],
            y=[c["live_weight_pct"] for c in top_c],
            marker_color="#a78bfa",
        ))
        if idx["total_stocks"] >= 4:
            fig_w.add_hline(y=33.0, line_dash="dash", line_color="#f59e0b", annotation_text="NSE 33% Cap")
        fig_w.update_layout(
            title="Top-10 Constituents: Base Capped vs Live Drifted Weight %",
            barmode="group",
            template="plotly_dark",
            height=310,
            margin=dict(l=10, r=10, t=40, b=10),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(15,23,42,0.4)",
            legend=dict(orientation="h", y=1.12),
        )
        st.plotly_chart(fig_w, width="stretch")

    # Full constituents table
    c_rows = []
    for c in cons:
        r = c.get("returns", {})
        t = c["ticker"]
        c_rows.append({
            "Ticker": t,
            "F&O": "F&O Eligible" if c["fo_eligible"] else "Cash Only",
            "IWF (6-dec)": c["iwf"],
            "Raw FF Wt %": c["raw_weight_pct"],
            "Capping Factor (≤1)": c["capping_factor"],
            "Base Wt %": c["base_weight_pct"],
            "Live Wt %": c["live_weight_pct"],
            "Drift (pp)": c["drift_pct_pt"],
            "LTP (₹)": c["ltp"],
            "1W %": r.get("1W"),
            "1M %": r.get("1M"),
            "3M %": r.get("3M"),
            "1Y %": r.get("1Y"),
            "NSE": f"https://www.nseindia.com/get-quotes/equity?symbol={urllib.parse.quote(t)}",
            "Screener": f"https://www.screener.in/company/{urllib.parse.quote(t)}/consolidated/",
        })
    df_c = pd.DataFrame(c_rows)
    st.dataframe(
        _style_pct_cols(df_c, ["Drift (pp)", "1W %", "1M %", "3M %", "1Y %"]),
        width="stretch",
        hide_index=True,
        column_config={
            "IWF (6-dec)": st.column_config.NumberColumn(format="%.6f"),
            "Capping Factor (≤1)": st.column_config.NumberColumn(format="%.6f"),
            "Raw FF Wt %": st.column_config.NumberColumn(format="%.2f%%"),
            "Base Wt %": st.column_config.NumberColumn(format="%.2f%%"),
            "Live Wt %": st.column_config.NumberColumn(format="%.2f%%"),
            "Drift (pp)": st.column_config.NumberColumn(format="%+.2f"),
            "LTP (₹)": st.column_config.NumberColumn(format="₹%.2f"),
            "1W %": st.column_config.NumberColumn(format="%+.2f%%"),
            "1M %": st.column_config.NumberColumn(format="%+.2f%%"),
            "3M %": st.column_config.NumberColumn(format="%+.2f%%"),
            "1Y %": st.column_config.NumberColumn(format="%+.2f%%"),
            "NSE": st.column_config.LinkColumn("NSE", display_text="Quote"),
            "Screener": st.column_config.LinkColumn("Screener", display_text="View"),
        },
    )


def render_custom_indices_tab() -> None:
    st.markdown(
        """
        <div style="background:linear-gradient(135deg,rgba(14,165,233,.18),rgba(99,102,241,.18));
                    border:1px solid rgba(56,189,248,.30);border-radius:14px;padding:16px 22px;margin-bottom:14px;">
            <div style="font-size:20px;font-weight:800;color:#f8fafc;">
                📐 300 Custom Indices — NSE Model A Production v2.0
            </div>
            <div style="font-size:12.5px;color:#cbd5e1;margin-top:4px;">
                6-Dec IWF Free-Float MCap · Iterative 33%/62% Capping (Factors ≤ 1.000000) ·
                Daily Price-Drift Tracking · Scheduled Quarterly Rebalance (Pillar 7 Divisor Continuity) ·
                Verified Multi-Source Catalysts
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not os.path.exists(DATA_PATH):
        st.warning("`data/custom_indices_data.json` not found yet. Click below to run the initial ingestion.")
        if st.button("🚀 Build Custom Indices Dataset Now", key="ci_init_btn"):
            with st.spinner("Fetching 1,359 NSE tickers & verified catalysts (may take ~1–3 minutes)..."):
                ok, log = _run_local_update(rebalance=False)
            if ok:
                st.success("Dataset built successfully!")
                st.cache_data.clear()
                st.rerun()
            else:
                st.error(f"Update failed:\n{log[-1500:]}")
        return

    mtime = os.path.getmtime(DATA_PATH)
    snapshot = _load_snapshot(DATA_PATH, mtime)
    if not snapshot:
        st.error("Failed to load Custom Indices snapshot.")
        return

    indices = snapshot.get("indices", [])
    _render_kpi_strip(snapshot)
    st.caption(
        "*Per Methodology Pillar 8, daily price moves naturally drift weights while capping factors stay frozen "
        f"until the next **Scheduled Quarterly Rebalance ({snapshot.get('next_rebalance_date', '—')})**, "
        "when Pillar 7 adjusts the Base Divisor and resets all 300 indices cleanly back to NSE's 33%/62% limits. "
        f"Source workbook: `{snapshot.get('source_workbook', 'Production_v2.xlsx')}` · "
        f"Last synced: `{snapshot.get('generated_at', '')[:19].replace('T', ' ')} UTC`."
    )

    # =========================================================================
    # PART 1: INDEX OVERVIEW & TOP 15 GAINERS / TOP 15 LOSERS + CATALYSTS
    # =========================================================================
    st.markdown(
        """
        <div style="margin:22px 0 10px 0;padding:10px 16px;border-left:4px solid #3b82f6;
                    background:rgba(59,130,246,.08);border-radius:0 10px 10px 0;">
            <div style="font-size:16px;font-weight:800;color:#f8fafc;">
                PART 1 — Custom Indices Performance Leaders &amp; Laggards
            </div>
            <div style="font-size:12px;color:#94a3b8;">
                Table 1 (Sector Summary) · Table 2 (Top 15 Gainer Indices) · Table 3 (Top 15 Loser Indices) with verified reasons from NSE Portal, Moneycontrol, Screener.in, CNBC-TV18 &amp; major financial sources
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with st.expander("📋 Table 1 — Model A 22-Sector Summary (Overview across 300 Custom Indices)", expanded=False):
        _render_sector_summary_table(indices)

    tf_col1, tf_col2 = st.columns([3, 2])
    with tf_col1:
        tf_label = st.radio(
            "Select Ranking Timeframe for Top 15 Gainers & Top 15 Losers",
            options=list(TF_OPTIONS.keys()),
            index=0,
            horizontal=True,
            key="ci_movers_tf",
        )
    tf_key = TF_OPTIONS[tf_label]
    with tf_col2:
        wave_filter_p1 = st.selectbox(
            "Filter Wave (Part 1)",
            ["All Waves (300)", "Official NSE 197", "Wave 1: Emerging (+48)", "Wave 2: Deep-Dive (+55)"],
            key="ci_wave_p1",
        )

    p1_pool = [
        i for i in indices
        if i["total_stocks"] > 0
        and i.get("returns", {}).get(tf_key) is not None
        and (wave_filter_p1 == "All Waves (300)" or i["wave"] == wave_filter_p1)
    ]
    p1_pool.sort(key=lambda x: x["returns"][tf_key], reverse=True)
    top15_gainers = p1_pool[:15]
    top15_losers = list(reversed(p1_pool[-15:])) if len(p1_pool) >= 15 else list(reversed(p1_pool))

    mover_col_config = {
        "Live Level": st.column_config.NumberColumn(format="%.2f"),
        "1D %": st.column_config.NumberColumn(format="%+.2f%%"),
        "1W %": st.column_config.NumberColumn(format="%+.2f%%"),
        "1M %": st.column_config.NumberColumn(format="%+.2f%%"),
        "3M %": st.column_config.NumberColumn(format="%+.2f%%"),
        "1Y %": st.column_config.NumberColumn(format="%+.2f%%"),
        "Top-1 %": st.column_config.NumberColumn(format="%.2f%%"),
        "Top-3 %": st.column_config.NumberColumn(format="%.2f%%"),
        "Valid Reason / Insight": st.column_config.TextColumn(width="large"),
        "Source Link": st.column_config.LinkColumn("Source", display_text="Open"),
    }

    # TABLE 2: TOP 15 GAINER INDICES
    st.subheader(f"Table 2 — Top 15 Gainer Custom Indices ({tf_label})")
    if top15_gainers:
        df_g = _build_movers_df(top15_gainers, tf_key)
        st.dataframe(
            _style_pct_cols(df_g, ["1D %", "1W %", "1M %", "3M %", "1Y %"]),
            width="stretch",
            hide_index=True,
            height=560,
            column_config=mover_col_config,
        )
        _render_catalyst_details(top15_gainers, tf_key, f"Top 15 Gainers ({tf_label})")
    else:
        st.info(f"No custom indices have {tf_label} data for this filter.")

    st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)

    # TABLE 3: TOP 15 LOSER INDICES
    st.subheader(f"Table 3 — Top 15 Loser Custom Indices ({tf_label})")
    if top15_losers:
        df_l = _build_movers_df(top15_losers, tf_key)
        st.dataframe(
            _style_pct_cols(df_l, ["1D %", "1W %", "1M %", "3M %", "1Y %"]),
            width="stretch",
            hide_index=True,
            height=560,
            column_config=mover_col_config,
        )
        _render_catalyst_details(top15_losers, tf_key, f"Top 15 Losers ({tf_label})")
    else:
        st.info(f"No custom indices have {tf_label} data for this filter.")

    # All 300 Directory, Rebalance History & Methodology Guide
    with st.expander("⚙️ All 300 Custom Indices Directory, Quarterly Rebalance Audit & Methodology Guide", expanded=False):
        sub_dir, sub_reb, sub_meth = st.tabs([
            "All 300 Indices",
            "Rebalance History & Controls",
            "Methodology & Guide (9 Pillars)",
        ])
        with sub_dir:
            dir_rows = [{
                "Sr": i["sr_no"],
                "Custom Index Name": i["name"],
                "Sector": i["sector"],
                "Industry": i["industry"],
                "Wave": i["wave"],
                "Stocks": i["total_stocks"],
                "F&O": i["fo_stocks"],
                "F&O Wt %": i["fo_weight_pct"],
                "Live Level": i["live_level"],
                "1D %": i["returns"].get("1D"),
                "1W %": i["returns"].get("1W"),
                "1M %": i["returns"].get("1M"),
                "3M %": i["returns"].get("3M"),
                "1Y %": i["returns"].get("1Y"),
                "Base Top-1 %": i["top1_capped_pct"],
                "Live Top-1 %": i["live_top1_pct"],
                "Base Top-3 %": i["top3_capped_pct"],
                "Live Top-3 %": i["live_top3_pct"],
                "Divisor": i["base_divisor"],
                "Capping Status": i["capping_status"],
                "Drift Breach": "Yes (Due Q-Reb)" if i["drift_breach"] else "OK",
            } for i in indices]
            df_dir = pd.DataFrame(dir_rows)
            st.dataframe(
                _style_pct_cols(df_dir, ["1D %", "1W %", "1M %", "3M %", "1Y %"]),
                width="stretch",
                hide_index=True,
                height=460,
                column_config={
                    "F&O Wt %": st.column_config.NumberColumn(format="%.1f%%"),
                    "Live Level": st.column_config.NumberColumn(format="%.2f"),
                    "1D %": st.column_config.NumberColumn(format="%+.2f%%"),
                    "1W %": st.column_config.NumberColumn(format="%+.2f%%"),
                    "1M %": st.column_config.NumberColumn(format="%+.2f%%"),
                    "3M %": st.column_config.NumberColumn(format="%+.2f%%"),
                    "1Y %": st.column_config.NumberColumn(format="%+.2f%%"),
                    "Base Top-1 %": st.column_config.NumberColumn(format="%.2f%%"),
                    "Live Top-1 %": st.column_config.NumberColumn(format="%.2f%%"),
                    "Base Top-3 %": st.column_config.NumberColumn(format="%.2f%%"),
                    "Live Top-3 %": st.column_config.NumberColumn(format="%.2f%%"),
                    "Divisor": st.column_config.NumberColumn(format="%.4f"),
                },
            )
            st.download_button(
                "⬇️ Download All 300 Indices Summary (CSV)",
                df_dir.to_csv(index=False).encode("utf-8"),
                file_name="custom_300_indices_summary.csv",
                mime="text/csv",
            )

        with sub_reb:
            st.markdown(
                f"- **Schedule**: `{snapshot.get('rebalance_schedule', 'Quarterly (Mar 31, Jun 30, Sep 30, Dec 31)')}`\n"
                f"- **Last Rebalance Date**: `{snapshot.get('last_rebalance_date', '—')}`\n"
                f"- **Next Scheduled Quarterly Rebalance**: `{snapshot.get('next_rebalance_date', '—')}`\n"
                "- **Automation**: GitHub Actions runs daily post-market Mon–Fri at **4:30 PM IST (11:00 UTC)** and automatically executes the Pillar 7 Quarterly Rebalance on quarter-end."
            )
            btn_c1, btn_c2 = st.columns(2)
            with btn_c1:
                if st.button("🔄 Run Daily Price Sync Now", key="ci_sync_now"):
                    with st.spinner("Updating daily prices for 1,359 NSE tickers & catalysts..."):
                        ok, log = _run_local_update(rebalance=False)
                    if ok:
                        st.success("Daily sync complete!")
                        st.cache_data.clear()
                        st.rerun()
                    else:
                        st.error(log[-1200:])
            with btn_c2:
                if st.button("⚖️ Force Quarterly Rebalance (Pillar 7 Reset)", key="ci_rebal_now"):
                    with st.spinner("Re-solving 33%/62% capping factors (≤ 1.000000) & adjusting divisors..."):
                        ok, log = _run_local_update(rebalance=True)
                    if ok:
                        st.success("Quarterly rebalance complete — all 300 indices reset to NSE 33%/62% limits!")
                        st.cache_data.clear()
                        st.rerun()
                    else:
                        st.error(log[-1200:])

            hist = snapshot.get("rebalance_history") or []
            if hist:
                st.markdown("**Rebalance Audit Log**")
                hist_df = pd.DataFrame([
                    {
                        "Date": h.get("date"),
                        "Event Type": h.get("type"),
                        "Indices": h.get("indices_total"),
                        "Capped": h.get("indices_capped"),
                        "Max Continuity Gap %": h.get("max_continuity_gap_pct", 0.0),
                        "Notes": h.get("note", f"{len(h.get('sample_adjustments', []))} sample divisor logs"),
                    }
                    for h in reversed(hist)
                ])
                st.dataframe(hist_df, width="stretch", hide_index=True)

        with sub_meth:
            meth = snapshot.get("methodology") or []
            if meth:
                st.dataframe(pd.DataFrame(meth), width="stretch", hide_index=True)

    # =========================================================================
    # PART 2: TOP 5 PERFORMING & TOP 3 LOSER STOCKS PER CUSTOM INDEX
    # =========================================================================
    st.markdown("---")
    st.markdown(
        """
        <div style="margin:18px 0 12px 0;padding:10px 16px;border-left:4px solid #a855f7;
                    background:rgba(168,85,247,.09);border-radius:0 10px 10px 0;">
            <div style="font-size:16px;font-weight:800;color:#f8fafc;">
                PART 2 — Constituent Leaders &amp; Laggards Across All 300 Custom Indices
            </div>
            <div style="font-size:12px;color:#94a3b8;">
                Table 4 (Top 5 Performing Stocks from Each Custom Index) · Table 5 (Top 3 Loser Stocks from Each Custom Index) with Weekly (1W), Monthly (1M), Quarterly (3M) &amp; Yearly (1Y) returns + Single-Index Deep-Dive
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    fc1, fc2, fc3, fc4 = st.columns([2, 2, 2, 2])
    all_sectors = ["All Sectors (22)"] + sorted({i["sector"] for i in indices})
    all_waves = ["All Waves (300)", "Official NSE 197", "Wave 1: Emerging (+48)", "Wave 2: Deep-Dive (+55)"]
    with fc1:
        sel_sector = st.selectbox("Sector (NSE Tier 2)", all_sectors, key="ci_p2_sector")
    with fc2:
        sel_wave = st.selectbox("Classification Wave", all_waves, key="ci_p2_wave")
    with fc3:
        stock_rank_label = st.selectbox("Rank Constituents By", list(STOCK_TF_OPTIONS.keys()), index=0, key="ci_p2_rank_tf")
    with fc4:
        search_q = st.text_input("Search Index Name or Ticker", placeholder="e.g. Defence, HAL, Bank...", key="ci_p2_search").strip().upper()

    stock_rank_tf = STOCK_TF_OPTIONS[stock_rank_label]
    filtered_indices = []
    for i in indices:
        if sel_sector != "All Sectors (22)" and i["sector"] != sel_sector:
            continue
        if sel_wave != "All Waves (300)" and i["wave"] != sel_wave:
            continue
        if search_q:
            match_idx = search_q in i["name"].upper() or search_q in i["industry"].upper()
            match_tkr = any(search_q in c["ticker"].upper() for c in i.get("constituents", []))
            if not (match_idx or match_tkr):
                continue
        filtered_indices.append(i)

    st.caption(f"Showing **{len(filtered_indices)}** of **{len(indices)}** custom indices · Constituents ranked by **{stock_rank_label}** return (all 4 horizons shown).")

    df_top5, df_bot3 = _build_stock_extremes_dfs(filtered_indices, stock_rank_tf)
    stock_col_cfg = {
        "Rank": st.column_config.NumberColumn(format="%d"),
        "Base Wt %": st.column_config.NumberColumn(format="%.2f%%"),
        "Live Wt %": st.column_config.NumberColumn(format="%.2f%%"),
        "LTP (₹)": st.column_config.NumberColumn(format="₹%.2f"),
        "Weekly (1W %)": st.column_config.NumberColumn(format="%+.2f%%"),
        "Monthly (1M %)": st.column_config.NumberColumn(format="%+.2f%%"),
        "Quarterly (3M %)": st.column_config.NumberColumn(format="%+.2f%%"),
        "Yearly (1Y %)": st.column_config.NumberColumn(format="%+.2f%%"),
    }
    ret_cols = ["Weekly (1W %)", "Monthly (1M %)", "Quarterly (3M %)", "Yearly (1Y %)"]

    # TABLE 4: TOP 5 PERFORMING STOCKS PER CUSTOM INDEX
    h1, d1 = st.columns([5, 1], vertical_alignment="center")
    with h1:
        st.markdown(f"#### Table 4 — Top 5 Performing Stocks from Each Custom Index ({len(df_top5):,} rows)")
    with d1:
        if not df_top5.empty:
            st.download_button(
                "⬇️ CSV",
                df_top5.to_csv(index=False).encode("utf-8"),
                file_name=f"custom_indices_top5_gainers_{stock_rank_tf}.csv",
                mime="text/csv",
                key="ci_dl_top5",
            )
    if not df_top5.empty:
        st.dataframe(
            _style_pct_cols(df_top5, ret_cols),
            width="stretch",
            hide_index=True,
            height=520,
            column_config=stock_col_cfg,
        )
    else:
        st.info("No matching indices for this filter.")

    st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)

    # TABLE 5: TOP 3 LOSER STOCKS PER CUSTOM INDEX
    h2, d2 = st.columns([5, 1], vertical_alignment="center")
    with h2:
        st.markdown(f"#### Table 5 — Top 3 Loser Stocks from Each Custom Index ({len(df_bot3):,} rows)")
    with d2:
        if not df_bot3.empty:
            st.download_button(
                "⬇️ CSV",
                df_bot3.to_csv(index=False).encode("utf-8"),
                file_name=f"custom_indices_top3_losers_{stock_rank_tf}.csv",
                mime="text/csv",
                key="ci_dl_bot3",
            )
    if not df_bot3.empty:
        st.dataframe(
            _style_pct_cols(df_bot3, ret_cols),
            width="stretch",
            hide_index=True,
            height=480,
            column_config=stock_col_cfg,
        )
    else:
        st.info("No matching loser rows for this filter.")

    # SINGLE-INDEX DEEP DIVE
    st.markdown("<div style='height:16px'></div>", unsafe_allow_html=True)
    with st.expander("🔬 Single-Index Deep-Dive Inspector (65-Day Level Chart, Base vs Live Weight Caps & Full Constituents)", expanded=True):
        _render_index_deep_dive(filtered_indices if filtered_indices else indices)
