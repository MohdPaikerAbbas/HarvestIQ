
# HarvestIQ – Technical Design Document

## Document Information

| Field | Details |
|---|---|
| Project | HarvestIQ – Release 1.0 |
| Client | Braj Oil and General Mills Pvt. Ltd. |
| Project Team | Team 4 |
| Organization | LogicVeda Technologies |
| Prepared by | Mohd Paiker Abbas |
| Version | 1.0 – Draft |
| Prepared on | 28 December 2026 |
| Approval Status | Pending Client Approval |
| Classification | Confidential |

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

### Out of Scope

- Price and arrival forecasting.
- Oil and oil cake yield analysis.
- Commission and Basmati price analysis.
- Machine learning model development for Release 1.0.

Oil and oil cake sales will be retained for context only and excluded from procurement price comparisons.

## 3. Data Flow

### Input Files

- Twelve monthly transaction exports.
- Public mustard market price and arrival files.
- Official MSP procurement centre opening dates.
- Available laboratory and purchase register information.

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
| oil_pct | DOUBLE |
| moisture_pct | DOUBLE |
| oil_assumed_flag | BOOLEAN |
| grade_conflict_flag | BOOLEAN |
| moisture_missing_flag | BOOLEAN |

### 6.5 dim_calendar

Grain: One calendar date.

| Column | Data Type |
|---|---|
| calendar_date | DATE |
| year | INTEGER |
| month | INTEGER |
| week_start | DATE |
| msp_week_flag | BOOLEAN |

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
| TYPE | Standardize recognized transaction categories |
| PARTY_NAME | Restricted processing for farmer identification only |
| MOBILE | Restricted processing; exclude from analytical outputs |
| VARIETY | Standardize mustard aliases and separate Taramira |
| GRADE | Standardize recognized grade descriptions |
| QTY | Validate numeric and positive quantities |
| UNIT | Validate recognized units and convert to quintals |
| RATE | Validate positive numeric values and convert to INR per quintal |
| OIL_PCT | Parse percentages and apply approved nt treatment |
| MOISTURE | Parse percentages and flag missing values |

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

Transactions marked "nt" will use 42% oil content and will be flagged, as confirmed by the client.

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

| Measure | Definition |
|---|---|
| Total Procurement Volume | Sum of original procurement quantity in quintals |
| Adjusted Procurement Volume | Sum of moisture-adjusted quantity |
| Normalized Purchase Price | Purchase price on the 42% oil basis |
| Market Price | Selected daily Bharatpur modal price |
| Price Difference | Normalized purchase price minus comparable modal price |
| Gate vs Mandi Price | Weekly normalized prices grouped by procurement channel |
| Weekly Procurement Volume | Sum of procurement quantities by week |
| MSP Week Volume | Procurement quantity during verified MSP weeks |
| Non-MSP Week Volume | Procurement quantity outside verified MSP weeks |
| Average Oil Content | Average valid oil percentage |
| Average Oil by Village | Average valid oil percentage grouped by village |
| Payment Delay | Payment date minus transaction date, in days |
| Premium Exceptions | Count of comparable records differing from the approved oil adjustment |
| Data Quality Rate | Accepted source rows divided by total source rows, multiplied by 100 |

Weekly purchase prices are proposed to be weighted by original procurement quantity.

    Weighted Average Price =
        Sum(Price x Quantity) / Sum(Quantity)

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

| ID | Decision | Status |
|---|---|---|
| D01 | Use 42% oil content for nt records and flag them | Client Confirmed |
| D02 | Use mandi oil-test results recorded in the client files | Client Confirmed |
| D03 | Retain oil and oil cake sales for context only | Client Confirmed |
| D04 | Prioritize valid OIL_PCT over conflicting GRADE and flag conflicts | Proposed |
| D05 | Verify whether RATE represents base or adjusted price before normalization | Pending Verification |
| D06 | Flag missing moisture and avoid unsupported deductions | Proposed |
| D07 | Use original quantity for procurement volume and retain adjusted quantity separately | Proposed |
| D08 | Select a consistent comparable mustard variety and grade after profiling | Proposed |
| D09 | Exclude missing same-day market prices from price comparisons and report coverage | Proposed |
| D10 | Use quantity-weighted weekly purchase prices | Proposed |
| D11 | Flag blank oil values separately and exclude them from oil-basis measures until treatment is approved | Proposed |
| D12 | Use Streamlit for the dashboard | BRD Requirement |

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
| Design Prepared | 28 December 2026 |
| Submitted to Client | Pending |
| Submission Date | To be recorded after submission |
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
