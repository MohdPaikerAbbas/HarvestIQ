# Quantity Unit Conversion & Farmer Anonymization Rules

> **Canonical Quantity Unit: Quintal (`qtl`)**  
> Aligned with `design.md` v1.2 — **Rule 1 (`D15`)**, **Rule 4 (`D18`)**, **Section 6.2 (`dim_farmers`)**, and **Section 15 (Data Privacy and Security)**.

---

## 1. Quantity Unit Standardization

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

## 2. Moisture Weight Adjustment (`design.md` Rule 4, `D18`)

When a valid moisture percentage (`0 <= moisture_pct <= 100`) is present, weight above `8%` moisture receives a `1%` deduction per **full** percentage point above `8%`:

```text
excess_moisture_full_pct = floor(max(moisture_pct - 8, 0))
adjusted_quantity_qtl    = round(quantity_qtl * (1 - 0.01 * excess_moisture_full_pct), 4)
adjusted_quantity_unit   = "qtl"
```

- Missing or invalid moisture values are **not** silently deducted (`adjusted_quantity_qtl = NaN`).
- Both `quantity_qtl` and `adjusted_quantity_qtl` strictly share the canonical unit **`qtl`**.

---

## 3. Farmer Anonymization (`F001`, `F002`, ...)

Personal identifiers (`PARTY_NAME`, `MOBILE`, `PHONE`, `ADDRESS`, `EMAIL`, `AADHAAR`, `PAN`, etc.) are **stripped from all clean analytical tables, logs, reports, and repository files**.

### Deterministic Code Assignment
1. **Identity key priority:**
   - If a valid 10-digit Indian mobile number is available (stripping `+91`/`91`/`0` prefixes and punctuation): `mob:<10-digit-number>`.
   - Otherwise, if a non-empty normalized name is available (trimmed, lowercased, collapsed whitespace): `name:<normalized-name>`.
   - If both are missing: `farmer_code = None` and flagged in `data_quality_issues` by `source_row_id` only.
2. **Code format:** Sequential zero-padded codes **`F001`, `F002`, ...** (expanding naturally past `F999` to `F1000`).
3. **Stability across reruns & months:** Previously assigned `identity_key -> farmer_code` mappings are reused from the restricted mapping file; new keys are sorted deterministically before assigning the next code.
4. **Clean dimension table (`dim_farmers`):** Contains only `["farmer_code", "village"]` (never names, phone numbers, or addresses).

### Restricted Mapping Storage
- The raw identity mapping (`farmer_code`, `identity_key`, `party_name_normalized`, `mobile_last10`) is saved **only** inside a gitignored `data/` folder (e.g., `data/restricted/farmer_id_map.csv`).
- `save_restricted_map()` refuses to write to any path outside `data/` to prevent accidental Git commits.

---

## 4. Privacy-Safe Logging & Automated PII Audit

- All logs must use `get_privacy_safe_logger()` from `src/privacy_guard.py`, which attaches `PIIRedactingFilter` to redact:
  - Phone numbers → `[REDACTED_PHONE]`
  - Emails → `[REDACTED_EMAIL]`
  - Known farmer names (when provided) → `[REDACTED_NAME]`
- Log messages contain **only aggregate counts and `source_row_id` diagnostics**.

### Run the Automated PII Audit Search
```powershell
python -m src.privacy_guard --repo-root . --clean-dir data/processed --logs-dir logs
```
Returns exit code `0` (`PASS`) when no farmer names, phones, emails, or forbidden PII columns appear in tracked repo files, clean outputs, or logs; returns `1` (`FAIL`) with sanitized file/line references otherwise.
