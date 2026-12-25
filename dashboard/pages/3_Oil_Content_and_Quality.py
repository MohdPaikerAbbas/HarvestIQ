"""Page 3: Oil Content, Moisture, and 42%-Basis Adjustment Analysis."""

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
from dashboard.metrics import OIL_BASIS_PCT, summarize_oil_bands

st.set_page_config(page_title="Oil & Quality | HarvestIQ", page_icon="🧪", layout="wide")
inject_custom_css()

data = get_dashboard_data()
st.title("Oil Content & Quality Analysis")
st.caption("Inspect oil % distribution, moisture profile, and how the 42% oil rule adjusts raw paid prices.")

render_data_source_banner(data["meta"])
render_rule_callout()

filtered = render_sidebar_filters(data["purchases"])
if filtered.empty:
    st.warning("No transactions match the selected filters.")
    st.stop()

c1, c2, c3, c4 = st.columns(4)
c1.metric("Avg Oil %", f"{filtered['oil_pct'].mean():.2f}%")
c2.metric("Lots Above 42% Oil", f"{(filtered['oil_pct'] >= OIL_BASIS_PCT).mean() * 100:.1f}%")
c3.metric("Avg Moisture %", f"{filtered['moisture_pct'].mean():.2f}%")
c4.metric(
    "Avg Price Adjustment",
    f"₹{(filtered['raw_price_per_qtl'] - filtered['price_42_basis']).mean():+.1f}/Qtl",
)

col1, col2 = st.columns(2)
with col1:
    st.subheader("Oil % Distribution by Channel")
    fig_hist = px.histogram(
        filtered,
        x="oil_pct",
        color="channel",
        nbins=28,
        barmode="overlay",
        opacity=0.65,
        color_discrete_map={"Gate": COLOR_GATE, "Mandi": COLOR_MANDI},
        labels={"oil_pct": "Oil Content (%)", "channel": "Channel"},
    )
    fig_hist.add_vline(
        x=OIL_BASIS_PCT,
        line_dash="dash",
        line_color=COLOR_BHARATPUR,
        annotation_text="42% Basis",
        annotation_position="top right",
    )
    fig_hist.update_layout(yaxis_title="Lots")
    st.plotly_chart(apply_chart_theme(fig_hist), use_container_width=True)

with col2:
    st.subheader("Raw vs 42%-Basis Price by Oil Band")
    band_df = summarize_oil_bands(filtered)
    fig_band = go.Figure()
    fig_band.add_trace(
        go.Bar(
            name="Avg Raw Price",
            x=band_df["Oil Band"].astype(str),
            y=band_df["Avg Raw Price (₹/Qtl)"],
            marker_color="#94A3B8",
        )
    )
    fig_band.add_trace(
        go.Bar(
            name="Avg 42%-Basis Price",
            x=band_df["Oil Band"].astype(str),
            y=band_df["Avg 42%-Basis Price (₹/Qtl)"],
            marker_color=COLOR_GATE,
        )
    )
    fig_band.update_layout(barmode="group", yaxis_title="Price (₹/Qtl)", xaxis_title="Oil Band")
    st.plotly_chart(apply_chart_theme(fig_band), use_container_width=True)

st.subheader("Moisture % Distribution by Channel")
fig_moist = px.box(
    filtered,
    x="channel",
    y="moisture_pct",
    color="channel",
    color_discrete_map={"Gate": COLOR_GATE, "Mandi": COLOR_MANDI},
    labels={"channel": "Channel", "moisture_pct": "Moisture (%)"},
)
st.plotly_chart(apply_chart_theme(fig_moist, height=300), use_container_width=True)

st.subheader("Oil Band Breakdown Table")
st.dataframe(band_df, use_container_width=True, hide_index=True)
render_csv_download(band_df, "harvestiq_oil_band_summary.csv", "Download Oil Band Summary CSV")
