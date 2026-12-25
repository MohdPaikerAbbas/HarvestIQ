"""Page 5: Printable / Exportable Management Report Views."""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from dashboard.components import (
    inject_custom_css,
    render_csv_download,
    render_data_source_banner,
    render_rule_callout,
    render_sidebar_filters,
)
from dashboard.data_loader import get_dashboard_data
from dashboard.metrics import summarize_by_channel, summarize_msp_impact

st.set_page_config(page_title="Reports & Exports | HarvestIQ", page_icon="📄", layout="wide")
inject_custom_css()

data = get_dashboard_data()
st.title("Report Views & CSV Exports")
st.caption("Management-ready summaries aligned to HarvestIQ reporting requirements (no PII included).")

render_data_source_banner(data["meta"])
render_rule_callout()

filtered = render_sidebar_filters(data["purchases"])
if filtered.empty:
    st.warning("No transactions match the selected filters.")
    st.stop()

st.subheader("1. Season Summary by Channel")
channel_summary = summarize_by_channel(filtered)
st.dataframe(channel_summary, use_container_width=True, hide_index=True)
render_csv_download(channel_summary, "braj_oil_season_summary_by_channel.csv", "Download Season Summary CSV")

st.divider()

st.subheader("2. Monthly Procurement & Benchmark Register")
monthly_register = summarize_msp_impact(filtered).rename(
    columns={
        "month_label": "Month",
        "msp_centre_active": "MSP Active",
        "gate_qtl": "Gate (Qtl)",
        "mandi_qtl": "Mandi (Qtl)",
        "total_qtl": "Total (Qtl)",
        "avg_42_basis_price": "Avg 42%-Basis (₹/Qtl)",
        "avg_bharatpur_price": "Avg Bharatpur (₹/Qtl)",
        "msp_rate": "MSP Rate (₹/Qtl)",
    }
)
st.dataframe(monthly_register, use_container_width=True, hide_index=True)
render_csv_download(monthly_register, "braj_oil_monthly_register.csv", "Download Monthly Register CSV")

st.divider()

st.subheader("3. Market-wise Price Comparison")
market_report = (
    filtered.groupby(["market_name", "channel"], as_index=False)
    .agg(
        Lots=("txn_id", "count"),
        Volume_Qtl=("qty_qtl", "sum"),
        Avg_Oil_Pct=("oil_pct", "mean"),
        Avg_Moisture_Pct=("moisture_pct", "mean"),
        Avg_Raw_Price=("raw_price_per_qtl", "mean"),
        Avg_42_Basis_Price=("price_42_basis", "mean"),
        Avg_Bharatpur=("bharatpur_modal_price", "mean"),
        Avg_Spread_vs_Bharatpur=("spread_vs_bharatpur", "mean"),
        Total_Value_INR=("total_value_inr", "sum"),
    )
    .round(2)
    .rename(
        columns={
            "market_name": "Market",
            "channel": "Channel",
            "Volume_Qtl": "Volume (Qtl)",
            "Avg_Oil_Pct": "Avg Oil (%)",
            "Avg_Moisture_Pct": "Avg Moisture (%)",
            "Avg_Raw_Price": "Avg Raw Price (₹/Qtl)",
            "Avg_42_Basis_Price": "Avg 42%-Basis Price (₹/Qtl)",
            "Avg_Bharatpur": "Avg Bharatpur (₹/Qtl)",
            "Avg_Spread_vs_Bharatpur": "Avg Spread vs Bharatpur (₹/Qtl)",
            "Total_Value_INR": "Total Value (₹)",
        }
    )
)
st.dataframe(market_report, use_container_width=True, hide_index=True)
render_csv_download(market_report, "braj_oil_market_benchmark_report.csv", "Download Market Benchmark CSV")
