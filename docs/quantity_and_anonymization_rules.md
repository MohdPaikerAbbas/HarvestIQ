# Quantity Unit Conversion & Farmer Anonymization Rules

> **Canonical Quantity Unit: Quintal (`qtl`)**  
> Aligned with `BrajOil-BRD-v1.0.pdf` (**Rule 1**, **Rule 4**, **R5**, **R11**, **Annexure A.4**) and `design.md` v1.2 (**Rule 1 / `D15`**, **Rule 4 / `D18`**, **Section 6.2**, **Section 15**).

---

## 1. Observed Client Data Profile (12 Monthly Files, Dec 2025 – Nov 2026)

From the twelve monthly ledger exports (`BOGM_sarson_2025_12.csv` – `BOGM_sarson_2026_11.csv`):
- **Total rows:** `4,468` (`3,989` purchases across `Kharid` / `PUR` / `Purchase`, plus `479` context-only oil & cake sales across `Tel bikri` / `Sale` / `Khal bikri`).
- **Observed `UNIT` values (0 nulls):**
  - `Qtl`: **2,849** rows → already in quintals (`× 1.0`)
  - `Bori`: **1,218** rows → `× 0.5` (`1 bori = 50 kg`, BRD Rule 1)
  - `Kg`: **401** rows → `× 0.01` (`1 qtl = 100 kg`)
- **Observed `PARTY_CODE` values:**
  - Purchases (`3,989` rows): **3,853** already have existing farmer codes (`F1000`–`F1419`, 1-to-1 with `MOBILE`); **136** are blank.
  - Oil & cake sales (`479` rows, context only): buyer codes `C1`, `C2`, `O1`, `W1`, `W2` (**17** blank). Buyer codes are excluded from `dim_farmers`.

---

## 2. Quantity Unit Standardization

Every quantity column in the clean analytical tables uses **one canonical unit name: `qtl`** (quintal, where `1 qtl = 100 kg`).  
Ambiguous raw `QTY` and `UNIT` columns are replaced by:
- `quantity_qtl` (`DOUBLE`, rounded to 4 decimals)
- `quantity_unit` (`VARCHAR`, always `"qtl"` for valid rows)
- `unit_conversion_applied` (`BOOLEAN`)
- `unit_conversion_rule` (`VARCHAR`, human-readable conversion rule applied)

### Recognized Source Unit Conversions

| Normalized Source Unit Variants | Multiplier to `qtl` | Documented Rule |
|---|---|---|
| `qtl`, `qtls`, `quintal`, `quintals`, `q` | `× 1.00` | Already in quintals (`1 qtl = 100 kg`) |
| `kg`, `kgs`, `kilogram`, `kilograms`, `kilo`, `kilos` | `× 0.01` | `kg / 100 = qtl` (`1 qtl = 100 kg`) |
| `bori`, `boris`, `bag`, `bags` | `× 0.50` | `bori × 0.5 = qtl` (`1 bori = 50 kg`, `D15`) |
| `tonne`, `tonnes`, `ton`, `tons`, `mt`, `metric ton`, `metric tonne` | `× 10.00` | `tonne × 10 = qtl` (`1 tonne = 1,000 kg`) |

*(Before matching, unit labels are stripped, lowercased, dots/hyphens removed, and internal whitespace collapsed — e.g., `"Qtl." → "qtl"`, `"K.G." → "kg"`.)*

### Invalid or Unknown Values
- **Unknown or missing units** are **never** silently assumed to be quintals. They are set to `NaN` / `None` and recorded in `data_quality_issues` using only `source_row_id`.
- **Non-numeric, zero, or negative quantities** are flagged in `data_quality_issues` and excluded from conversion.

---

## 3. Moisture Weight Adjustment (`design.md` Rule 4, `D18`)

When a valid moisture percentage (`0 <= moisture_pct <= 100`) is present, weight above `8%` moisture receives a `1%` deduction per **full** percentage point above `8%`:

```text
excess_moisture_full_pct = floor(max(moisture_pct - 8, 0))
adjusted_quantity_qtl    = round(quantity_qtl * (1 - 0.01 * excess_moisture_full_pct), 4)
adjusted_quantity_unit   = "qtl"
```

- Missing or invalid moisture values are **not** silently deducted (`adjusted_quantity_qtl = NaN`).
- Both `quantity_qtl` and `adjusted_quantity_qtl` strictly share the canonical unit **`qtl`**.

---

## 4. Farmer Anonymization & `PARTY_CODE` Preservation

Personal identifiers (`PARTY_NAME`, `MOBILE`, `PHONE`, `ADDRESS`, `EMAIL`, `AADHAAR`, `PAN`, etc.) and raw `PARTY_CODE` are **stripped from all clean analytical tables, logs, reports, and repository files**, replaced by standardized `farmer_code` and `party_category` (`"farmer"` | `"buyer"` | `"unknown"`).

### Resolution Priority
1. **Existing `PARTY_CODE`:** Keep stripped uppercase code (e.g., `F1012` for farmers, `O1` for oil buyers).
2. **Recover missing code via `MOBILE`:** Use validated 10-digit Indian mobile number (stripping `+91`/`91`/`0` prefixes) when unambiguous (1-to-1).
3. **Recover missing code via `(name, village)`:** Only when `(normalized_name, normalized_village)` maps uniquely to **1** farmer code (or `normalized_name` maps uniquely to **1** buyer code for sale rows).
4. **Assign deterministic new code if still unmatched:**
   - Unmatched purchase rows receive the next non-colliding sequential farmer code (`F1420+` when `F1000`–`F1419` exist, or `F001+` if starting fresh), sorted deterministically.
   - Ambiguous `(name, village)` matches are **never** silently merged — they receive a new code and a warning entry in `unit_and_anonymization_issues.csv`.
   - Unmatched non-purchase buyer rows receive `B001+`.
   - Rows missing both name and mobile receive `farmer_code = None` and a warning issue (`source_row_id` only).
5. **Clean dimension table (`dim_farmers`):** Strictly `["farmer_code", "village"]`, containing **only** farmer codes matching `^F\d+$` (oil/cake buyer codes `C1`, `C2`, `O1`, `W1`, `W2` are excluded).

### Restricted Mapping Storage
- The raw identity mapping (`farmer_code`, `identity_key`, `party_name_normalized`, `mobile_last10`) is saved **only** inside a gitignored `data/` folder (`data/restricted/farmer_id_map.csv`).
- `save_restricted_map()` refuses to write outside `data/` to prevent accidental Git commits.

---

## 5. Commands (Run on Real 12 Files & Verify Zero PII)

```powershell
# 1. Process all 12 monthly CSVs (outputs written strictly under gitignored data/ and logs/)
python -m src.standardize_and_anonymize `
    --input-dir "<path-to-BOGM_sarson_Dec25_Nov26>" `
    --output-dir data/processed `
    --restricted-map data/restricted/farmer_id_map.csv `
    --log-file logs/week2_standardize_and_anonymize.log

# 2. Run automated PII audit across tracked repo files, clean outputs, and logs
python -m src.privacy_guard `
    --repo-root . `
    --clean-dir data/processed `
    --logs-dir logs `
    --restricted-map data/restricted/farmer_id_map.csv
```
Exit code `0` (`PII AUDIT: PASS`) confirms zero farmer names, phone numbers, emails, or forbidden PII columns appear anywhere in the repository, clean outputs, or run logs.
