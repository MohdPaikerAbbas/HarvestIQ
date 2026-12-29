"""Unit tests for Week 2: unit conversion, farmer anonymization & PII guard.

Compatible with both `pytest` and `python -m unittest`.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from src.anonymize_farmers import (
    anonymize_farmers,
    format_farmer_code,
    normalize_mobile,
    save_restricted_map,
)
from src.privacy_guard import (
    audit_dataframe_for_pii,
    audit_paths_for_pii,
    get_privacy_safe_logger,
    redact_pii,
)
from src.standardize_and_anonymize import process_units_and_farmers
from src.unit_conversion import (
    CANONICAL_UNIT,
    apply_moisture_weight_adjustment,
    standardize_quantities,
)


class TestUnitConversion(unittest.TestCase):
    def test_all_supported_units_convert_to_qtl(self) -> None:
        raw = pd.DataFrame(
            [
                {"source_row_id": "R1", "QTY": 10, "UNIT": "qtl"},
                {"source_row_id": "R2", "QTY": 10, "UNIT": "Quintal"},
                {"source_row_id": "R3", "QTY": 250, "UNIT": "kg"},
                {"source_row_id": "R4", "QTY": 500, "UNIT": "K.G.S."},
                {"source_row_id": "R5", "QTY": 20, "UNIT": "bori"},
                {"source_row_id": "R6", "QTY": 6, "UNIT": "bags"},
                {"source_row_id": "R7", "QTY": 2.5, "UNIT": "MT"},
                {"source_row_id": "R8", "QTY": 1.2, "UNIT": "tonne"},
            ]
        )
        clean, issues = standardize_quantities(raw)
        self.assertTrue(issues.empty)
        self.assertNotIn("QTY", clean.columns)
        self.assertNotIn("UNIT", clean.columns)
        self.assertEqual(set(clean["quantity_unit"]), {CANONICAL_UNIT})
        expected = [10.0, 10.0, 2.5, 5.0, 10.0, 3.0, 25.0, 12.0]
        self.assertEqual(clean["quantity_qtl"].tolist(), expected)

    def test_unknown_missing_units_and_invalid_qty_are_flagged(self) -> None:
        raw = pd.DataFrame(
            [
                {"source_row_id": "R1", "QTY": 10, "UNIT": "bushel"},
                {"source_row_id": "R2", "QTY": 10, "UNIT": None},
                {"source_row_id": "R3", "QTY": -5, "UNIT": "qtl"},
                {"source_row_id": "R4", "QTY": "abc", "UNIT": "kg"},
            ]
        )
        clean, issues = standardize_quantities(raw)
        self.assertTrue(clean["quantity_qtl"].isna().all())
        self.assertEqual(len(issues), 4)
        self.assertEqual(
            set(issues["issue_category"]),
            {"unknown_unit", "missing_unit", "invalid_quantity"},
        )

    def test_moisture_weight_adjustment_rule_4(self) -> None:
        df = pd.DataFrame(
            [
                {"quantity_qtl": 100.0, "moisture_pct": 8.0},   # 0 full % above -> 100
                {"quantity_qtl": 100.0, "moisture_pct": 8.9},   # 0 full % above -> 100
                {"quantity_qtl": 100.0, "moisture_pct": 9.0},   # 1 full % above -> 99
                {"quantity_qtl": 100.0, "moisture_pct": 10.7},  # 2 full % above -> 98
                {"quantity_qtl": 100.0, "moisture_pct": None},  # missing -> NaN
            ]
        )
        out = apply_moisture_weight_adjustment(df)
        self.assertEqual(out["adjusted_quantity_qtl"].iloc[0], 100.0)
        self.assertEqual(out["adjusted_quantity_qtl"].iloc[1], 100.0)
        self.assertEqual(out["adjusted_quantity_qtl"].iloc[2], 99.0)
        self.assertEqual(out["adjusted_quantity_qtl"].iloc[3], 98.0)
        self.assertTrue(pd.isna(out["adjusted_quantity_qtl"].iloc[4]))
        self.assertEqual(set(out["adjusted_quantity_unit"].dropna()), {CANONICAL_UNIT})


class TestFarmerAnonymization(unittest.TestCase):
    def test_mobile_normalization_and_code_format(self) -> None:
        self.assertEqual(normalize_mobile("+91 98765-43210"), "9876543210")
        self.assertEqual(normalize_mobile("09876543210"), "9876543210")
        self.assertIsNone(normalize_mobile("12345"))
        self.assertEqual(format_farmer_code(1), "F001")
        self.assertEqual(format_farmer_code(42), "F042")
        self.assertEqual(format_farmer_code(1000), "F1000")

    def test_deterministic_codes_and_pii_stripping(self) -> None:
        raw = pd.DataFrame(
            [
                {
                    "source_row_id": "R1",
                    "PARTY_NAME": "Test Farmer One",
                    "MOBILE": "+91 9876543210",
                    "PHONE": "9876543210",
                    "ADDRESS": "Lane 1, Demo Town",
                    "VILLAGE": "Bharatpur",
                    "market_name": "Bharatpur APMC",
                },
                {
                    "source_row_id": "R2",
                    "PARTY_NAME": "  test   farmer one ",
                    "MOBILE": "09876543210",
                    "PHONE": "09876543210",
                    "ADDRESS": "Lane 1, Demo Town",
                    "VILLAGE": "Bharatpur",
                    "market_name": "Bharatpur APMC",
                },
                {
                    "source_row_id": "R3",
                    "PARTY_NAME": "Test Farmer Two",
                    "MOBILE": None,
                    "PHONE": None,
                    "ADDRESS": "Lane 2",
                    "VILLAGE": "Nadbai",
                    "market_name": "Nadbai APMC",
                },
                {
                    "source_row_id": "R4",
                    "PARTY_NAME": None,
                    "MOBILE": None,
                    "PHONE": None,
                    "ADDRESS": None,
                    "VILLAGE": "Alwar",
                    "market_name": "Bharatpur APMC",
                },
            ]
        )
        clean, dim_farmers, rmap, issues = anonymize_farmers(raw)

        # PII columns removed, safe market_name kept
        for col in ("PARTY_NAME", "MOBILE", "PHONE", "ADDRESS"):
            self.assertNotIn(col, clean.columns)
            self.assertNotIn(col, dim_farmers.columns)
        self.assertIn("market_name", clean.columns)

        # Same phone maps to same farmer_code
        self.assertEqual(clean.loc[0, "farmer_code"], clean.loc[1, "farmer_code"])
        self.assertTrue(str(clean.loc[0, "farmer_code"]).startswith("F"))
        self.assertEqual(len(dim_farmers), 2)
        self.assertEqual(list(dim_farmers.columns), ["farmer_code", "village"])
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues.iloc[0]["issue_category"], "missing_farmer_identifier")

        # Cross-month stability using existing_map
        next_month = pd.DataFrame(
            [
                {
                    "source_row_id": "R5",
                    "PARTY_NAME": "Test Farmer One",
                    "MOBILE": "9876543210",
                    "VILLAGE": "Bharatpur",
                },
                {
                    "source_row_id": "R6",
                    "PARTY_NAME": "Test Farmer Three",
                    "MOBILE": "9988776655",
                    "VILLAGE": "Kherli",
                },
            ]
        )
        clean2, _, rmap2, _ = anonymize_farmers(next_month, existing_map=rmap)
        self.assertEqual(clean2.loc[0, "farmer_code"], clean.loc[0, "farmer_code"])
        self.assertEqual(clean2.loc[1, "farmer_code"], "F003")
        self.assertEqual(len(rmap2), 3)

    def test_save_restricted_map_blocks_non_data_paths(self) -> None:
        rmap = pd.DataFrame(
            [{"farmer_code": "F001", "identity_key": "mob:9876543210", "party_name_normalized": "a", "mobile_last10": "9876543210"}]
        )
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                save_restricted_map(rmap, Path(tmp) / "outside" / "farmer_map.csv")
            ok_path = save_restricted_map(rmap, Path(tmp) / "data" / "restricted" / "farmer_map.csv")
            self.assertTrue(ok_path.exists())

    def test_preserves_real_party_codes_and_excludes_buyers_from_dim_farmers(self) -> None:
        raw = pd.DataFrame(
            [
                {
                    "source_row_id": "R1",
                    "TYPE": "Kharid",
                    "PARTY_CODE": "F1000",
                    "PARTY_NAME": "Grower Same Name",
                    "MOBILE": "9876500001",
                    "VILLAGE": "Sewar",
                },
                {
                    "source_row_id": "R2",
                    "TYPE": "Purchase",
                    "PARTY_CODE": "F1005",
                    "PARTY_NAME": "Grower Same Name",
                    "MOBILE": "9876500002",
                    "VILLAGE": "Sewar",
                },
                {
                    "source_row_id": "R3",
                    "TYPE": "PUR",
                    "PARTY_CODE": None,
                    "PARTY_NAME": "Grower Same Name",
                    "MOBILE": "09876500001",
                    "VILLAGE": "Sewar",
                },
                {
                    "source_row_id": "R4",
                    "TYPE": "Kharid",
                    "PARTY_CODE": None,
                    "PARTY_NAME": "Unique Grower",
                    "MOBILE": "9876500003",
                    "VILLAGE": "Kaman",
                },
                {
                    "source_row_id": "R5",
                    "TYPE": "PUR",
                    "PARTY_CODE": "F1002",
                    "PARTY_NAME": "Unique Grower",
                    "MOBILE": "9876500003",
                    "VILLAGE": "Kaman",
                },
                {
                    "source_row_id": "R6",
                    "TYPE": "Kharid",
                    "PARTY_CODE": None,
                    "PARTY_NAME": "Unique Grower",
                    "MOBILE": None,
                    "VILLAGE": "Kaman",
                },
                {
                    "source_row_id": "R7",
                    "TYPE": "Kharid",
                    "PARTY_CODE": None,
                    "PARTY_NAME": "Grower Same Name",
                    "MOBILE": None,
                    "VILLAGE": "Sewar",
                },
                {
                    "source_row_id": "R8",
                    "TYPE": "Tel bikri",
                    "PARTY_CODE": "O1",
                    "PARTY_NAME": "Oil Buyer Corp",
                    "MOBILE": None,
                    "VILLAGE": None,
                },
                {
                    "source_row_id": "R9",
                    "TYPE": "Sale",
                    "PARTY_CODE": None,
                    "PARTY_NAME": "Oil Buyer Corp",
                    "MOBILE": None,
                    "VILLAGE": None,
                },
            ]
        )
        clean, dim_farmers, _rmap, issues = anonymize_farmers(raw)

        # Raw PARTY_CODE and PII columns removed
        for col in ("PARTY_CODE", "PARTY_NAME", "MOBILE"):
            self.assertNotIn(col, clean.columns)

        codes = clean["farmer_code"].tolist()
        self.assertEqual(codes[0], "F1000")  # preserved
        self.assertEqual(codes[1], "F1005")  # preserved
        self.assertEqual(codes[2], "F1000")  # recovered by MOBILE
        self.assertEqual(codes[3], "F1002")  # recovered by MOBILE from R5
        self.assertEqual(codes[4], "F1002")  # preserved
        self.assertEqual(codes[5], "F1002")  # recovered by unique (name, village)
        self.assertEqual(codes[6], "F1006")  # ambiguous (name, village) -> non-colliding new code
        self.assertEqual(codes[7], "O1")     # buyer code preserved
        self.assertEqual(codes[8], "O1")     # buyer code recovered by unique name

        # dim_farmers contains ONLY farmer codes (^F\d+$), never buyer O1
        self.assertEqual(set(dim_farmers["farmer_code"]), {"F1000", "F1002", "F1005", "F1006"})
        self.assertNotIn("O1", set(dim_farmers["farmer_code"]))
        self.assertIn("assigned_new_code_ambiguous_name", set(issues["issue_category"]))
        self.assertIn("recovered_code_by_mobile", set(issues["issue_category"]))
        self.assertIn("recovered_code_by_name_village", set(issues["issue_category"]))


class TestPrivacyGuardAndEndToEnd(unittest.TestCase):
    def test_logger_redacts_phones_emails_and_names(self) -> None:
        sample = "Row failed for Ramesh Kumar mobile +91 9876543210 email test.user@example.com"
        redacted = redact_pii(sample, extra_terms=["Ramesh Kumar"])
        self.assertNotIn("9876543210", redacted)
        self.assertNotIn("test.user@example.com", redacted)
        self.assertNotIn("Ramesh Kumar", redacted)
        self.assertIn("[REDACTED_PHONE]", redacted)
        self.assertIn("[REDACTED_EMAIL]", redacted)
        self.assertIn("[REDACTED_NAME]", redacted)

        with tempfile.TemporaryDirectory() as tmp:
            log_file = Path(tmp) / "run.log"
            logger = get_privacy_safe_logger("test.privacy", log_file=log_file, extra_terms=["Ramesh Kumar"])
            logger.info("Issue for %s phone %s", "Ramesh Kumar", "9876543210")
            for h in list(logger.handlers):
                h.flush()
                logger.removeHandler(h)
                h.close()
            content = log_file.read_text(encoding="utf-8")
            self.assertNotIn("Ramesh Kumar", content)
            self.assertNotIn("9876543210", content)

    def test_audit_catches_leaked_pii(self) -> None:
        bad_df = pd.DataFrame([{"farmer_code": "F001", "notes": "Call 9876543210", "ADDRESS": "Street 1"}])
        violations = audit_dataframe_for_pii(bad_df, known_names=["Secret Name"])
        self.assertGreaterEqual(len(violations), 2)

        with tempfile.TemporaryDirectory() as tmp:
            bad_log = Path(tmp) / "bad.log"
            bad_log.write_text("Debug: Secret Name 9876543210\n", encoding="utf-8")
            file_violations = audit_paths_for_pii([bad_log], known_names=["Secret Name"])
            self.assertEqual(len(file_violations), 2)

    def test_end_to_end_pipeline(self) -> None:
        raw = pd.DataFrame(
            [
                {
                    "source_row_id": "M1-0001",
                    "QTY": 50,
                    "UNIT": "bori",
                    "MOISTURE": 9.2,
                    "PARTY_NAME": "Alpha Grower",
                    "MOBILE": "9876543210",
                    "ADDRESS": "Plot 5",
                    "VILLAGE": "Bharatpur",
                },
                {
                    "source_row_id": "M1-0002",
                    "QTY": 200,
                    "UNIT": "kg",
                    "MOISTURE": 7.8,
                    "PARTY_NAME": "Beta Grower",
                    "MOBILE": "9123456789",
                    "ADDRESS": "Plot 9",
                    "VILLAGE": "Nadbai",
                },
            ]
        )
        with tempfile.TemporaryDirectory() as tmp:
            res = process_units_and_farmers(raw, log_file=Path(tmp) / "e2e.log")
            clean = res["clean_transactions"]
            self.assertEqual(clean["quantity_qtl"].tolist(), [25.0, 2.0])
            self.assertEqual(clean["adjusted_quantity_qtl"].tolist(), [24.75, 2.0])
            self.assertEqual(set(clean["quantity_unit"]), {"qtl"})
            # Deterministic sorted identity keys: mob:9123456789 -> F001, mob:9876543210 -> F002
            self.assertEqual(clean["farmer_code"].tolist(), ["F002", "F001"])
            self.assertEqual(len(audit_dataframe_for_pii(clean, known_names=["Alpha Grower", "Beta Grower"])), 0)


if __name__ == "__main__":
    unittest.main()
