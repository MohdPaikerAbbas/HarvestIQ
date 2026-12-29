
# HarvestIQ – Technical Design Document

## Document Information

| Field | Details |
|---|---|
| Project | HarvestIQ – Release 1.0 |
| Client | Braj Oil and General Mills Pvt. Ltd. |
| Project Team | Team 4 |
| Organization | LogicVeda Technologies |
| Prepared by | Mohd Paiker Abbas (v1.0–1.1); Updated by Debojit Saha (v1.2) |
| Version | 1.2 – Revised for Client Approval |
| Prepared on | 29 December 2026 |
| Approval Status | Pending Client Re-approval |
| Classification | Confidential |

## Revision History

| Version | Date | Description |
|---|---|---|
| 1.0 | 28 December 2026 | Initial technical design draft |
| 1.1 | 28 December 2026 | Revised design incorporating client feedback |
| 1.2 | 29 December 2026 | Addressed all five client review points: explicit oil-basis display on all prices, monthly reconciliation oil_imputed_flag, mandi testing file source clarification, scope heading cleanup, and complete decision log assumptions (D15–D19) |

## 1. Project Overview

HarvestIQ aims to develop a reliable and reproducible data analytics solution for mustard seed procurement.

The system will consolidate twelve monthly transaction exports, validate procurement records, integrate public market data, and provide business insights through an interactive Streamlit dashboard.

### Business Objectives

- Consolidate and reconcile twelve months of transaction data.
- Standardize procurement quantities and prices.
- Compare purchase prices on a common 42% oil-content basis.
- Compare mill-gate and mandi procurement prices.
- Analyze procurement volumes during MSP buying weeks.
- Identify data quality issues and business rule exceptions.
- Provide reliable insights for management decision-making.

## 2. Project Scope

### In Scope

- Transaction data from December 2025 to November 2026.
- Data ingestion, cleaning and validation.
- Public mustard market prices and arrivals.
- Oil-content and moisture analysis.
- Procurement price normalization.
- MSP procurement volume analysis.
- Analytical tables and interactive dashboard.
- Data quality documentation and findings report.
- Oil and oil cake sales are included for descriptive business context only.

### Out of Scope

- Price and arrival forecasting.
- Oil and oil cake yield analysis.
- Commission and Basmati price analysis.
- Machine learning model development for Release 1.0.

### Treatment of Oil and Oil Cake Sales (Context Only)

Oil and oil cake sales will be retained for descriptive business context only.

These transactions must be excluded from:

- Procurement price comparisons.
- All analytical KPIs and business measures.
- Procurement volume calculations.
- Oil-content and moisture analysis.
- MSP impact analysis.
- Procurement-related payment analysis.

These records must still be accounted for in data validation and row reconciliation reports.


## 3. Data Flow

### Input Files

- Twelve monthly transaction exports (containing oil-test results for both mill-gate and mandi purchases; mandi lots are tested on arrival at the mill and recorded in the same file).
- Public mustard market price and arrival files.
- Official MSP procurement centre opening dates.
- Available purchase register information.

### Cleaning Steps

- Load source files without manual modification.
- Standardize dates, transaction types and crop varieties.
- Convert quantities into quintals.
- Convert purchase rates into INR per quintal.
- Standardize oil-content and moisture percentages.
- Identify duplicate, test and invalid records.
- Apply documented business rules.
- Validate every column using Pandera.
- Remove personal identifiers from analytical outputs.

### Output Tables

- Purchases
- Farmers
- Buy points
- Lab results
- Calendar
- Daily market prices
- MSP periods
- Row reconciliation
- Data quality issues

## 4. Technical Architecture

