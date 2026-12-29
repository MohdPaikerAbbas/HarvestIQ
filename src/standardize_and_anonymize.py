"""Orchestrator for Week 2: quantity conversion, farmer anonymization & PII checks.

Run end-to-end synthetic demo:
    python -m src.standardize_and_anonymize --demo

Run on the 12 real monthly client CSVs (outputs saved strictly inside gitignored `data/`):
    python -m src.standardize_and_anonymize \
        --input-dir "<path-to-BOGM_sarson_Dec25_Nov26>" \
        --output-dir data/processed \
        --restricted-map data/restricted/farmer_id_map.csv \
        --log-file logs/week2_standardize_and_anonymize.log
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

import pandas as pd

from src.anonymize_farmers import anonymize_farmers, save_restricted_map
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


def _ensure_inside_data_dir(path: Path) -> Path:
    target = path.resolve()
    if "data" not in [p.lower() for p in target.parts]:
        raise ValueError(
            f"Refusing to write output files outside a gitignored 'data/' directory: {target}"
        )
    return target


def process_units_and_farmers(
    raw_df: pd.DataFrame,
    existing_map: pd.DataFrame | None = None,
    log_file: Path | None = None,
    qty_col: str = "QTY",
    unit_col: str = "UNIT",
    name_col: str = "PARTY_NAME",
    mobile_col: str = "MOBILE",
    village_col: str | None = "VILLAGE",
    party_code_col: str | None = "PARTY_CODE",
    type_col: str | None = "TYPE",
) -> dict[str, pd.DataFrame]:
    """Run unit conversion, optional moisture adjustment, anonymization & PII gate."""
    known_names: list[str] = []
    if name_col in raw_df.columns:
        known_names = (
            raw_df[name_col]
            .dropna()
            .astype(str)
            .str.strip()
            .loc[lambda s: s.str.len() >= 3]
            .unique()
            .tolist()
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
            party_code_col=party_code_col,
            type_col=type_col,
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


def run_batch(
    input_dir: Path,
    output_dir: Path,
    restricted_map_path: Path,
    log_file: Path,
) -> int:
    """Load all monthly CSVs from `input_dir`, standardize, anonymize, save & audit."""
    if not input_dir.exists():
        print(f"ERROR: input directory does not exist: {input_dir}")
        return 1

    csv_files = sorted(input_dir.glob("*.csv"))
    if not csv_files:
        print(f"ERROR: no CSV files found in: {input_dir}")
        return 1

    out_dir = _ensure_inside_data_dir(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    frames: list[pd.DataFrame] = []
    for fpath in csv_files:
        chunk = pd.read_csv(fpath, dtype=str)
        chunk.insert(0, "source_file", fpath.name)
        chunk.insert(
            0,
            "source_row_id",
            [f"{fpath.stem}:R{i + 1:04d}" for i in range(len(chunk))],
        )
        frames.append(chunk)

    raw_df = pd.concat(frames, ignore_index=True)
    raw_unit_counts = raw_df["UNIT"].value_counts(dropna=False).to_dict() if "UNIT" in raw_df.columns else {}

    existing_map = pd.read_csv(restricted_map_path, dtype=str) if restricted_map_path.exists() else None
    result = process_units_and_farmers(raw_df, existing_map=existing_map, log_file=log_file)

    clean_df = result["clean_transactions"]
    dim_farmers = result["dim_farmers"]
    restricted_map = result["restricted_map"]
    issues_df = result["issues"]

    clean_csv = out_dir / "clean_transactions.csv"
    clean_pq = out_dir / "clean_transactions.parquet"
    farmers_csv = out_dir / "dim_farmers.csv"
    farmers_pq = out_dir / "dim_farmers.parquet"
    issues_csv = out_dir / "unit_and_anonymization_issues.csv"

    clean_df.to_csv(clean_csv, index=False, encoding="utf-8")
    clean_df.to_parquet(clean_pq, index=False)
    dim_farmers.to_csv(farmers_csv, index=False, encoding="utf-8")
    dim_farmers.to_parquet(farmers_pq, index=False)
    issues_df.to_csv(issues_csv, index=False, encoding="utf-8")
    saved_map_path = save_restricted_map(restricted_map, restricted_map_path)

    known_names = restricted_map["party_name_normalized"].dropna().astype(str).unique().tolist()
    violations = audit_paths_for_pii(
        [out_dir, log_file],
        known_names=known_names,
    )

    issue_breakdown = (
        issues_df["issue_category"].value_counts().to_dict() if not issues_df.empty else {}
    )
    party_counts = clean_df["party_category"].value_counts().to_dict() if "party_category" in clean_df.columns else {}
    clean_units = set(clean_df["quantity_unit"].dropna().unique().tolist())

    print("=== Batch Standardization & Anonymization Summary ===")
    print(f"Files loaded       : {len(csv_files)}")
    print(f"Total rows in/out  : {len(raw_df)} -> {len(clean_df)}")
    print(f"Raw UNIT counts    : {raw_unit_counts}")
    print(f"Clean quantity_unit: {sorted(clean_units)}")
    print(f"Converted to qtl   : {int(clean_df['unit_conversion_applied'].sum())} row(s)")
    print(f"Party categories   : {party_counts}")
    print(f"dim_farmers count  : {len(dim_farmers)} unique farmer codes")
    print(f"Issue breakdown    : {issue_breakdown}")
    print(f"Outputs written to : {out_dir}")
    print(f"Restricted map     : {saved_map_path}")
    print(f"Log file           : {log_file.resolve()}")
    print(f"Batch PII Audit    : {'PASS' if not violations else 'FAIL'} ({len(violations)} finding(s))")
    for v in violations:
        print(f"  - {v}")
    return 0 if not violations else 1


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
                "TYPE": "Kharid",
                "PARTY_CODE": "F1001",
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
                "TYPE": "Purchase",
                "PARTY_CODE": None,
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
                "TYPE": "PUR",
                "PARTY_CODE": "F1002",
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
                "TYPE": "Tel bikri",
                "PARTY_CODE": "O1",
                "QTY": 1.2,
                "UNIT": "MT",
                "MOISTURE": None,
                "PARTY_NAME": "Synthetic Oil Buyer",
                "MOBILE": None,
                "ADDRESS": "Industrial Area, Example",
                "VILLAGE": None,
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
    parser.add_argument("--input-dir", type=Path, default=None, help="Folder containing monthly raw CSV exports.")
    parser.add_argument("--output-dir", type=Path, default=Path("data/processed"), help="Output folder inside data/.")
    parser.add_argument(
        "--restricted-map",
        type=Path,
        default=Path("data/restricted/farmer_id_map.csv"),
        help="Restricted identity map path inside data/.",
    )
    parser.add_argument(
        "--log-file",
        type=Path,
        default=Path("logs/week2_standardize_and_anonymize.log"),
        help="Privacy-safe run log path.",
    )
    args = parser.parse_args(argv)
    if args.demo:
        return run_demo()
    if args.input_dir is not None:
        return run_batch(args.input_dir, args.output_dir, args.restricted_map, args.log_file)
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
