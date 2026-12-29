"""Deterministic farmer anonymization and real `PARTY_CODE` preservation.

Aligned with `design.md` v1.2 — Section 6.2 (`dim_farmers`) and Section 15
(Data Privacy and Security).

Key rules for Braj Oil's 12 monthly ledger exports:
- Preserve existing non-null `PARTY_CODE` values (farmers `F1000`–`F1419`,
  oil/cake buyers `C1`/`C2`/`O1`/`W1`/`W2`).
- Recover blank `PARTY_CODE` values safely:
  1. Validated 10-digit `MOBILE` (1-to-1 with farmer code).
  2. Unambiguous `(normalized_name, normalized_village)` match for farmers
     (or unique `normalized_name` match for context-only oil/cake buyers).
  3. Otherwise assign a deterministic, non-colliding new sequential code
     (`F1420+` when `F1000`–`F1419` exist, `F001+` if starting fresh; `B001+`
     for unmatched non-purchase buyer rows).
- Strip ALL personal identifier columns (`PARTY_NAME`, `MOBILE`, `PHONE`,
  `ADDRESS`, `EMAIL`, `AADHAAR`, `PAN`, etc.) and raw `PARTY_CODE` from clean
  analytical tables.
- Keep `dim_farmers` strictly to farmer codes (`^F\\d+$`) with `["farmer_code", "village"]`,
  excluding oil/cake buyer codes (`C1`, `C2`, `O1`, `W1`, `W2`).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pandas as pd

SAFE_DOMAIN_COLUMNS = {
    "market_name",
    "crop_name",
    "variety_name",
    "buy_point_name",
    "commodity_name",
    "file_name",
    "source_file_name",
}

PII_COLUMN_KEYWORDS = (
    "party_name",
    "farmer_name",
    "seller_name",
    "customer_name",
    "full_name",
    "mobile",
    "phone",
    "contact",
    "tel",
    "address",
    "addr",
    "email",
    "aadhaar",
    "aadhar",
    "pan",
)

PURCHASE_TYPES = {"kharid", "pur", "purchase"}
FARMER_CODE_RE = re.compile(r"^F(\d+)$")
BUYER_CODE_RE = re.compile(r"^B(\d+)$")

ISSUE_COLUMNS = [
    "source_row_id",
    "affected_column",
    "validation_rule",
    "issue_category",
    "severity",
    "resolution_status",
]


def is_pii_column_name(col_name: str) -> bool:
    """Return True if a column name indicates personal data."""
    low = col_name.strip().lower()
    if low in SAFE_DOMAIN_COLUMNS:
        return False
    if low == "name" or low.endswith("_name"):
        return True
    return any(kw in low for kw in PII_COLUMN_KEYWORDS)


def normalize_mobile(val: Any) -> str | None:
    """Extract a validated 10-digit Indian mobile number, or None."""
    if val is None or pd.isna(val):
        return None
    digits = re.sub(r"\D+", "", str(val))
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) == 10 and digits[0] in "6789":
        return digits
    return None


def normalize_name(val: Any) -> str | None:
    """Normalize a raw farmer/party name for deterministic key matching."""
    if val is None or pd.isna(val):
        return None
    cleaned = re.sub(r"\s+", " ", str(val)).strip().lower()
    return cleaned or None


def normalize_village(val: Any) -> str:
    """Normalize village text for `(name, village)` lookup."""
    if val is None or pd.isna(val):
        return ""
    return re.sub(r"\s+", " ", str(val)).strip().lower()


def _clean_code(val: Any) -> str | None:
    if val is None or pd.isna(val):
        return None
    text = str(val).strip().upper()
    return text or None


def _is_purchase_row(type_val: Any) -> bool:
    if type_val is None or pd.isna(type_val):
        return True
    return str(type_val).strip().lower() in PURCHASE_TYPES


def format_farmer_code(num: int) -> str:
    """Format sequential farmer code: 1 -> 'F001', 1420 -> 'F1420'."""
    if num < 1:
        raise ValueError("Farmer sequence number must be >= 1")
    return f"F{num:03d}"


def format_buyer_code(num: int) -> str:
    """Format sequential fallback buyer code: 1 -> 'B001'."""
    if num < 1:
        raise ValueError("Buyer sequence number must be >= 1")
    return f"B{num:03d}"


def _next_sequence_number(codes: set[str], pattern: re.Pattern[str]) -> int:
    max_num = 0
    for code in codes:
        m = pattern.fullmatch(str(code).strip())
        if m:
            max_num = max(max_num, int(m.group(1)))
    return max_num + 1


def _ensure_row_ids(df: pd.DataFrame, row_id_col: str) -> pd.Series:
    if row_id_col in df.columns:
        return df[row_id_col].astype(str)
    return pd.Series([f"ROW-{i + 1:05d}" for i in range(len(df))], index=df.index)


def _opt_str(val: Any) -> str | None:
    return None if (val is None or pd.isna(val)) else str(val)


def _classify_party(code: str | None) -> str:
    if code is None:
        return "unknown"
    if FARMER_CODE_RE.fullmatch(code):
        return "farmer"
    return "buyer"


def anonymize_farmers(
    df: pd.DataFrame,
    name_col: str = "PARTY_NAME",
    mobile_col: str = "MOBILE",
    village_col: str | None = "VILLAGE",
    party_code_col: str | None = "PARTY_CODE",
    type_col: str | None = "TYPE",
    existing_map: pd.DataFrame | None = None,
    row_id_col: str = "source_row_id",
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Replace personal identifiers with stable codes (preserving real `PARTY_CODE`s).

    Removes all PII columns (names, phones, addresses, emails, Aadhaar/PAN)
    and raw `party_code_col` from `clean_df` and `dim_farmers`.

    Returns:
        (clean_df, dim_farmers, restricted_map, issues_df)
    """
    if df.empty:
        drop_cols = [c for c in df.columns if is_pii_column_name(c)]
        if party_code_col and party_code_col in df.columns:
            drop_cols.append(party_code_col)
        clean_empty = df.drop(columns=list(dict.fromkeys(drop_cols))).copy()
        clean_empty["farmer_code"] = pd.Series(dtype="object")
        clean_empty["party_category"] = pd.Series(dtype="object")
        dim_empty = pd.DataFrame(columns=["farmer_code", "village"])
        map_empty = pd.DataFrame(
            columns=["farmer_code", "identity_key", "party_name_normalized", "mobile_last10"]
        )
        return clean_empty, dim_empty, map_empty, pd.DataFrame(columns=ISSUE_COLUMNS)

    row_ids = _ensure_row_ids(df, row_id_col)
    has_party_code = party_code_col is not None and party_code_col in df.columns
    has_type = type_col is not None and type_col in df.columns
    has_village = village_col is not None and village_col in df.columns

    norm_names = (
        df[name_col].apply(normalize_name)
        if name_col in df.columns
        else pd.Series(None, index=df.index, dtype="object")
    )
    norm_mobs = (
        df[mobile_col].apply(normalize_mobile)
        if mobile_col in df.columns
        else pd.Series(None, index=df.index, dtype="object")
    )
    norm_vils = (
        df[village_col].apply(normalize_village)
        if has_village
        else pd.Series("", index=df.index, dtype="object")
    )
    raw_codes = (
        df[party_code_col].apply(_clean_code)
        if has_party_code
        else pd.Series(None, index=df.index, dtype="object")
    )
    is_purchase = (
        df[type_col].apply(_is_purchase_row)
        if has_type
        else pd.Series(True, index=df.index, dtype="bool")
    )

    # Seed known mappings from existing_map first
    all_codes: set[str] = set()
    code_by_key: dict[str, str] = {}
    mob_candidates: dict[str, set[str]] = {}
    nv_candidates: dict[tuple[str, str], set[str]] = {}
    sale_name_candidates: dict[str, set[str]] = {}
    map_rows: dict[tuple[str, str], dict[str, Any]] = {}

    if existing_map is not None and not existing_map.empty:
        for rec in existing_map.to_dict(orient="records"):
            ikey = _opt_str(rec.get("identity_key"))
            fcode = _clean_code(rec.get("farmer_code"))
            p_name = _opt_str(rec.get("party_name_normalized"))
            p_mob = _opt_str(rec.get("mobile_last10"))
            if fcode:
                all_codes.add(fcode)
            if ikey and fcode:
                code_by_key[ikey] = fcode
                if ikey.startswith("mob:"):
                    mob_candidates.setdefault(ikey[4:], set()).add(fcode)
                map_rows[(fcode, ikey)] = {
                    "farmer_code": fcode,
                    "identity_key": ikey,
                    "party_name_normalized": p_name,
                    "mobile_last10": p_mob,
                }
            if p_mob and fcode:
                mob_candidates.setdefault(p_mob, set()).add(fcode)

    # Harvest trusted lookup candidates from non-null PARTY_CODE rows in current batch
    for idx in df.index:
        code = _clean_code(raw_codes.loc[idx])
        if code is None:
            continue
        all_codes.add(code)
        mob = _opt_str(norm_mobs.loc[idx])
        nm = _opt_str(norm_names.loc[idx])
        vil = str(norm_vils.loc[idx])
        pur_flag = bool(is_purchase.loc[idx])

        if mob is not None:
            mob_candidates.setdefault(mob, set()).add(code)
        if pur_flag and nm is not None:
            nv_candidates.setdefault((nm, vil), set()).add(code)
        elif (not pur_flag) and nm is not None:
            sale_name_candidates.setdefault(nm, set()).add(code)

    # Keep only unambiguous (1-to-1) lookup mappings
    mob_to_code = {m: next(iter(cs)) for m, cs in mob_candidates.items() if len(cs) == 1}
    nv_to_code = {k: next(iter(cs)) for k, cs in nv_candidates.items() if len(cs) == 1}
    sale_name_to_code = {n: next(iter(cs)) for n, cs in sale_name_candidates.items() if len(cs) == 1}

    # First pass: resolve existing / recoverable codes and collect truly new keys
    resolved_entries: list[tuple[str | None, str | None, str | None]] = []
    # Tuple: (code_or_none, fallback_new_key_or_none, resolution_issue_category_or_none)
    for idx in df.index:
        existing_c = _clean_code(raw_codes.loc[idx])
        mob = _opt_str(norm_mobs.loc[idx])
        nm = _opt_str(norm_names.loc[idx])
        vil = str(norm_vils.loc[idx])
        pur_flag = bool(is_purchase.loc[idx])

        if existing_c is not None:
            resolved_entries.append((existing_c, None, None))
            continue

        if mob is not None and mob in mob_to_code:
            resolved_entries.append((mob_to_code[mob], None, "recovered_code_by_mobile"))
            continue

        if pur_flag and nm is not None and (nm, vil) in nv_to_code:
            resolved_entries.append((nv_to_code[(nm, vil)], None, "recovered_code_by_name_village"))
            continue

        if (not pur_flag) and nm is not None and nm in sale_name_to_code:
            resolved_entries.append((sale_name_to_code[nm], None, "recovered_code_by_name_village"))
            continue

        # Check existing_map fallback key
        if mob is not None:
            ikey = f"mob:{mob}"
            if ikey in code_by_key:
                resolved_entries.append((code_by_key[ikey], None, "recovered_code_by_mobile"))
            else:
                resolved_entries.append((None, ikey, "assigned_new_code"))
            continue

        if nm is not None:
            # Check plain name key first for backwards compatibility when no VILLAGE col exists
            plain_key = f"name:{nm}"
            scoped_key = plain_key if not has_village else f"name:{nm}|vil:{vil}"
            if plain_key in code_by_key:
                resolved_entries.append((code_by_key[plain_key], None, None))
            elif scoped_key in code_by_key:
                resolved_entries.append((code_by_key[scoped_key], None, None))
            else:
                is_ambig = pur_flag and len(nv_candidates.get((nm, vil), set())) > 1
                issue_cat = (
                    "assigned_new_code_ambiguous_name"
                    if is_ambig
                    else "assigned_new_code"
                )
                resolved_entries.append((None, scoped_key, issue_cat))
            continue

        resolved_entries.append((None, None, "missing_farmer_identifier"))

    # Assign deterministic non-colliding codes for genuinely new keys
    new_farmer_keys = sorted(
        {
            ikey
            for (c, ikey, _), pur in zip(resolved_entries, is_purchase)
            if c is None and ikey is not None and bool(pur)
        }
    )
    new_buyer_keys = sorted(
        {
            ikey
            for (c, ikey, _), pur in zip(resolved_entries, is_purchase)
            if c is None and ikey is not None and (not bool(pur))
        }
    )

    next_f = _next_sequence_number(all_codes, FARMER_CODE_RE)
    for ikey in new_farmer_keys:
        new_c = format_farmer_code(next_f)
        code_by_key[ikey] = new_c
        all_codes.add(new_c)
        next_f += 1

    next_b = _next_sequence_number(all_codes, BUYER_CODE_RE)
    for ikey in new_buyer_keys:
        new_c = format_buyer_code(next_b)
        code_by_key[ikey] = new_c
        all_codes.add(new_c)
        next_b += 1

    # Second pass: finalize codes, restricted map, and issues
    final_codes: list[str | None] = []
    final_cats: list[str] = []
    issues: list[dict[str, str]] = []

    for pos, idx in enumerate(df.index):
        c, ikey, issue_cat = resolved_entries[pos]
        rid = str(row_ids.loc[idx])
        mob = _opt_str(norm_mobs.loc[idx])
        nm = _opt_str(norm_names.loc[idx])
        vil = str(norm_vils.loc[idx])

        fcode = c if c is not None else (code_by_key[ikey] if ikey is not None else None)
        final_codes.append(fcode)
        final_cats.append(_classify_party(fcode))

        if issue_cat == "missing_farmer_identifier":
            issues.append(
                {
                    "source_row_id": rid,
                    "affected_column": f"{name_col}/{mobile_col}",
                    "validation_rule": "farmer_identifier_required",
                    "issue_category": issue_cat,
                    "severity": "warning",
                    "resolution_status": "flagged_unassigned_code",
                }
            )
        elif issue_cat in ("recovered_code_by_mobile", "recovered_code_by_name_village"):
            issues.append(
                {
                    "source_row_id": rid,
                    "affected_column": party_code_col or "PARTY_CODE",
                    "validation_rule": "missing_party_code_recovered",
                    "issue_category": issue_cat,
                    "severity": "info",
                    "resolution_status": "recovered_existing_code",
                }
            )
        elif issue_cat in ("assigned_new_code", "assigned_new_code_ambiguous_name"):
            # Only emit info issue if a PARTY_CODE column existed (real missing code case)
            if has_party_code:
                issues.append(
                    {
                        "source_row_id": rid,
                        "affected_column": party_code_col or "PARTY_CODE",
                        "validation_rule": "party_code_assigned_deterministically",
                        "issue_category": issue_cat,
                        "severity": "warning" if "ambiguous" in issue_cat else "info",
                        "resolution_status": "assigned_new_code",
                    }
                )

        if fcode is not None:
            key_for_map = ikey or (
                f"mob:{mob}" if mob is not None else (f"name:{nm}|vil:{vil}" if nm is not None else f"code:{fcode}")
            )
            map_key = (fcode, key_for_map)
            if map_key not in map_rows:
                map_rows[map_key] = {
                    "farmer_code": fcode,
                    "identity_key": key_for_map,
                    "party_name_normalized": nm,
                    "mobile_last10": mob,
                }
            elif not map_rows[map_key].get("party_name_normalized") and nm is not None:
                map_rows[map_key]["party_name_normalized"] = nm

    # Drop ALL PII columns and raw PARTY_CODE column from clean table
    drop_cols = [c for c in df.columns if is_pii_column_name(c)]
    if party_code_col and party_code_col in df.columns:
        drop_cols.append(party_code_col)
    clean_df = df.drop(columns=list(dict.fromkeys(drop_cols))).copy()
    clean_df["farmer_code"] = pd.Series(final_codes, index=df.index, dtype="object")
    clean_df["party_category"] = pd.Series(final_cats, index=df.index, dtype="object")

    # Build dim_farmers strictly from farmer codes (^F\d+$) — exclude buyer codes (O1/W1/C1)
    dim_source = pd.DataFrame(
        {
            "farmer_code": pd.Series(final_codes, index=df.index, dtype="object"),
            "village": df[village_col].astype("object")
            if has_village
            else pd.Series(None, index=df.index, dtype="object"),
        }
    ).dropna(subset=["farmer_code"])
    dim_source = dim_source[dim_source["farmer_code"].astype(str).str.match(FARMER_CODE_RE)]

    if dim_source.empty:
        dim_farmers = pd.DataFrame(columns=["farmer_code", "village"])
    else:
        def _first_non_blank(series: pd.Series) -> str | None:
            for val in series:
                if val is not None and not pd.isna(val):
                    txt = str(val).strip()
                    if txt:
                        return txt
            return None

        dim_farmers = (
            dim_source.groupby("farmer_code", as_index=False, sort=True)["village"]
            .agg(_first_non_blank)
        )

    restricted_map = (
        pd.DataFrame(
            list(map_rows.values()),
            columns=["farmer_code", "identity_key", "party_name_normalized", "mobile_last10"],
        )
        .sort_values(["farmer_code", "identity_key"])
        .reset_index(drop=True)
    )
    issues_df = pd.DataFrame(issues, columns=ISSUE_COLUMNS)
    return clean_df, dim_farmers, restricted_map, issues_df


def save_restricted_map(restricted_map: pd.DataFrame, path: str | Path) -> Path:
    """Save the restricted identity mapping ONLY inside a gitignored `data/` folder."""
    target = Path(path).resolve()
    parts_lower = [p.lower() for p in target.parts]
    if "data" not in parts_lower:
        raise ValueError(
            f"Refusing to save restricted identity map outside a 'data/' directory: {target}"
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    restricted_map.to_csv(target, index=False, encoding="utf-8")
    return target