The proposed architecture is:

    Client Transaction Files + Public Market Data
                        |
                        v
              Python / Pandas Ingestion
                        |
                        v
              Cleaning and Standardization
                        |
                        v
                 Pandera Validation
                        |
                        v
              Reconciliation and Quality Checks
                        |
                        v
                   Parquet Storage
                        |
                        v
                DuckDB Analytical Tables
                        |
                        v
                  SQL Business Measures
                        |
                        v
                 Streamlit Dashboard
                        |
                        v
               Findings and Quality Reports

### Technology Stack

| Component | Technology |
|---|---|
| Programming | Python 3.11+ |
| Data Processing | Pandas |
| Data Validation | Pandera |
| Storage | Parquet |
| Analytical Database | DuckDB |
| Business Measures | SQL |
| Dashboard | Streamlit |
| Testing | Pytest |
| Version Control | Git and GitHub |
| CI/CD | GitHub Actions |
| Deployment | Docker |

## 5. Data Sources

### 5.1 Client Transaction Data

The client has provided twelve monthly ledger exports covering December 2025 to November 2026.

The BRD reports an expected total of 4,468 records. This count will be independently verified during ingestion.

Source files will remain unchanged.

Each source record will receive a traceable identifier based on its source file and row position.

### 5.2 Public Market Data

Commodity: Mustard

Markets:

- Bharatpur APMC
- Nadbai APMC

Required information:

- Trading date
- Market name
- Commodity and variety
- Minimum price
- Maximum price
- Modal price
- Market arrivals
- Arrival unit

Proposed primary source:

- CEDA Agri Market Data: https://agmarknet.ceda.ashoka.edu.in/

Supplementary and verification sources:

- Agmarknet: https://agmarknet.gov.in/
- Open Government Data: https://data.gov.in/

The required comparison period is December 2025 to November 2026. Public data will also be collected up to the latest available date as required by the BRD.

Source URLs, download dates, file checksums, market mappings and missing trading days will be documented.

### 5.3 MSP Data

Official government notifications and procurement centre records will be used to identify MSP buying periods in Bharatpur district.

Actual opening dates and supporting sources must be verified before MSP analysis is published.

## 6. Proposed Analytical Tables

The following logical schemas are proposed. Final column mappings will be verified against the actual source files.

### 6.1 fact_purchases

Grain: One accepted procurement transaction.

| Column | Data Type |
|---|---|
| purchase_id | VARCHAR |
| source_row_id | VARCHAR |
| transaction_date | DATE |
| farmer_code | VARCHAR |
| buy_point_id | VARCHAR |
| variety | VARCHAR |
| grade | VARCHAR |
| quantity_qtl | DOUBLE |
| adjusted_quantity_qtl | DOUBLE |
| rate_inr_qtl | DOUBLE |
| oil_basis_price | DOUBLE |
| payment_date | DATE |

### 6.2 dim_farmers

Grain: One coded farmer.

| Column | Data Type |
|---|---|
| farmer_code | VARCHAR |
| village | VARCHAR |

Farmer names and mobile numbers will not be included.

### 6.3 dim_buy_points

Grain: One procurement location.

| Column | Data Type |
|---|---|
| buy_point_id | VARCHAR |
| buy_point_type | VARCHAR |
| market_name | VARCHAR |

Procurement locations will distinguish mill-gate and mandi purchases where supported by the source data.

### 6.4 fact_lab_results

Grain: One selected laboratory result per purchase.

| Column | Data Type |
|---|---|
| purchase_id | VARCHAR |
| oil_pct_original | VARCHAR |
| oil_pct_effective | DOUBLE |
| oil_imputed_flag | BOOLEAN |
| grade_conflict_flag | BOOLEAN |
| moisture_pct_original | VARCHAR |
| moisture_pct | DOUBLE |
| moisture_missing_flag | BOOLEAN |
| moisture_invalid_flag | BOOLEAN |

Oil-test results for both mill-gate and mandi purchases are taken directly from the same monthly client transaction file, as mandi lots are tested upon arrival at the mill.

### 6.5 dim_calendar

Grain: One calendar date.

