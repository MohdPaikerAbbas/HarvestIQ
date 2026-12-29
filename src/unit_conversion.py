"""Quantity unit standardization and moisture weight adjustment (HarvestIQ Phase 1).

Canonical unit: Quintal (`qtl`), where 1 qtl = 100 kg.
Aligned with `design.md` v1.2 — Rule 1 (D15) and Rule 4 (D18).
"""

from __future__ import annotations

import re
from typing import Any

import numpy as np
import pandas as pd

CANONICAL_UNIT = "qtl"

UNIT_RULES: dict[str, tuple[float, str]] = {
    "qtl": (1.0, "Already in quintals (1 qtl = 100 kg)"),
    "qtls": (1.0, "Already in quintals (1 qtl = 100 kg)"),
    "quintal": (1.0, "Already in quintals (1 qtl = 100 kg)"),
    "quintals": (1.0, "Already in quintals (1 qtl = 100 kg)"),
    "q": (1.0, "Already in quintals (1 qtl = 100 kg)"),
    "kg": (0.01, "kg / 100 = qtl (1 qtl = 100 kg)"),
    "kgs": (0.01, "kg / 100 = qtl (1 qtl = 100 kg)"),
    "kilogram": (0.01, "kg / 100 = qtl (1 qtl = 100 kg)"),
    "kilograms": (0.01, "kg / 100 = qtl (1 qtl = 100 kg)"),
    "kilo": (0.01, "kg / 100 = qtl (1 qtl = 100 kg)"),
    "kilos": (0.01, "kg / 100 = qtl (1 qtl = 100 kg)"),
    "bori": (0.5, "bori * 0.5 = qtl (1 bori = 50 kg, D15)"),
    "boris": (0.5, "bori * 0.5 = qtl (1 bori = 50 kg, D15)"),
    "bag": (0.5, "bag * 0.5 = qtl (1 bori/bag = 50 kg, D15)"),
    "bags": (0.5, "bag * 0.5 = qtl (1 bori/bag = 50 kg, D15)"),
    "tonne": (10.0, "tonne * 10 = qtl (1 tonne = 1,000 kg)"),
    "tonnes": (10.0, "tonne * 10 = qtl (1 tonne = 1,000 kg)"),
    "ton": (10.0, "ton * 10 = qtl (1 ton = 1,000 kg)"),
    "tons": (10.0, "ton * 10 = qtl (1 ton = 1,000 kg)"),
    "mt": (10.0, "MT * 10 = qtl (1 MT = 1,000 kg)"),
    "metric ton": (10.0, "metric ton * 10 = qtl (1 tonne = 1,000 kg)"),
    "metric tonne": (10.0, "metric tonne * 10 = qtl (1 tonne = 1,000 kg)"),
}

ISSUE_COLUMNS = [
    "source_row_id",
    "affected_column",
    "validation_rule",
    "issue_category",
    "severity",
    "resolution_status",
]


