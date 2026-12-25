# HarvestIQ Phase 1 — Braj Oil Streamlit Dashboard

Interactive procurement and market benchmark dashboard for **Braj Oil and General Mills Pvt. Ltd.**

## Quickstart

From the repository root:

```powershell
python -m pip install -r requirements.txt
streamlit run dashboard/app.py
```

By default, if `data/harvestiq.duckdb` does not exist yet, the dashboard runs in **Demo Mode** using deterministic synthetic data (`dashboard/mock_data.py`). As soon as the Loading, Validation, and Market Data workstreams populate `data/harvestiq.duckdb` (or set `HARVESTIQ_DB_PATH`), the dashboard connects to DuckDB automatically with **zero code changes**.

## Core Business Rule

> Every purchase is put on a **42% oil basis** (**2% of price for each full % of oil above or below 42%**) before gate and mandi buying are compared with the **Bharatpur price**.

Implemented in one place: `dashboard/metrics.py::normalize_price_to_42_oil`.

## Pages

1. **Executive Overview** (`dashboard/app.py`) — KPIs, monthly volume (Gate vs Mandi) with MSP window shading, 42%-basis price vs Bharatpur & MSP, channel summary + CSV export.
2. **Gate vs Mandi Comparison** — Toggle between 42% oil-basis (fair comparison) and raw paid price; weekly trend, spread box/bar charts, market breakdown.
3. **MSP Centre Volume Impact** — Active vs inactive MSP monthly volume, % volume change, channel mix shift, MSP rate citation.
4. **Oil Content & Quality** — Oil % distribution vs 42% line, raw vs 42%-basis price by oil band, moisture summary.
5. **Data Quality & Reconciliation** — Monthly row reconciliation (clean/corrected/quarantined), Agmarknet market gap log, privacy compliance check.
6. **Report Views & Exports** — Management-ready Season Summary, Monthly Register, and Market Benchmark tables with CSV download buttons.

## DuckDB Table Contract (For Teammates)

See the docstring in `dashboard/data_loader.py` for the full schema:
- `fact_purchases` (`txn_id`, `txn_date`, `channel`, `market_name`, `seller_code`, `qty_qtl`, `oil_pct`, `moisture_pct`, `raw_price_per_qtl`, optional `msp_centre_active`)
- `fact_market_prices` (`txn_date`, `bharatpur_modal_price`, `bharatpur_arrivals_qtl`, `msp_rate`, `msp_source`, `msp_centre_active`)
- `dq_reconciliation` (`month_label`, `raw_rows`, `loaded_clean`, `loaded_corrected`, `quarantined_rows`, `quarantine_reason`, `reconciled`)
- `dq_market_gaps` (`market_name`, `expected_trading_days`, `available_days`, `missing_days`, `source_note`)

**Privacy Rule:** Never include farmer/supplier names, phone numbers, or other personal identifiers in any analytical table or dashboard output. Use anonymized `seller_code` values only.

## Running Unit Tests

```powershell
python -m unittest discover -s tests -v
# or, with pytest installed:
pytest -v
```