| Column | Data Type |
|---|---|
| calendar_date | DATE |
| year | INTEGER |
| month | INTEGER |
| week_start | DATE |
| msp_week_flag | BOOLEAN |
| msp_verification_status | VARCHAR |

### 6.6 fact_market_prices

Grain: One market, commodity, variety, grade and trading date.

| Column | Data Type |
|---|---|
| market_date | DATE |
| market_name | VARCHAR |
| commodity | VARCHAR |
| variety | VARCHAR |
| grade | VARCHAR |
| min_price_qtl | DOUBLE |
| max_price_qtl | DOUBLE |
| modal_price_qtl | DOUBLE |
| arrivals_qtl | DOUBLE |
| source_id | VARCHAR |
| oil_basis_pct | DOUBLE |
| oil_basis_status | VARCHAR |
| oil_basis_source_ref | VARCHAR |
| normalized_modal_price_qtl | DOUBLE |

### 6.7 msp_periods

- Procurement centre or district identifier
- Opening date
- Closing date
- Official source reference
- Verification status

### 6.8 row_reconciliation

- Source file identifier
- Source row identifier
- Processing status
- Correction or exclusion reason
- `oil_imputed_flag` (`BOOLEAN` — `True` for rows where `"nt"` / missing oil was imputed to `42%`, `False` otherwise)
- `oil_imputation_reason` (`VARCHAR` — e.g., `"nt replaced with 42% oil basis per client rule"`)

### 6.9 data_quality_issues

- Source row identifier
- Affected column
- Validation rule
- Issue category
- Severity
- Resolution status

### 6.10 Table Construction

Pandas will ingest and standardize the source records.

Pandera will validate the standardized datasets before they are written to Parquet.

Documented DuckDB SQL scripts will construct the analytical tables and reusable measure views.

Primary keys, foreign keys and join cardinality will be checked to prevent duplicated analytical records.

## 7. Data Cleaning and Validation

| Source Field | Proposed Validation and Treatment |
|---|---|
| TXN_NO | Check missing identifiers and duplicates |
| TXN_DATE | Parse supported formats and validate reporting period |
| TYPE | Standardize recognized transaction categories, flag unknown transaction types, distinguish procurement from sales, and retain oil and oil cake sales for descriptive context only while excluding them from procurement measures |
| PARTY_NAME | Restricted processing for farmer identification only |
| MOBILE | Restricted processing; exclude from analytical outputs |
| VARIETY | Standardize mustard aliases and separate Taramira |
| GRADE | Standardize recognized grade descriptions, compare with valid OIL_PCT values, flag discrepancies, and prioritize valid OIL_PCT subject to client approval |
| QTY | Validate numeric and positive quantities, preserve original quantities, maintain moisture-adjusted quantities separately, and use original quantities for procurement volume analysis subject to client approval |
| UNIT | Validate recognized units and convert to quintals |
| RATE | Validate positive numeric values, convert rates below INR 200 from per kg to per quintal, verify whether RATE represents the base or final adjusted price before normalization, and prevent double adjustment |
| OIL_PCT | Parse percentages, validate numeric values within 0–100%, replace nt, blank and null values with 42% for purchase records, preserve original values, flag imputed records, and flag invalid non-missing values for validation |
| MOISTURE | Parse percentages, validate numeric values within 0–100%, flag missing and invalid values, preserve original moisture values, and avoid unsupported weight deductions |

Every additional source column discovered during profiling will receive a documented validation rule.

Required fields, accepted values and nullability will be defined according to transaction type.

Unexpected values will not be silently corrected.

Exact duplicates and identified test records will be set aside with recorded reasons.

Pandera checks will run during every pipeline execution.

Unexpected schema violations, failed mandatory checks or reconciliation mismatches will stop publication of analytical outputs and produce a clear, privacy-safe error message.

## 8. Row Reconciliation

Every source row will receive exactly one final processing status:

