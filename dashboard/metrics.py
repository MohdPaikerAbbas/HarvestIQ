"""Pure business logic and KPI calculations for Braj Oil (HarvestIQ Phase 1).

Zero Streamlit imports so every rule and KPI is directly unit-testable.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

OIL_BASIS_PCT: float = 42.0
OIL_ADJ_RATE_PER_FULL_PCT: float = 0.02


def normalize_price_to_42_oil(
    raw_price: pd.Series,
    oil_pct: pd.Series,
) -> pd.Series:
    """Normalize paid purchase price (INR/Qtl) to a 42% oil basis.

    Client rule (Braj Oil and General Mills Pvt. Ltd.):
        Every purchase is put on a 42% oil basis (2% of price for each full
        percent of oil above or below 42%) before gate and mandi buying are
        compared with the Bharatpur price.

    Example:
        - Oil = 43.0% (+1 full %) -> paid price includes +2% premium,
          so 42%-basis equivalent = raw_price / 1.02.
        - Oil = 43.9% (+1 full %, truncated toward zero) -> raw_price / 1.02.
        - Oil = 41.5% (0 full %) -> raw_price / 1.00 = raw_price.
        - Oil = 41.0% (-1 full %) -> raw_price / 0.98.
    """
    price_num = pd.to_numeric(raw_price, errors="coerce")
    oil_num = pd.to_numeric(oil_pct, errors="coerce")

    valid_mask = price_num.notna() & oil_num.notna() & (price_num > 0) & (oil_num > 0)
    full_pct_diff = np.trunc(oil_num - OIL_BASIS_PCT)
    factor = 1.0 + (OIL_ADJ_RATE_PER_FULL_PCT * full_pct_diff)

    result = pd.Series(np.nan, index=price_num.index, dtype="float64")
    safe_mask = valid_mask & (factor > 0)
    result.loc[safe_mask] = price_num.loc[safe_mask] / factor.loc[safe_mask]
    return result


def enrich_purchases(
    purchases_df: pd.DataFrame,
    market_df: pd.DataFrame,
) -> pd.DataFrame:
    """Join daily market benchmarks and compute derived HarvestIQ measures."""
    if purchases_df.empty:
        return purchases_df.copy()

    df = purchases_df.copy()
    df["txn_date"] = pd.to_datetime(df["txn_date"])

    mkt = market_df.copy()
    if not mkt.empty:
        mkt["txn_date"] = pd.to_datetime(mkt["txn_date"])
        join_cols = [
            c
            for c in [
                "txn_date",
                "bharatpur_modal_price",
                "bharatpur_arrivals_qtl",
                "msp_rate",
                "msp_source",
                "msp_centre_active",
            ]
            if c in mkt.columns
        ]
        # Avoid duplicate msp_centre_active if already present in purchases_df
        if "msp_centre_active" in df.columns and "msp_centre_active" in join_cols:
            join_cols.remove("msp_centre_active")
        df = df.merge(mkt[join_cols].drop_duplicates(subset=["txn_date"]), on="txn_date", how="left")
    else:
        for col in ["bharatpur_modal_price", "bharatpur_arrivals_qtl", "msp_rate", "msp_source"]:
            if col not in df.columns:
                df[col] = np.nan

    if "msp_centre_active" not in df.columns:
        df["msp_centre_active"] = False
    df["msp_centre_active"] = df["msp_centre_active"].fillna(False).astype(bool)

    df["oil_diff_full_pct"] = np.trunc(pd.to_numeric(df["oil_pct"], errors="coerce") - OIL_BASIS_PCT)
    df["price_42_basis"] = normalize_price_to_42_oil(df["raw_price_per_qtl"], df["oil_pct"])
    df["spread_vs_bharatpur"] = df["price_42_basis"] - pd.to_numeric(
        df["bharatpur_modal_price"], errors="coerce"
    )
    df["spread_vs_msp"] = df["price_42_basis"] - pd.to_numeric(df["msp_rate"], errors="coerce")
    df["total_value_inr"] = pd.to_numeric(df["qty_qtl"], errors="coerce") * pd.to_numeric(
        df["raw_price_per_qtl"], errors="coerce"
    )
    df["month_label"] = df["txn_date"].dt.strftime("%Y-%m")
    return df


def compute_kpis(df: pd.DataFrame) -> dict[str, float | int | None]:
    """Compute top-level executive KPIs safely (handles empty DataFrames)."""
    if df.empty:
        return {
            "total_lots": 0,
            "total_qty_qtl": 0.0,
            "total_value_inr": 0.0,
            "avg_raw_price": None,
            "avg_42_basis_price": None,
            "avg_bharatpur_price": None,
            "avg_spread_vs_bharatpur": None,
            "avg_oil_pct": None,
            "gate_share_pct": 0.0,
            "msp_active_avg_monthly_qtl": None,
            "msp_inactive_avg_monthly_qtl": None,
            "msp_volume_change_pct": None,
        }

    total_qty = float(df["qty_qtl"].sum())
    gate_qty = float(df.loc[df["channel"] == "Gate", "qty_qtl"].sum())
    gate_share = (gate_qty / total_qty * 100.0) if total_qty > 0 else 0.0

    def _wavg(val_col: str) -> float | None:
        sub = df[[val_col, "qty_qtl"]].dropna()
        w_sum = float(sub["qty_qtl"].sum())
        if sub.empty or w_sum <= 0:
            return None
        return float((sub[val_col] * sub["qty_qtl"]).sum() / w_sum)

    monthly_msp = (
        df.groupby(["month_label", "msp_centre_active"], as_index=False)["qty_qtl"].sum()
    )
    active_months = monthly_msp.loc[monthly_msp["msp_centre_active"], "qty_qtl"]
    inactive_months = monthly_msp.loc[~monthly_msp["msp_centre_active"], "qty_qtl"]

    active_avg = float(active_months.mean()) if not active_months.empty else None
    inactive_avg = float(inactive_months.mean()) if not inactive_months.empty else None
    msp_vol_chg = (
        ((active_avg - inactive_avg) / inactive_avg * 100.0)
        if (active_avg is not None and inactive_avg is not None and inactive_avg > 0)
        else None
    )

    return {
        "total_lots": int(len(df)),
        "total_qty_qtl": total_qty,
        "total_value_inr": float(df["total_value_inr"].sum()),
        "avg_raw_price": _wavg("raw_price_per_qtl"),
        "avg_42_basis_price": _wavg("price_42_basis"),
        "avg_bharatpur_price": _wavg("bharatpur_modal_price"),
        "avg_spread_vs_bharatpur": _wavg("spread_vs_bharatpur"),
        "avg_oil_pct": _wavg("oil_pct"),
        "gate_share_pct": gate_share,
        "msp_active_avg_monthly_qtl": active_avg,
        "msp_inactive_avg_monthly_qtl": inactive_avg,
        "msp_volume_change_pct": msp_vol_chg,
    }


def summarize_by_channel(df: pd.DataFrame) -> pd.DataFrame:
    """Summarize procurement volume, pricing, and benchmark spread by channel."""
    cols = [
        "Channel",
        "Lots",
        "Volume (Qtl)",
        "Volume Share (%)",
        "Avg Oil (%)",
        "Avg Raw Price (₹/Qtl)",
        "Avg 42%-Basis Price (₹/Qtl)",
        "Avg Bharatpur Price (₹/Qtl)",
        "Avg Spread vs Bharatpur (₹/Qtl)",
        "Total Value (₹)",
    ]
    if df.empty:
        return pd.DataFrame(columns=cols)

    total_qty = float(df["qty_qtl"].sum())
    rows = []
    for channel, grp in df.groupby("channel", sort=True):
        qty = float(grp["qty_qtl"].sum())
        w_oil = float((grp["oil_pct"] * grp["qty_qtl"]).sum() / qty) if qty > 0 else np.nan
        w_raw = float((grp["raw_price_per_qtl"] * grp["qty_qtl"]).sum() / qty) if qty > 0 else np.nan

        valid_42 = grp[["price_42_basis", "qty_qtl"]].dropna()
        w_42 = (
            float((valid_42["price_42_basis"] * valid_42["qty_qtl"]).sum() / valid_42["qty_qtl"].sum())
            if not valid_42.empty and valid_42["qty_qtl"].sum() > 0
            else np.nan
        )

        valid_bh = grp[["bharatpur_modal_price", "qty_qtl"]].dropna()
        w_bh = (
            float((valid_bh["bharatpur_modal_price"] * valid_bh["qty_qtl"]).sum() / valid_bh["qty_qtl"].sum())
            if not valid_bh.empty and valid_bh["qty_qtl"].sum() > 0
            else np.nan
        )

        valid_sp = grp[["spread_vs_bharatpur", "qty_qtl"]].dropna()
        w_sp = (
            float((valid_sp["spread_vs_bharatpur"] * valid_sp["qty_qtl"]).sum() / valid_sp["qty_qtl"].sum())
            if not valid_sp.empty and valid_sp["qty_qtl"].sum() > 0
            else np.nan
        )

        rows.append(
            {
                "Channel": channel,
                "Lots": int(len(grp)),
                "Volume (Qtl)": round(qty, 2),
                "Volume Share (%)": round((qty / total_qty * 100.0) if total_qty > 0 else 0.0, 2),
                "Avg Oil (%)": round(w_oil, 2),
                "Avg Raw Price (₹/Qtl)": round(w_raw, 2),
                "Avg 42%-Basis Price (₹/Qtl)": round(w_42, 2),
                "Avg Bharatpur Price (₹/Qtl)": round(w_bh, 2),
                "Avg Spread vs Bharatpur (₹/Qtl)": round(w_sp, 2),
                "Total Value (₹)": round(float(grp["total_value_inr"].sum()), 2),
            }
        )
    return pd.DataFrame(rows, columns=cols)


def summarize_msp_impact(df: pd.DataFrame) -> pd.DataFrame:
    """Monthly breakdown of Gate/Mandi volume, 42%-basis price, Bharatpur & MSP."""
    cols = [
        "month_label",
        "msp_centre_active",
        "gate_qtl",
        "mandi_qtl",
        "total_qtl",
        "avg_42_basis_price",
        "avg_bharatpur_price",
        "msp_rate",
    ]
    if df.empty:
        return pd.DataFrame(columns=cols)

    records = []
    for month, grp in df.groupby("month_label", sort=True):
        gate_qtl = float(grp.loc[grp["channel"] == "Gate", "qty_qtl"].sum())
        mandi_qtl = float(grp.loc[grp["channel"] == "Mandi", "qty_qtl"].sum())
        total_qtl = gate_qtl + mandi_qtl
        msp_active = bool(grp["msp_centre_active"].mean() >= 0.5)
        records.append(
            {
                "month_label": month,
                "msp_centre_active": msp_active,
                "gate_qtl": round(gate_qtl, 2),
                "mandi_qtl": round(mandi_qtl, 2),
                "total_qtl": round(total_qtl, 2),
                "avg_42_basis_price": round(float(grp["price_42_basis"].mean()), 2),
                "avg_bharatpur_price": round(float(grp["bharatpur_modal_price"].mean()), 2),
                "msp_rate": round(float(grp["msp_rate"].mean()), 2)
                if grp["msp_rate"].notna().any()
                else np.nan,
            }
        )
    return pd.DataFrame(records, columns=cols)


def summarize_oil_bands(df: pd.DataFrame) -> pd.DataFrame:
    """Summarize raw vs 42%-basis pricing across oil percentage bands."""
    cols = [
        "Oil Band",
        "Lots",
        "Volume (Qtl)",
        "Avg Raw Price (₹/Qtl)",
        "Avg 42%-Basis Price (₹/Qtl)",
        "Avg Spread vs Bharatpur (₹/Qtl)",
    ]
    if df.empty:
        return pd.DataFrame(columns=cols)

    bins = [-np.inf, 40.0, 41.0, 42.0, 43.0, 44.0, np.inf]
    labels = ["<40%", "40–41%", "41–42%", "42–43%", "43–44%", ">=44%"]

    work = df.copy()
    work["Oil Band"] = pd.cut(work["oil_pct"], bins=bins, labels=labels, right=False)

    grouped = (
        work.groupby("Oil Band", observed=False)
        .agg(
            Lots=("txn_id", "count"),
            Volume=("qty_qtl", "sum"),
            AvgRaw=("raw_price_per_qtl", "mean"),
            Avg42=("price_42_basis", "mean"),
            AvgSpread=("spread_vs_bharatpur", "mean"),
        )
        .reset_index()
    )
    grouped.columns = cols
    for c in cols[2:]:
        grouped[c] = grouped[c].round(2)
    return grouped
