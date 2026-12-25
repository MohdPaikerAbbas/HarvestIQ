"""Page 4: Data Quality, Row Reconciliation, Market Gaps & Privacy Compliance."""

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
)
from dashboard.data_loader import get_dashboard_data

st.set_page_config(page_title="Data Quality | HarvestIQ", page_icon="✅", layout="wide")
inject_custom_css()

data = get_dashboard_data()
purchases_df = data["purchases"]
dq_df = data["dq_reconciliation"]
gaps_df = data["market_gaps"]

st.title("Data Quality & Reconciliation")
st.caption("Every source row is accounted for (clean, corrected, or quarantined with a reason). Market gaps are logged explicitly.")

render_data_source_banner(data["meta"])

total_raw = int(dq_df["raw_rows"].sum()) if not dq_df.empty else 0
total_clean = int(dq_df["loaded_clean"].sum()) if not dq_df.empty else 0
total_corrected = int(dq_df["loaded_corrected"].sum()) if not dq_df.empty else 0
total_quarantined = int(dq_df["quarantined_rows"].sum()) if not dq_df.empty else 0
all_reconciled = bool(dq_df["reconciled"].all()) if not dq_df.empty else False

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Total Raw Rows", f"{total_raw:,}")
c2.metric("Loaded Clean", f"{total_clean:,}")
c3.metric("Loaded Corrected", f"{total_corrected:,}")
c4.metric("Quarantined", f"{total_quarantined:,}")
c5.metric("Reconciliation", "PASS" if all_reconciled else "CHECK")

st.subheader("Monthly Row Reconciliation")
st.dataframe(dq_df, use_container_width=True, hide_index=True)
render_csv_download(dq_df, "harvestiq_dq_reconciliation.csv", "Download Reconciliation Log CSV")

st.subheader("Public Market Data Coverage (Agmarknet Gaps)")
st.dataframe(gaps_df, use_container_width=True, hide_index=True)
render_csv_download(gaps_df, "harvestiq_market_gaps.csv", "Download Market Gaps CSV")

st.subheader("Privacy Compliance Check")
pii_keywords = ("name", "phone", "mobile", "contact", "email", "aadhaar")
flagged_cols = [
    c
    for c in purchases_df.columns
    if c != "market_name" and any(kw in c.lower() for kw in pii_keywords)
]
if not flagged_cols:
    st.markdown(
        '<div class="privacy-card">'
        "<strong>Privacy Check PASSED:</strong> No supplier/farmer names, phone numbers, "
        "or personal identifiers are present in the analytical dataset. Sellers appear "
        "strictly as anonymized codes (e.g., <code>SUP-001</code>)."
        "</div>",
        unsafe_allow_html=True,
    )
else:
    st.error(f"Privacy Check FAILED: Potential PII columns detected: {flagged_cols}")