1. Loaded without correction.
2. Loaded with documented correction.
3. Set aside with a documented reason.

The reconciliation formula is:

    Total Input Rows =
        Loaded Without Correction
        + Loaded With Correction
        + Rows Set Aside

Reconciliation will be performed separately for every monthly file and for the complete reporting period.

The monthly reconciliation report explicitly displays `oil_imputed_flag` counts and shares — reporting how many rows had `"nt"` or missing oil content replaced with `42%` in each monthly file and across the complete 12-month period — alongside the three reconciliation statuses.

A transaction may have multiple quality issues, but it must appear only once in the final reconciliation count.

Context-only sales remain accounted for even though they are excluded from procurement price measures.

## 9. Business Rules

### Rule 1: Quantity Conversion

All procurement quantities will be standardized to quintals.

- 1 quintal = 100 kg.
- 1 bori = 50 kg.
- Quantity in kg / 100 = quantity in quintals.
- Quantity in bori x 0.5 = quantity in quintals.

### Rule 2: Rate Conversion

- A rate below INR 200 is treated as INR per kg.
- A rate of INR 200 or above is treated as INR per quintal.
- Per-kg rates are multiplied by 100.

### Rule 3: Oil-Content Adjustment

The standard oil-content basis is 42%.


#### Standardized Price Comparison Methodology

- Every purchase price must be associated with its corresponding oil content.
- Original prices, original oil values, effective oil percentages and normalized prices must be retained separately.
- Prices with different oil content must not be compared directly.
- Every price figure displayed in any table, chart, KPI, dashboard view, or report must state its oil-content basis (e.g., 42% oil basis, or actual oil % shown alongside). No price figure will be presented without its oil content, and all price comparisons are performed strictly on the same 42% oil-content basis.
- All comparable procurement prices must be normalized to a common 42% oil-content basis.
- Mill-gate and mandi purchase prices must follow the same normalization methodology.
- Public mandi prices must have a verified or client-approved oil-content basis before comparison.
- If the public market price basis is unknown, the price must be flagged and excluded from direct comparison until the basis is confirmed.
- Missing oil-content replacement for client transactions must not be automatically applied to public market prices.


For every full percentage point above or below 42%, the price is increased or reduced by 2%.

Proposed calculation:

    Oil Difference = Oil Percentage - 42

    Full Point Difference =
        Sign(Oil Difference) x Floor(Absolute Oil Difference)

    Adjustment Factor =
        1 + (Full Point Difference x 0.02)

    Normalized 42% Price =
        Final Adjusted Rate / Adjustment Factor

The normalization formula applies when the recorded rate is the final oil-adjusted purchase rate.

If RATE represents a base rate, the final adjusted rate must first be calculated using the approved rule.

RATE interpretation remains pending client approval and source verification. Double adjustment must be avoided.


#### Missing Oil Content – Imputation and Flagging

- Replace "nt", blank and null oil-content values with 42%.
- Preserve the original oil-content value for traceability.
- Store the effective oil-content value separately.
- Set oil_imputed_flag to True for imputed records and False for valid actual oil-content records.
- Record imputed transactions and their reasons in the reconciliation report.
- Report actual and imputed oil-content record counts separately.
- Invalid non-missing oil values must be flagged for validation and must not be silently replaced.



#### Mandi Lot Testing

- Mandi purchases are tested for oil content upon arrival at the mill, as confirmed by the client.
- Oil-test results must be obtained from the corresponding transaction records.
- Mill-gate and mandi purchases must follow the same 42% oil-content normalization methodology.
- Missing oil-content values in purchase records must follow the defined imputation and flagging rules.
- Actual and imputed oil-content values must remain distinguishable in analytical outputs.
- Public mandi market prices must be treated separately from the mill's mandi purchase transactions.

### Rule 4: Moisture Adjustment