def normalize_unit_label(raw_unit: Any) -> str | None:
    """Normalize a raw unit label for rule lookup (e.g. 'K.G.' -> 'kg')."""
    if raw_unit is None or pd.isna(raw_unit):
        return None
    text = str(raw_unit).strip().lower()
    if not text:
        return None
    # Strip dots/hyphens/underscores and collapse whitespace
    text = re.sub(r"[.\-_]+", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text or None


def _ensure_row_ids(df: pd.DataFrame, row_id_col: str) -> pd.Series:
    if row_id_col in df.columns:
        return df[row_id_col].astype(str)
    return pd.Series([f"ROW-{i + 1:05d}" for i in range(len(df))], index=df.index)


def standardize_quantities(
    df: pd.DataFrame,
    qty_col: str = "QTY",
    unit_col: str = "UNIT",
    row_id_col: str = "source_row_id",
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Convert raw quantities to canonical quintals (`qtl`).

    Removes raw `qty_col` and `unit_col` from the returned clean DataFrame so
    only the canonical unit (`qtl`) appears in clean data outputs.

    Returns:
        (clean_df, issues_df)
    """
    clean = df.copy()
    issues: list[dict[str, str]] = []

    if clean.empty:
        drop_cols = [c for c in (qty_col, unit_col) if c in clean.columns]
        clean = clean.drop(columns=drop_cols)
        clean["quantity_qtl"] = pd.Series(dtype="float64")
        clean["quantity_unit"] = pd.Series(dtype="object")
        clean["unit_conversion_applied"] = pd.Series(dtype="bool")
        clean["unit_conversion_rule"] = pd.Series(dtype="object")
        return clean, pd.DataFrame(columns=ISSUE_COLUMNS)

    row_ids = _ensure_row_ids(clean, row_id_col)
    if qty_col not in clean.columns:
        raise KeyError(f"Missing required quantity column: '{qty_col}'")
    if unit_col not in clean.columns:
        raise KeyError(f"Missing required unit column: '{unit_col}'")

    qty_numeric = pd.to_numeric(clean[qty_col], errors="coerce")
    unit_norm = clean[unit_col].apply(normalize_unit_label)

    quantity_qtl = pd.Series(np.nan, index=clean.index, dtype="float64")
    quantity_unit = pd.Series(None, index=clean.index, dtype="object")
    conv_applied = pd.Series(False, index=clean.index, dtype="bool")
    conv_rule = pd.Series(None, index=clean.index, dtype="object")

    for idx in clean.index:
        rid = str(row_ids.loc[idx])
        q_val = qty_numeric.loc[idx]
        u_key = unit_norm.loc[idx]
        u_missing = pd.isna(u_key) or u_key is None
        u_str = None if u_missing else str(u_key)

        qty_invalid = pd.isna(q_val) or float(q_val) <= 0.0
        if qty_invalid:
            issues.append(
                {
                    "source_row_id": rid,
                    "affected_column": qty_col,
                    "validation_rule": "quantity_must_be_positive_numeric",
                    "issue_category": "invalid_quantity",
                    "severity": "error",
                    "resolution_status": "flagged_not_converted",
                }
            )

        if u_str is None or u_str not in UNIT_RULES:
            issues.append(
                {
                    "source_row_id": rid,
                    "affected_column": unit_col,
                    "validation_rule": "unit_must_match_documented_rule",
                    "issue_category": "missing_unit" if u_str is None else "unknown_unit",
                    "severity": "error",
                    "resolution_status": "flagged_not_converted",
                }
            )
            continue

        if qty_invalid:
            continue

        factor, rule_desc = UNIT_RULES[u_str]
        quantity_qtl.loc[idx] = round(float(q_val) * factor, 4)
        quantity_unit.loc[idx] = CANONICAL_UNIT
        conv_applied.loc[idx] = factor != 1.0
        conv_rule.loc[idx] = rule_desc

    clean = clean.drop(columns=[qty_col, unit_col])
    clean["quantity_qtl"] = quantity_qtl
    clean["quantity_unit"] = quantity_unit
    clean["unit_conversion_applied"] = conv_applied
    clean["unit_conversion_rule"] = conv_rule

    issues_df = pd.DataFrame(issues, columns=ISSUE_COLUMNS)
    return clean, issues_df


def apply_moisture_weight_adjustment(
    df: pd.DataFrame,
    qty_qtl_col: str = "quantity_qtl",
    moisture_col: str = "moisture_pct",
) -> pd.DataFrame:
    """Apply Rule 4 (D18) moisture deduction: 1% per full % above 8%.

    Preserves `quantity_qtl` and adds `adjusted_quantity_qtl` and
    `adjusted_quantity_unit` (strictly `'qtl'` for valid rows).
    Missing or invalid moisture values produce `NaN` with no silent deduction.
    """
    out = df.copy()
    if out.empty:
        out["adjusted_quantity_qtl"] = pd.Series(dtype="float64")
        out["adjusted_quantity_unit"] = pd.Series(dtype="object")
        return out

    qty_num = pd.to_numeric(out[qty_qtl_col], errors="coerce")
    moist_num = pd.to_numeric(
        out[moisture_col].astype(str).str.replace("%", "", regex=False).str.strip()
        if out[moisture_col].dtype == "object"
        else out[moisture_col],
        errors="coerce",
    )

    valid_mask = qty_num.notna() & (qty_num > 0) & moist_num.notna() & (moist_num >= 0) & (moist_num <= 100)
    adjusted = pd.Series(np.nan, index=out.index, dtype="float64")
    adj_unit = pd.Series(None, index=out.index, dtype="object")

    if valid_mask.any():
        excess_full = np.floor(np.maximum(moist_num.loc[valid_mask] - 8.0, 0.0))
        factor = 1.0 - (0.01 * excess_full)
        adjusted.loc[valid_mask] = (qty_num.loc[valid_mask] * factor).round(4)
        adj_unit.loc[valid_mask] = CANONICAL_UNIT

    out["adjusted_quantity_qtl"] = adjusted
    out["adjusted_quantity_unit"] = adj_unit
    return out
