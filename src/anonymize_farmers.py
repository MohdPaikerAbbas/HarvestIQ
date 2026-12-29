"""Deterministic farmer anonymization (`F001`, `F002`, ...) and PII stripping.

Aligned with `design.md` v1.2 — Section 6.2 (`dim_farmers`) and Section 15
(Data Privacy and Security).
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


def format_farmer_code(num: int) -> str:
    """Format sequential farmer code: 1 -> 'F001', 1000 -> 'F1000'."""
    if num < 1:
        raise ValueError("Farmer sequence number must be >= 1")
    return f"F{num:03d}"


def _next_sequence_number(code_map: dict[str, str]) -> int:
    max_num = 0
    for code in code_map.values():
        m = re.fullmatch(r"F(\d+)", str(code).strip())
        if m:
            max_num = max(max_num, int(m.group(1)))
    return max_num + 1


def _ensure_row_ids(df: pd.DataFrame, row_id_col: str) -> pd.Series:
    if row_id_col in df.columns:
        return df[row_id_col].astype(str)
    return pd.Series([f"ROW-{i + 1:05d}" for i in range(len(df))], index=df.index)


def anonymize_farmers(
    df: pd.DataFrame,
    name_col: str = "PARTY_NAME",
    mobile_col: str = "MOBILE",
    village_col: str | None = "VILLAGE",
    existing_map: pd.DataFrame | None = None,
    row_id_col: str = "source_row_id",
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Replace farmer personal identifiers with stable codes (`F001`, ...).

    Removes all PII columns (names, phones, addresses, emails, Aadhaar/PAN)
    from `clean_df` and `dim_farmers`.

    Returns:
        (clean_df, dim_farmers, restricted_map, issues_df)
    """
    if df.empty:
        drop_cols = [c for c in df.columns if is_pii_column_name(c)]
        clean_empty = df.drop(columns=drop_cols).copy()
        clean_empty["farmer_code"] = pd.Series(dtype="object")
        dim_empty = pd.DataFrame(columns=["farmer_code", "village"])
        map_empty = pd.DataFrame(
            columns=["farmer_code", "identity_key", "party_name_normalized", "mobile_last10"]
        )
        return clean_empty, dim_empty, map_empty, pd.DataFrame(columns=ISSUE_COLUMNS)

    row_ids = _ensure_row_ids(df, row_id_col)

    # Seed lookup from existing restricted map (if provided)
    code_by_key: dict[str, str] = {}
    map_rows: dict[str, dict[str, Any]] = {}
    if existing_map is not None and not existing_map.empty:
        for rec in existing_map.to_dict(orient="records"):
            ikey = str(rec["identity_key"])
            fcode = str(rec["farmer_code"])
            code_by_key[ikey] = fcode
            map_rows[ikey] = {
                "farmer_code": fcode,
                "identity_key": ikey,
                "party_name_normalized": rec.get("party_name_normalized"),
                "mobile_last10": rec.get("mobile_last10"),
            }

    norm_names = df[name_col].apply(normalize_name) if name_col in df.columns else pd.Series(None, index=df.index)
    norm_mobs = df[mobile_col].apply(normalize_mobile) if mobile_col in df.columns else pd.Series(None, index=df.index)

    identity_keys: list[str | None] = []
    for idx in df.index:
        m_raw = norm_mobs.loc[idx]
        nm_raw = norm_names.loc[idx]
        m = None if (m_raw is None or pd.isna(m_raw)) else str(m_raw)
        nm = None if (nm_raw is None or pd.isna(nm_raw)) else str(nm_raw)
        if m is not None:
            identity_keys.append(f"mob:{m}")
        elif nm is not None:
            identity_keys.append(f"name:{nm}")
        else:
            identity_keys.append(None)

    # Assign new sequential codes deterministically (sorted unseen keys)
    new_keys = sorted({k for k in identity_keys if k is not None and k not in code_by_key})
    next_num = _next_sequence_number(code_by_key)
    for ikey in new_keys:
        code_by_key[ikey] = format_farmer_code(next_num)
        next_num += 1

    farmer_codes: list[str | None] = []
    issues: list[dict[str, str]] = []
    for pos, idx in enumerate(df.index):
        ikey = identity_keys[pos]
        if ikey is None:
            farmer_codes.append(None)
            issues.append(
                {
                    "source_row_id": str(row_ids.loc[idx]),
                    "affected_column": f"{name_col}/{mobile_col}",
                    "validation_rule": "farmer_identifier_required",
                    "issue_category": "missing_farmer_identifier",
                    "severity": "warning",
                    "resolution_status": "flagged_unassigned_code",
                }
            )
            continue

        fcode = code_by_key[ikey]
        farmer_codes.append(fcode)
        m_raw = norm_mobs.loc[idx]
        nm_raw = norm_names.loc[idx]
        m_clean = None if (m_raw is None or pd.isna(m_raw)) else str(m_raw)
        nm_clean = None if (nm_raw is None or pd.isna(nm_raw)) else str(nm_raw)
        if ikey not in map_rows:
            map_rows[ikey] = {
                "farmer_code": fcode,
                "identity_key": ikey,
                "party_name_normalized": nm_clean,
                "mobile_last10": m_clean,
            }
        elif not map_rows[ikey].get("party_name_normalized") and nm_clean:
            map_rows[ikey]["party_name_normalized"] = nm_clean

    # Strip all PII columns from clean analytical table
    pii_cols = [c for c in df.columns if is_pii_column_name(c)]
    clean_df = df.drop(columns=pii_cols).copy()
    clean_df["farmer_code"] = pd.Series(farmer_codes, index=df.index, dtype="object")

    # Build dim_farmers (`farmer_code`, `village`) with zero PII
    has_village = village_col is not None and village_col in df.columns
    dim_source = pd.DataFrame(
        {
            "farmer_code": pd.Series(farmer_codes, index=df.index, dtype="object"),
            "village": df[village_col].astype("object") if has_village else pd.Series(None, index=df.index, dtype="object"),
        }
    ).dropna(subset=["farmer_code"])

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
        .sort_values("farmer_code")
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