For moisture above 8%, deduct 1% of weight for every full percentage point above the threshold.

    Excess Moisture =
        Floor(Maximum(Moisture Percentage - 8, 0))

    Adjusted Quantity =
        Original Quantity x (1 - Excess Moisture x 0.01)

Missing moisture values will be flagged. No deduction will be assumed without an approved treatment.

### Rule 5: MSP Buying Weeks

A week will be marked as an MSP buying week when verified government procurement centre opening dates in Bharatpur district overlap that week.

The supporting source and dates will be recorded.

### Rule 6: Taramira

Taramira will be analyzed separately from mustard and excluded from mustard-only price comparisons.

## 10. Business Measures

All business measures will be defined once in reusable SQL views.

Procurement measures must exclude oil and oil cake sales. These sales will be retained for descriptive context only.

| Measure | Definition |
|---|---|
| Total Procurement Volume | Sum of original procurement quantities converted to quintals, subject to client approval |
| Adjusted Procurement Volume | Sum of valid moisture-adjusted quantities in quintals |
| Normalized Purchase Price | Purchase price normalized to the common 42% oil-content basis after RATE interpretation is verified |
| Market Price | Selected daily Bharatpur modal price in INR per quintal with a verified or client-approved oil-content basis |
| Price Difference | Normalized purchase price minus comparable market price; exclude unavailable or non-comparable market prices |
| Gate vs Mandi Price | Quantity-weighted weekly normalized purchase prices grouped by procurement channel, subject to approval |
| Weekly Procurement Volume | Sum of original procurement quantities in quintals by week |
| MSP Week Volume | Original procurement quantity during verified MSP buying weeks |
| Non-MSP Week Volume | Original procurement quantity during verified non-MSP weeks |
| Average Oil Content | Average valid actual oil-test values, excluding imputed values |
| Average Oil by Village | Average valid actual oil-test values grouped by village |
| Payment Delay | Payment date minus transaction date in days, where both dates are valid |
| Premium Exceptions | Count of comparable records differing from the approved oil adjustment rule |
| Data Quality Rate | Accepted source rows, including corrected rows, divided by total source rows, multiplied by 100 |

Weekly purchase prices are proposed to be weighted by original procurement quantity in quintals.

Weighted Average Price = Sum of (Normalized Price x Quantity) / Sum of Quantity for eligible records.

Actual and imputed oil-content records must be reported separately.

Missing market prices, unknown MSP periods and unavailable payment dates must be flagged and reported separately.

Proposed measure definitions remain subject to client approval.

Payment delay and village-level measures depend on the availability of the required source fields.

Oil premium verification requires sufficient evidence of the recorded base and adjusted prices.

Unavailable measures will be reported as unavailable rather than fabricated.

MSP comparisons will describe observed volume differences and will not claim causation without supporting evidence.

## 11. Proposed Dashboard Design

The Streamlit dashboard will include the following analytical sections:

1. Executive Overview
2. Procurement and Transaction Analysis
3. Normalized Mustard Price Analysis
4. Gate vs Mandi Comparison
5. MSP Procurement Volume Analysis
6. Oil Content and Premium Analysis
7. Moisture and Weight Adjustment
8. Farmer Payment Analysis
9. Market Prices and Arrivals
10. Data Quality and Validation

The final number of dashboard pages is subject to approval.

Proposed filters:

- Date range
- Month
- Procurement channel
- Market
- Crop variety
- MSP period

Dashboard targets:

- Initial opening time below five seconds on an ordinary laptop.
- Responsive layout suitable for mobile screens.
- Consistent SQL-based measures.
- Every displayed price figure explicitly states its oil-content basis; no unadjusted price is compared across different oil contents or shown without its oil basis.
- No farmer names or phone numbers.

## 12. Testing Strategy

Automated tests will cover:

- Source file completeness.
- Monthly and overall row reconciliation.
- Date parsing.
- Quantity and rate conversions.
- Missing and invalid values.
- Duplicate and test record detection.
- Oil-content normalization.
- Moisture adjustment.
- Market price consistency.
- Primary and foreign key integrity.
- Measure calculations.
- Personal data exclusion.

