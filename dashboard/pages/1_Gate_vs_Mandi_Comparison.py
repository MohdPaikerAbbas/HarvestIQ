"""Page 1: Gate vs Mandi Price Comparison (Raw vs 42% Oil-Basis)."""

from __future__ import annotations

import sys
from pathlib import Path

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from dashboard.components import (
    COLOR_BHARATPUR,
    COLOR_GATE,
    COLOR_MANDI,
    apply_chart_theme,
    inject_custom_css,
    render_csv_download,
    render_data_source_banner,
    render_rule_callout,
    render_sidebar_filters,
)
from dashboard.data_loader import get_dashboard_data

st.set_page_config(page_title="Gate vs Mandi | HarvestIQ", page_icon="⚖️", layout="wide")
inject_custom_css()

data = get_dashboard_data()
st.title("Gate vs Mandi Comparison")
st.caption("See why raw gate prices look different from mandi prices until normalized to a 42% oil basis.")

render_data_source_banner(data["meta"])
render_rule_callout()

filtered = render_sidebar_filters(data["purchases"])
if filtered.empty:
    st.warning("No transactions match the selected filters.")
    st.stop()

mode = st.radio(
    "Price Basis",
    options=["42% Oil-Basis Price (Fair Comparison)", "Raw Paid Price (Unadjusted)"],
    index=0,
    horizontal=True,
)
price_col = "price_42_basis" if mode.startswith("42%") else "raw_price_per_qtl"
y_label = "42%-Basis Price (₹/Qtl)" if mode.startswith("42%") else "Raw Paid Price (₹/Qtl)"

# Weekly trend comparing Gate, Mandi, and Bharatpur Modal Price
work = filtered.copy()
work["week_start"] = work["txn_date"].dt.to_period("W").apply(lambda p: p.start_time)

weekly_ch = (
    work.groupby(["week_start", "channel"], as_index=False)[price_col].mean()
)
weekly_bh = (
    work.groupby("week_start", as_index=False)["bharatpur_modal_price"].mean()
)

fig_trend = go.Figure()
for ch, color in [("Gate", COLOR_GATE), ("Mandi", COLOR_MANDI)]:
    sub = weekly_ch.loc[weekly_ch["channel"] == ch]
    if not sub.empty:
        fig_trend.add_trace(
            go.Scatter(
                name=f"{ch} ({'42% Basis' if price_col == 'price_42_basis' else 'Raw'})",
                x=sub["week_start"],
                y=sub[price_col],
                mode="lines",
                line=dict(color=color, width=2.3),
            )
        )
fig_trend.add_trace(
    go.Scatter(
        name="Bharatpur Modal Price",
        x=weekly_bh["week_start"],
        y=weekly_bh["bharatpur_modal_price"],
        mode="lines",
        line=dict(color=COLOR_BHARATPUR, width=2.0, dash="dash"),
    )
)
fig_trend.update_layout(yaxis_title=y_label, xaxis_title="Week")
st.subheader(f"Weekly Price Trend — {mode}")
st.plotly_chart(apply_chart_theme(fig_trend), use_container_width=True)

col1, col2 = st.columns(2)
with col1:
    st.subheader("Spread vs Bharatpur by Channel (42% Basis)")
    fig_box = px.box(
        filtered,
        x="channel",
        y="spread_vs_bharatpur",
        color="channel",
        color_discrete_map={"Gate": COLOR_GATE, "Mandi": COLOR_MANDI},
        labels={"channel": "Channel", "spread_vs_bharatpur": "Spread vs Bharatpur (₹/Qtl)"},
    )
    fig_box.add_hline(y=0, line_dash="dash", line_color=COLOR_BHARATPUR)
    st.plotly_chart(apply_chart_theme(fig_box), use_container_width=True)

with col2:
    st.subheader("Avg Spread vs Bharatpur by Market")
    mkt_summary = (
        filtered.groupby(["market_name", "channel"], as_index=False)
        .agg(
            Lots=("txn_id", "count"),
            Volume_Qtl=("qty_qtl", "sum"),
            Avg_Oil_Pct=("oil_pct", "mean"),
            Avg_Raw_Price=("raw_price_per_qtl", "mean"),
            Avg_42_Basis_Price=("price_42_basis", "mean"),
            Avg_Bharatpur=("bharatpur_modal_price", "mean"),
            Avg_Spread=("spread_vs_bharatpur", "mean"),
        )
        .sort_values("Avg_Spread")
    )
    fig_bar = px.bar(
        mkt_summary,
        x="market_name",
        y="Avg_Spread",
        color="channel",
        color_discrete_map={"Gate": COLOR_GATE, "Mandi": COLOR_MANDI},
        labels={"market_name": "Market", "Avg_Spread": "Avg Spread vs Bharatpur (₹/Qtl)"},
    )
    fig_bar.add_hline(y=0, line_dash="dash", line_color=COLOR_BHARATPUR)
    st.plotly_chart(apply_chart_theme(fig_bar), use_container_width=True)

st.subheader("Market-Level Comparison Table")
display_mkt = mkt_summary.rename(
    columns={
        "market_name": "Market",
        "channel": "Channel",
        "Volume_Qtl": "Volume (Qtl)",
        "Avg_Oil_Pct": "Avg Oil (%)",
        "Avg_Raw_Price": "Avg Raw (₹/Qtl)",
        "Avg_42_Basis_Price": "Avg 42%-Basis (₹/Qtl)",
        "Avg_Bharatpur": "Avg Bharatpur (₹/Qtl)",
        "Avg_Spread": "Avg Spread (₹/Qtl)",
    }
).round(2)
st.dataframe(display_mkt, use_container_width=True, hide_index=True)
render_csv_download(display_mkt, "harvestiq_market_comparison.csv", "Download Market Comparison CSV")
