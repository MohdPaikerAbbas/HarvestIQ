"""Orchestrator for Week 2: quantity conversion, farmer anonymization & PII checks.

Run end-to-end synthetic demo:
    python -m src.standardize_and_anonymize --demo
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

import pandas as pd

from src.anonymize_farmers import anonymize_farmers
from src.privacy_guard import (
    audit_dataframe_for_pii,
    audit_paths_for_pii,
    close_logger_handlers,
    get_privacy_safe_logger,
)
from src.unit_conversion import (
    CANONICAL_UNIT,
    apply_moisture_weight_adjustment,
    standardize_quantities,
)


def process_units_and_farmers(
    raw_df: pd.DataFrame,
    existing_map: pd.DataFrame | None = None,
    log_file: Path | None = None,
    qty_col: str = "QTY",
    unit_col: str = "UNIT",
    name_col: str = "PARTY_NAME",
    mobile_col: str = "MOBILE",
    village_col: str | None = "VILLAGE",
) -> dict[str, pd.DataFrame]:
    """Run unit conversion, optional moisture adjustment, anonymization & PII gate."""
    known_names: list[str] = []
    if name_col in raw_df.columns:
        known_names = (
            raw_df[name_col].dropna().astype(str).str.strip().loc[lambda s: s.str.len() >= 3].unique().tolist()
        )

    logger = get_privacy_safe_logger(
        "harvestiq.standardize",
        log_file=log_file,
        extra_terms=known_names,
    )
    try:
        logger.info("Starting unit conversion and anonymization on %d input rows.", len(raw_df))

        clean_df, unit_issues = standardize_quantities(raw_df, qty_col=qty_col, unit_col=unit_col)
        if "MOISTURE" in clean_df.columns:
            clean_df = apply_moisture_weight_adjustment(clean_df, moisture_col="MOISTURE")
        elif "moisture_pct" in clean_df.columns:
            clean_df = apply_moisture_weight_adjustment(clean_df, moisture_col="moisture_pct")

        clean_df, dim_farmers, restricted_map, anon_issues = anonymize_farmers(
            clean_df,
            name_col=name_col,
            mobile_col=mobile_col,
            village_col=village_col,
            existing_map=existing_map,
        )

        combined_issues = pd.concat([unit_issues, anon_issues], ignore_index=True)

        # Hard privacy gate before returning any clean outputs
        violations = audit_dataframe_for_pii(
            clean_df, known_names=known_names, label="clean_transactions"
        ) + audit_dataframe_for_pii(
            dim_farmers, known_names=known_names, label="dim_farmers"
        )
        if violations:
            logger.error("Privacy gate FAILED with %d violation(s).", len(violations))
            raise ValueError("PII detected in clean output: " + "; ".join(violations))

        converted_count = int(clean_df["unit_conversion_applied"].sum()) if not clean_df.empty else 0
        logger.info(
            "Completed: %d rows standardized to '%s' (%d converted from non-qtl units), "
            "%d unique farmer code(s), %d flagged issue(s), 0 PII violations.",
            len(clean_df),
            CANONICAL_UNIT,
            converted_count,
            len(dim_farmers),
            len(combined_issues),
        )
    finally:
        close_logger_handlers(logger)

    return {
        "clean_transactions": clean_df,
        "dim_farmers": dim_farmers,
        "restricted_map": restricted_map,
        "issues": combined_issues,
    }


def run_demo() -> int:
    """Run an in-memory/temp-dir demonstration with synthetic Braj Oil rows."""
    # Construct synthetic mobile strings at runtime so no phone literal sits in source.
    demo_mob_a = "+91 " + "98765" + "43210"
    demo_mob_a_alt = "0" + "98765" + "43210"
    demo_mob_b = "91234" + "56789"

    demo_raw = pd.DataFrame(
        [
            {
                "source_row_id": "DEMO-0001",
                "TXN_DATE": "2026-03-10",
                "QTY": 250,
                "UNIT": "kg",
                "MOISTURE": 9.5,
                "PARTY_NAME": "Synthetic Farmer Alpha",
                "MOBILE": demo_mob_a,
                "ADDRESS": "House 12, Demo Lane",
                "VILLAGE": "Bharatpur",
            },
            {
                "source_row_id": "DEMO-0002",
                "TXN_DATE": "2026-03-11",
                "QTY": 40,
                "UNIT": "bori",
                "MOISTURE": 7.5,
                "PARTY_NAME": "Synthetic Farmer Alpha",
                "MOBILE": demo_mob_a_alt,
                "ADDRESS": "House 12, Demo Lane",
                "VILLAGE": "Bharatpur",
            },
            {
                "source_row_id": "DEMO-0003",
                "TXN_DATE": "2026-03-12",
                "QTY": 12.5,
                "UNIT": "Qtl.",
                "MOISTURE": 10.2,
                "PARTY_NAME": "Synthetic Farmer Beta",
                "MOBILE": demo_mob_b,
                "ADDRESS": "Plot 7, Sample Road",
                "VILLAGE": "Nadbai",
            },
            {
                "source_row_id": "DEMO-0004",
                "TXN_DATE": "2026-03-13",
                "QTY": 1.2,
                "UNIT": "MT",
                "MOISTURE": None,
                "PARTY_NAME": "Synthetic Farmer Gamma",
                "MOBILE": None,
                "ADDRESS": "Near Canal, Example",
                "VILLAGE": "Alwar",
            },
        ]
    )

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        log_path = tmp_path / "demo.log"
        result = process_units_and_farmers(demo_raw, log_file=log_path)

        clean_csv = tmp_path / "clean_transactions.csv"
        farmers_csv = tmp_path / "dim_farmers.csv"
        result["clean_transactions"].to_csv(clean_csv, index=False)
        result["dim_farmers"].to_csv(farmers_csv, index=False)

        known_names = demo_raw["PARTY_NAME"].unique().tolist()
        violations = audit_paths_for_pii(
            [log_path, clean_csv, farmers_csv],
            known_names=known_names,
        )
        print("=== Clean Transactions ===")
        print(result["clean_transactions"].to_string(index=False))
        print("\n=== dim_farmers ===")
        print(result["dim_farmers"].to_string(index=False))
        print("\n=== Issues ===")
        print(result["issues"].to_string(index=False) if not result["issues"].empty else "(none)")
        print(f"\nDemo PII Audit: {'PASS' if not violations else 'FAIL'} ({len(violations)} finding(s))")
        return 0 if not violations else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="HarvestIQ unit conversion & farmer anonymization.")
    parser.add_argument("--demo", action="store_true", help="Run synthetic demo and verify PII audit.")
    args = parser.parse_args(argv)
    if args.demo:
        return run_demo()
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