Each validation rule and business measure will have an automated test.

One day's oil-basis calculation will be manually verified against the pipeline output.

The pipeline will be executed twice on a clean environment to verify reproducibility.

GitHub Actions will execute automated tests for pull requests.

## 13. Decision Log

| ID | Decision | Justification | Affected Process | Status | Date Recorded |
|---|---|---|---|---|---|
| D01 | Use 42% oil content for nt records and flag them | Client-confirmed treatment of missing oil tests | Data cleaning, validation and normalization | Client Confirmed | 28 Dec 2026 |
| D02 | Use mandi oil-test results recorded in client transaction files | Mandi lots are tested upon arrival at the mill | Data ingestion and price normalization | Client Confirmed | 28 Dec 2026 |
| D03 | Retain oil and oil cake sales for descriptive context only and exclude them from analytical KPIs and business measures | Prevent non-procurement transactions from affecting analysis | Analytical tables, measures and dashboard | Client Confirmed | 28 Dec 2026 |
| D04 | Prioritize valid OIL_PCT over conflicting GRADE and flag conflicts | Prefer recorded oil-test measurements while preserving discrepancies | Data cleaning and validation | Proposed | 28 Dec 2026 |
| D05 | Verify whether RATE represents base or adjusted price before normalization | Prevent incorrect or double price adjustment | Price normalization and business measures | Pending Verification and Approval | 28 Dec 2026 |
| D06 | Flag missing moisture and avoid unsupported deductions | Prevent inaccurate quantity adjustments | Data validation and moisture analysis | Proposed | 28 Dec 2026 |
| D07 | Use original quantity for procurement volume and retain adjusted quantity separately | Preserve physical procurement volume and adjusted weight | Volume analysis and MSP analysis | Proposed | 28 Dec 2026 |
| D08 | Select a consistent comparable mustard variety and grade after profiling | Ensure meaningful market price comparisons | Public market data integration | Proposed | 28 Dec 2026 |
| D09 | Exclude missing same-day market prices from comparisons and report coverage | Avoid unsupported market price assumptions | Market data integration and price comparison | Proposed | 28 Dec 2026 |
| D10 | Use quantity-weighted weekly purchase prices | Reflect differences in transaction quantities | Weekly price measures and dashboard | Proposed | 28 Dec 2026 |
| D11 | Replace blank and null oil-content values with 42%, preserve original values and flag imputed records | Follow revised client feedback and maintain traceability | Data cleaning, validation and reconciliation | Proposed (extending Client-Confirmed "nt" rule to blank/null values) | 28 Dec 2026 |
| D12 | Use Streamlit for the dashboard | Required technology specified in the BRD | Dashboard development | BRD Requirement | 28 Dec 2026 |
| D13 | Normalize comparable procurement prices to a common 42% oil-content basis | Ensure fair comparison across different oil-content levels | Price normalization and analytical measures | Client Confirmed | 28 Dec 2026 |
| D14 | Verify or obtain client approval of the public mandi price oil-content basis before comparison | Avoid comparing prices on incompatible oil-content bases | Public market data and price comparison | Pending Verification and Approval | 28 Dec 2026 |
| D15 | Standardize quantity units using 1 quintal = 100 kg and 1 bori = 50 kg | Consistent physical unit conversion across source files (Rule 1) | Data cleaning and volume measures | Proposed | 29 Dec 2026 |
| D16 | Treat RATE below INR 200 as INR per kg (multiply by 100) and INR 200 or above as INR per quintal | Standardize mixed per-kg and per-quintal pricing units (Rule 2) | Data cleaning and price normalization | Proposed | 29 Dec 2026 |
| D17 | Compute full oil percentage point difference using truncation toward zero (`Sign(Oil - 42) x Floor(abs(Oil - 42))`) | Apply ±2% adjustment strictly for each full percentage point above or below 42% (Rule 3) | Oil-content normalization | Proposed | 29 Dec 2026 |
| D18 | Deduct 1% weight per full percentage point of moisture above 8% (`Floor(Max(Moisture - 8, 0))`) to compute adjusted quantity | Apply consistent moisture weight deduction without affecting raw physical volume (Rule 4) | Moisture adjustment and quantity measures | Proposed | 29 Dec 2026 |
| D19 | Analyze Taramira separately and exclude it from mustard-only price comparisons | Prevent non-mustard crop varieties from distorting mustard benchmarks (Rule 6) | Variety standardization and price comparisons | Proposed | 29 Dec 2026 |


