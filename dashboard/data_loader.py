"""Dual-mode data loader for HarvestIQ Phase 1 Dashboard (DuckDB + Mock fallback).

Expected DuckDB Schema Contract (default path: `data/harvestiq.duckdb` or `HARVESTIQ_DB_PATH`):
--------------------------------------------------------------------------------------------
1. `fact_purchases`:
   - txn_id (VARCHAR)
   - txn_date (DATE)
   - channel (VARCHAR: 'Gate' | 'Mandi')
   - market_name (VARCHAR)
   - seller_code (VARCHAR — anonymized code only, NEVER farmer/supplier names or phone numbers)
   - qty_qtl (DOUBLE)
   - oil_pct (DOUBLE)
   - moisture_pct (DOUBLE)
   - raw_price_per_qtl (DOUBLE)
   - msp_centre_active (BOOLEAN, optional — also joined from `fact_market_prices`)

2. `fact_market_prices`:
   - txn_date (DATE)
   - bharatpur_modal_price (DOUBLE)
   - bharatpur_arrivals_qtl (DOUBLE)
   - msp_rate (DOUBLE)
   - msp_source (VARCHAR — official GoI notification citation)
   - msp_centre_active (BOOLEAN)

3. `dq_reconciliation`:
   - month_label (VARCHAR, 'YYYY-MM')
   - raw_rows (INTEGER)
   - loaded_clean (INTEGER)
   - loaded_corrected (INTEGER)
   - quarantined_rows (INTEGER)
   - quarantine_reason (VARCHAR)
   - reconciled (BOOLEAN)

4. `dq_market_gaps`:
   - market_name (VARCHAR)
   - expected_trading_days (INTEGER)
   - available_days (INTEGER)
   - missing_days (INTEGER)
   - source_note (VARCHAR)
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from dashboard.metrics import enrich_purchases
from dashboard.mock_data import generate_mock_dataset

REQUIRED_TABLES = {
    "fact_purchases",
    "fact_market_prices",
    "dq_reconciliation",
    "dq_market_gaps",
}


def _resolve_db_path(db_path: str | Path | None = None) -> Path:
    if db_path is not None:
        return Path(db_path)
    env_path = os.getenv("HARVESTIQ_DB_PATH")
    if env_path:
        return Path(env_path)
    return _REPO_ROOT / "data" / "harvestiq.duckdb"


def load_raw_data(db_path: str | Path | None = None) -> dict[str, Any]:
    """Load HarvestIQ tables from DuckDB if present, else return synthetic demo data."""
    candidate = _resolve_db_path(db_path)
    if candidate.exists():
        try:
            import duckdb  # type: ignore

            con = duckdb.connect(str(candidate), read_only=True)
            try:
                existing = {row[0] for row in con.execute("SHOW TABLES").fetchall()}
                if REQUIRED_TABLES.issubset(existing):
                    purchases_df = con.execute("SELECT * FROM fact_purchases").fetchdf()
                    market_df = con.execute("SELECT * FROM fact_market_prices").fetchdf()
                    dq_reconciliation_df = con.execute("SELECT * FROM dq_reconciliation").fetchdf()
                    market_gaps_df = con.execute("SELECT * FROM dq_market_gaps").fetchdf()
                    enriched = enrich_purchases(purchases_df, market_df)
                    return {
                        "purchases": enriched,
                        "market": market_df,
                        "dq_reconciliation": dq_reconciliation_df,
                        "market_gaps": market_gaps_df,
                        "meta": {
                            "source": "duckdb",
                            "db_path": str(candidate),
                        },
                    }
            finally:
                con.close()
        except Exception:
            pass

    purchases_df, market_df, dq_reconciliation_df, market_gaps_df = generate_mock_dataset()
    enriched = enrich_purchases(purchases_df, market_df)
    return {
        "purchases": enriched,
        "market": market_df,
        "dq_reconciliation": dq_reconciliation_df,
        "market_gaps": market_gaps_df,
        "meta": {
            "source": "mock",
            "db_path": None,
        },
    }


def get_dashboard_data() -> dict[str, Any]:
    """Streamlit-cached entry point for all dashboard pages."""
    import streamlit as st

    @st.cache_data(ttl=300, show_spinner=False)
    def _cached_load() -> dict[str, Any]:
        return load_raw_data()

    return _cached_load()
