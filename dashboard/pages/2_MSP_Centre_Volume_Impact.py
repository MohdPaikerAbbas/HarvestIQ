"""Page 2: MSP Centre Volume Impact Analysis."""

from __future__ import annotations

import sys
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

_REPO_ROOT = Path(__file__).resolve().parents[2]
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
    inject_custom_css,
    render_csv_download,
    render_data_source_banner,
    render_sidebar_filters,
)
from dashboard.data_loader import get_dashboard_data
from dashboard.metrics import compute_kpis, summarize_msp_impact

st.set_page_config(page_title="MSP Volume Impact | HarvestIQ", page_icon="🏛️", layout="wide")
inject_custom_css()

data = get_dashboard_data()
st.title("MSP Centre Volume Impact")
st.caption("Evaluate how active MSP procurement centres affect Braj Oil's buying volume, channel mix, and price.")

render_data_source_banner(data["meta"])

filtered = render_sidebar_filters(data["purchases"])
if filtered.empty:
    st.warning("No transactions match the selected filters.")
    st.stop()

kpis = compute_kpis(filtered)
monthly = summarize_msp_impact(filtered)

active_sub = filtered.loc[filtered["msp_centre_active"]]
avg_vs_msp = (
    float(active_sub["spread_vs_msp"].mean())
    if not active_sub.empty and active_sub["spread_vs_msp"].notna().any()
    else None
)

c1, c2, c3, c4 = st.columns(4)
c1.metric(
    "Avg Monthly Vol (MSP Active)",
    f"{kpis['msp_active_avg_monthly_qtl']:,.0f} Qtl" if kpis["msp_active_avg_monthly_qtl"] is not None else "—",
)
c2.metric(
    "Avg Monthly Vol (MSP Inactive)",
    f"{kpis['msp_inactive_avg_monthly_qtl']:,.0f} Qtl" if kpis["msp_inactive_avg_monthly_qtl"] is not None else "—",
)
c3.metric(
    "Volume Change (MSP Active vs Off)",
    f"{kpis['msp_volume_change_pct']:+.1f}%" if kpis["msp_volume_change_pct"] is not None else "—",
)
c4.metric(
    "Avg 42%-Basis vs MSP (Active)",
    f"{fmt_inr(avg_vs_msp, 1)}/Qtl" if avg_vs_msp is not None else "—",
)

# Show MSP source citation clearly
msp_sources = filtered["msp_source"].dropna().unique().tolist()
if msp_sources:
    st.caption(f"**MSP Source Citation:** {' | '.join(str(s) for s in msp_sources)}")

st.divider()

col1, col2 = st.columns(2)
with col1:
    st.subheader("Monthly Total Volume & MSP Window")
    fig_vol = go.Figure()
    bar_colors = [
        COLOR_MSP if active else COLOR_MANDI for active in monthly["msp_centre_active"]
    ]
    fig_vol.add_trace(
        go.Bar(
            name="Total Volume (Qtl)",
            x=monthly["month_label"],
            y=monthly["total_qtl"],
            marker_color=bar_colors,
        )
    )
    fig_vol.update_layout(yaxis_title="Volume (Qtl)", xaxis_title="Month")
    st.plotly_chart(apply_chart_theme(fig_vol), use_container_width=True)
    st.caption("Red bars denote months where MSP procurement centres were predominantly active.")

with col2:
    st.subheader("Channel Mix: MSP Active vs Inactive")
    mix = (
        filtered.groupby(["msp_centre_active", "channel"], as_index=False)["qty_qtl"]
        .sum()
    )
    mix["Period"] = mix["msp_centre_active"].map({True: "MSP Active", False: "MSP Inactive"})
    totals = mix.groupby("Period")["qty_qtl"].transform("sum")
    mix["Share (%)"] = (mix["qty_qtl"] / totals * 100.0).round(1)

    fig_mix = go.Figure()
    for ch, color in [("Gate", COLOR_GATE), ("Mandi", COLOR_MANDI)]:
        sub = mix.loc[mix["channel"] == ch]
        fig_mix.add_trace(
            go.Bar(name=ch, x=sub["Period"], y=sub["Share (%)"], marker_color=color, text=sub["Share (%)"].astype(str) + "%", textposition="inside")
        )
    fig_mix.update_layout(barmode="stack", yaxis_title="Volume Share (%)", xaxis_title="Period")
    st.plotly_chart(apply_chart_theme(fig_mix), use_container_width=True)

st.subheader("Monthly Price Benchmark vs MSP")
fig_p = go.Figure()
fig_p.add_trace(
    go.Scatter(
        name="Avg 42%-Basis Price",
        x=monthly["month_label"],
        y=monthly["avg_42_basis_price"],
        mode="lines+markers",
        line=dict(color=COLOR_GATE, width=2.4),
    )
)
fig_p.add_trace(
    go.Scatter(
        name="Bharatpur Modal Price",
        x=monthly["month_label"],
        y=monthly["avg_bharatpur_price"],
        mode="lines+markers",
        line=dict(color=COLOR_BHARATPUR, width=2.0, dash="dash"),
    )
)
if monthly["msp_rate"].notna().any():
    fig_p.add_trace(
        go.Scatter(
            name="MSP Rate",
            x=monthly["month_label"],
            y=monthly["msp_rate"],
            mode="lines",
            line=dict(color=COLOR_MSP, width=2.0, dash="dot"),
        )
    )
for mrow in monthly.itertuples(index=False):
    if mrow.msp_centre_active:
        fig_p.add_vrect(
            x0=mrow.month_label,
            x1=mrow.month_label,
            fillcolor=COLOR_MSP_SHADE,
            layer="below",
            line_width=14,
            line_color=COLOR_MSP_SHADE,
        )
fig_p.update_layout(yaxis_title="Price (₹/Qtl)", xaxis_title="Month")
st.plotly_chart(apply_chart_theme(fig_p, height=340), use_container_width=True)

st.subheader("Monthly MSP Impact Table")
st.dataframe(monthly, use_container_width=True, hide_index=True)
render_csv_download(monthly, "harvestiq_msp_impact.csv", "Download MSP Impact CSV")