Proposed decisions require written client approval before being treated as final business rules.

Changes to approved decisions will be recorded with their date, reason and approval reference.

## 14. Risks and Mitigation

| Risk | Mitigation |
|---|---|
| Inconsistent source formats | Explicit parsing and schema validation |
| Missing oil or moisture values | Approved treatment, flags and quality reporting |
| Incorrect RATE interpretation | Verify source evidence and obtain approval |
| Duplicate or test records | Set aside with documented reasons |
| Missing market trading days | Report gaps without silent imputation |
| Multiple market varieties or grades | Approve a consistent comparison rule |
| Incorrect MSP dates | Verify official government sources |
| Missing payment or village fields | Report measure availability limitations |
| Personal data exposure | Restricted raw storage and coded identifiers |
| Team availability differences | Asynchronous coordination and documented handovers |
| Delayed design approval | Pause implementation beyond the first data slice |

## 15. Data Privacy and Security

- Client raw files will remain outside Git version control.
- Raw files will be accessible only to authorized individuals.
- Farmer identifiers will be represented by stable codes.
- Any identity mapping will remain in restricted storage.
- Names and mobile numbers will not appear in dashboards, reports, logs, screenshots or repository files.
- Validation errors will use sanitized row identifiers.
- Repository access will remain restricted to authorized participants.
- Credentials and secrets will not be committed.

## 16. Reproducibility and Deployment

The project will use one shared GitHub repository.

The proposed rebuild command is:

    python -m src.pipeline

This is a planned entry point and will be implemented and tested during development.

The pipeline will rebuild analytical outputs from unchanged source files and downloaded public data.

Docker will provide a consistent deployment environment.

Each team member will commit work through their own GitHub account using separate branches and reviewed pull requests.

## 17. Implementation Milestones

| Period | Planned Deliverable |
|---|---|
| Week 1 | Repository setup, requirements and design submission |
| Week 2 | File ingestion, reconciliation and validation |
| Week 3 | Public market data and clean analytical tables |
| Week 4 | Dashboard, findings report, testing and release |

The first working slice will include reconciliation of all twelve transaction files and integration of one month of public market prices.

Implementation beyond this first slice must remain paused until written client approval is received.

## 18. Release Deliverables

- Tagged source code.
- Design document and decision log.
- Reproducible data pipeline.
- Run logs for all twelve months.
- Data quality note.
- Streamlit dashboard address.
- Findings report of no more than six pages.
- Release note.
- Demonstration video of no more than eight minutes.

## 19. Client Approval Record

| Field | Status |
|---|---|
| Design Prepared | 29 December 2026 (Version 1.2) |
| Submitted to Client | Ready for Resubmission (Version 1.2) |
| Submission Date | 29 December 2026 |
| Client Approval | Pending |
| Approval Reference | Pending |
| Build Beyond First Slice | Not authorized until written approval |

## 20. Reference Documents

- Braj Oil and General Mills BRD v1.0.
- LogicVeda Public Market Data Guide.
- Client clarification responses in the Team Workspace.
- Client laboratory and report formats.
- Mentor's technical architecture guidance, where applicable.

---

End of Design Document
