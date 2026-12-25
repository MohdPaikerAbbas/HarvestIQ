"""HarvestIQ Phase 1 — Executive Overview (Braj Oil & General Mills Pvt. Ltd.)."""

from __future__ import annotations

import sys
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from dashboard.components import (
    COLOR_BHARATPUR,
    COLOR_GATE,
    COLOR_MANDI,
    COLOR_MSP,
    COLOR_MSP_SHADE,
    apply_chart_theme,
    fmt_inr,
    fmt_inr_compact,
    inject_custom_css,
    render_csv_download,
    render_data_source_banner,
    render_rule_callout,
    render_sidebar_filters,
)
from dashboard.data_loader import get_dashboard_data
from dashboard.metrics import compute_kpis, summarize_by_channel, summarize_msp_impact

st.set_page_config(
    page_title="HarvestIQ — Braj Oil Analytics",
    page_icon="🌾",
    layout="wide",
    initial_sidebar_state="auto",
)

inject_custom_css()

data = get_dashboard_data()
purchases_df = data["purchases"]
meta = data["meta"]

st.title("HarvestIQ — Executive Overview")
st.caption("Braj Oil and General Mills Pvt. Ltd. · Mustard Procurement & Market Benchmark Analytics")

render_data_source_banner(meta)
render_rule_callout()

filtered = render_sidebar_filters(purchases_df)
if filtered.empty:
    st.warning("No transactions match the selected filters. Adjust sidebar filters to view metrics.")
    st.stop()

kpis = compute_kpis(filtered)

# KPI cards (2 rows x 3 cols for clean mobile readability)
r1c1, r1c2, r1c3 = st.columns(3)
r1c1.metric("Total Volume (Qtl)", f"{kpis['total_qty_qtl']:,.1f}", f"{kpis['total_lots']:,} lots")
r1c2.metric("Total Procurement Value", fmt_inr_compact(kpis["total_value_inr"]))
r1c3.metric("Avg 42%-Basis Price", f"{fmt_inr(kpis['avg_42_basis_price'])}/Qtl")

r2c1, r2c2, r2c3 = st.columns(3)
spread = kpis["avg_spread_vs_bharatpur"]
r2c1.metric(
    "Avg Spread vs Bharatpur",
    f"{fmt_inr(spread, 1)}/Qtl" if spread is not None else "—",
    delta="Below benchmark" if (spread is not None and spread < 0) else ("Above benchmark" if spread is not None else None),
    delta_color="inverse",
)
r2c2.metric("Gate Volume Share", f"{kpis['gate_share_pct']:.1f}%")
r2c3.metric(
    "Avg Oil Content",
    f"{kpis['avg_oil_pct']:.2f}%" if kpis["avg_oil_pct"] is not None else "—",
)

st.divider()

monthly = summarize_msp_impact(filtered)

chart_col1, chart_col2 = st.columns(2)

with chart_col1:
    st.subheader("Monthly Purchase Volume (Gate vs Mandi)")
    fig_vol = go.Figure()
    fig_vol.add_trace(
        go.Bar(name="Gate", x=monthly["month_label"], y=monthly["gate_qtl"], marker_color=COLOR_GATE)
    )
    fig_vol.add_trace(
        go.Bar(name="Mandi", x=monthly["month_label"], y=monthly["mandi_qtl"], marker_color=COLOR_MANDI)
    )
    for mrow in monthly.itertuples(index=False):
        if mrow.msp_centre_active:
            fig_vol.add_vrect(
                x0=mrow.month_label,
                x1=mrow.month_label,
                fillcolor=COLOR_MSP_SHADE,
                layer="below",
                line_width=14,
                line_color=COLOR_MSP_SHADE,
            )
    fig_vol.update_layout(barmode="stack", yaxis_title="Volume (Qtl)", xaxis_title="Month")
    st.plotly_chart(apply_chart_theme(fig_vol), use_container_width=True)
    st.caption("Shaded months indicate active MSP procurement centres.")

with chart_col2:
    st.subheader("42%-Basis Price vs Bharatpur & MSP")
    fig_price = go.Figure()
    fig_price.add_trace(
        go.Scatter(
            name="Avg 42%-Basis Price",
            x=monthly["month_label"],
            y=monthly["avg_42_basis_price"],
            mode="lines+markers",
            line=dict(color=COLOR_GATE, width=2.5),
        )
    )
    fig_price.add_trace(
        go.Scatter(
            name="Bharatpur Modal Price",
            x=monthly["month_label"],
            y=monthly["avg_bharatpur_price"],
            mode="lines+markers",
            line=dict(color=COLOR_BHARATPUR, width=2.2, dash="dash"),
        )
    )
    if monthly["msp_rate"].notna().any():
        fig_price.add_trace(
            go.Scatter(
                name="MSP Rate",
                x=monthly["month_label"],
                y=monthly["msp_rate"],
                mode="lines",
                line=dict(color=COLOR_MSP, width=1.8, dash="dot"),
            )
        )
    fig_price.update_layout(yaxis_title="Price (₹/Qtl)", xaxis_title="Month")
    st.plotly_chart(apply_chart_theme(fig_price), use_container_width=True)

st.subheader("Channel Summary (Fair 42%-Oil Comparison)")
channel_df = summarize_by_channel(filtered)
st.dataframe(channel_df, use_container_width=True, hide_index=True)
render_csv_download(channel_df, "harvestiq_channel_summary.csv", "Download Channel Summary CSV")
