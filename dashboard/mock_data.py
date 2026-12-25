"""Deterministic synthetic dataset for Braj Oil & General Mills (Demo Mode).

Used automatically until the team's DuckDB analytical database
(`data/harvestiq.duckdb`) is built by the Loading, Validation, and Market Data
workstreams. Contains zero PII (anonymized `seller_code` only).
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def generate_mock_dataset(
    seed: int = 42,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Generate 12 months (Dec 2025 – Nov 2026) of synthetic Braj Oil data.

    Returns:
        (purchases_df, market_df, dq_reconciliation_df, market_gaps_df)
    """
    rng = np.random.default_rng(seed)

    # 1. Daily Bharatpur & MSP market benchmark (Dec 2025 – Nov 2026)
    all_dates = pd.date_range("2025-12-01", "2026-11-30", freq="D")
    is_sunday = all_dates.dayofweek == 6
    is_holiday = rng.random(len(all_dates)) < 0.04
    trading_dates = all_dates[~(is_sunday | is_holiday)]

    n_days = len(trading_dates)
    day_idx = np.arange(n_days)
    seasonal_wave = -180.0 * np.sin(2.0 * np.pi * (day_idx - 45) / n_days)
    random_walk = np.cumsum(rng.normal(0.0, 18.0, size=n_days))
    random_walk = random_walk - np.mean(random_walk)
    bharatpur_price = np.round(6120.0 + seasonal_wave + random_walk, 0)

    msp_rate = 5950.0  # Demo placeholder — replace with official GoI Rabi MSP notification
    msp_source = "Demo placeholder — replace with official GoI Rabi MSP notification"
    msp_active_flag = (trading_dates >= "2026-03-15") & (trading_dates <= "2026-06-15")

    base_arrivals = np.where(msp_active_flag, 4800.0, 1850.0)
    bharatpur_arrivals = np.round(
        np.clip(base_arrivals + rng.normal(0.0, 420.0, size=n_days), 400.0, 8500.0), 1
    )

    market_df = pd.DataFrame(
        {
            "txn_date": trading_dates,
            "bharatpur_modal_price": bharatpur_price,
            "bharatpur_arrivals_qtl": bharatpur_arrivals,
            "msp_rate": msp_rate,
            "msp_source": msp_source,
            "msp_centre_active": msp_active_flag,
        }
    )

    # 2. Purchase transactions (~1,200 lots across 12 months)
    mandis = ["Bharatpur Mandi", "Alwar Mandi", "Kherli Mandi", "Nadbai Mandi"]
    seller_pool = [f"SUP-{i:03d}" for i in range(1, 181)]

    records: list[dict] = []
    txn_counter = 1001
    for row in market_df.itertuples(index=False):
        avg_lots_per_day = 3.1 if row.msp_centre_active else 4.4
        n_lots = int(rng.poisson(avg_lots_per_day))
        if n_lots == 0:
            continue

        for _ in range(n_lots):
            gate_prob = 0.42 if row.msp_centre_active else 0.56
            channel = "Gate" if rng.random() < gate_prob else "Mandi"
            market_name = "Mill Gate" if channel == "Gate" else str(rng.choice(mandis))
            seller_code = str(rng.choice(seller_pool))

            qty_mean = 32.0 if channel == "Gate" else 52.0
            qty_qtl = float(np.round(np.clip(rng.normal(qty_mean, 12.0), 8.0, 140.0), 2))

            oil_mean = 42.6 if channel == "Gate" else 41.8
            oil_pct = float(np.round(np.clip(rng.normal(oil_mean, 1.35), 38.5, 45.8), 2))
            moisture_pct = float(np.round(np.clip(rng.normal(7.6, 1.0), 5.5, 11.2), 2))

            channel_spread = rng.normal(-35.0, 45.0) if channel == "Gate" else rng.normal(20.0, 55.0)
            msp_pressure = 45.0 if row.msp_centre_active else 0.0
            base_42_price = row.bharatpur_modal_price + channel_spread + msp_pressure

            full_pct_diff = np.trunc(oil_pct - 42.0)
            raw_price = float(np.round(base_42_price * (1.0 + 0.02 * full_pct_diff), 2))

            records.append(
                {
                    "txn_id": f"BO-{txn_counter}",
                    "txn_date": row.txn_date,
                    "channel": channel,
                    "market_name": market_name,
                    "seller_code": seller_code,
                    "qty_qtl": qty_qtl,
                    "oil_pct": oil_pct,
                    "moisture_pct": moisture_pct,
                    "raw_price_per_qtl": raw_price,
                    "msp_centre_active": bool(row.msp_centre_active),
                }
            )
            txn_counter += 1

    purchases_df = pd.DataFrame(records)

    # 3. Monthly Data Quality Reconciliation summary (12 months)
    monthly_counts = (
        purchases_df.assign(month_label=purchases_df["txn_date"].dt.strftime("%Y-%m"))
        .groupby("month_label", as_index=False)["txn_id"]
        .count()
        .rename(columns={"txn_id": "loaded_total"})
    )
    quarantine_reasons = [
        "Exact duplicate rows & test entries",
        "Missing oil test % or negative qty",
        "Duplicate weighbridge slips",
        "Test rows from accounting export",
    ]
    dq_rows = []
    for idx, mrow in monthly_counts.iterrows():
        loaded_total = int(mrow["loaded_total"])
        corrected = int(max(1, round(loaded_total * 0.08)))
        clean = loaded_total - corrected
        quarantined = int(rng.integers(1, 5))
        raw_rows = loaded_total + quarantined
        dq_rows.append(
            {
                "month_label": mrow["month_label"],
                "raw_rows": raw_rows,
                "loaded_clean": clean,
                "loaded_corrected": corrected,
                "quarantined_rows": quarantined,
                "quarantine_reason": quarantine_reasons[idx % len(quarantine_reasons)],
                "reconciled": (clean + corrected + quarantined) == raw_rows,
            }
        )
    dq_reconciliation_df = pd.DataFrame(dq_rows)

    # 4. Agmarknet market data gaps summary
    expected_days = int((all_dates.dayofweek != 6).sum())
    bharatpur_avail = len(market_df)
    market_gaps_df = pd.DataFrame(
        [
            {
                "market_name": "Bharatpur Mandi",
                "expected_trading_days": expected_days,
                "available_days": bharatpur_avail,
                "missing_days": expected_days - bharatpur_avail,
                "source_note": "Demo Agmarknet placeholder (Sundays excluded)",
            },
            {
                "market_name": "Alwar Mandi",
                "expected_trading_days": expected_days,
                "available_days": max(0, bharatpur_avail - 6),
                "missing_days": (expected_days - bharatpur_avail) + 6,
                "source_note": "Demo Agmarknet placeholder (6 unreported market days)",
            },
            {
                "market_name": "Kherli Mandi",
                "expected_trading_days": expected_days,
                "available_days": max(0, bharatpur_avail - 11),
                "missing_days": (expected_days - bharatpur_avail) + 11,
                "source_note": "Demo Agmarknet placeholder (11 unreported market days)",
            },
            {
                "market_name": "Nadbai Mandi",
                "expected_trading_days": expected_days,
                "available_days": max(0, bharatpur_avail - 14),
                "missing_days": (expected_days - bharatpur_avail) + 14,
                "source_note": "Demo Agmarknet placeholder (14 unreported market days)",
            },
        ]
    )

    return purchases_df, market_df, dq_reconciliation_df, market_gaps_df
