"""Unit tests for HarvestIQ dashboard business rules and synthetic data layer.

Compatible with both `python -m unittest` and `pytest`.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from dashboard.data_loader import load_raw_data
from dashboard.metrics import (
    compute_kpis,
    enrich_purchases,
    normalize_price_to_42_oil,
    summarize_by_channel,
    summarize_msp_impact,
    summarize_oil_bands,
)
from dashboard.mock_data import generate_mock_dataset


class TestOilNormalization(unittest.TestCase):
    def test_exact_42_percent(self) -> None:
        raw = pd.Series([6000.0])
        oil = pd.Series([42.0])
        res = normalize_price_to_42_oil(raw, oil)
        self.assertAlmostEqual(res.iloc[0], 6000.0, places=4)

    def test_full_percent_above_42(self) -> None:
        # 43.0% -> +1 full % -> divide by 1.02
        # 43.9% -> +1 full % (truncated toward zero) -> divide by 1.02
        raw = pd.Series([6120.0, 6120.0])
        oil = pd.Series([43.0, 43.9])
        res = normalize_price_to_42_oil(raw, oil)
        self.assertAlmostEqual(res.iloc[0], 6000.0, places=4)
        self.assertAlmostEqual(res.iloc[1], 6000.0, places=4)

    def test_full_percent_below_42(self) -> None:
        # 41.0% -> -1 full % -> divide by 0.98
        # 41.5% -> 0 full % (truncated toward zero) -> divide by 1.00
        raw = pd.Series([5880.0, 6000.0])
        oil = pd.Series([41.0, 41.5])
        res = normalize_price_to_42_oil(raw, oil)
        self.assertAlmostEqual(res.iloc[0], 6000.0, places=4)
        self.assertAlmostEqual(res.iloc[1], 6000.0, places=4)

    def test_invalid_or_missing_values_return_nan(self) -> None:
        raw = pd.Series([6000.0, np.nan, -100.0, 6000.0])
        oil = pd.Series([np.nan, 42.0, 42.0, 0.0])
        res = normalize_price_to_42_oil(raw, oil)
        self.assertTrue(res.isna().all())


class TestMockDatasetAndSummaries(unittest.TestCase):
    def setUp(self) -> None:
        self.purchases, self.market, self.dq, self.gaps = generate_mock_dataset(seed=42)
        self.enriched = enrich_purchases(self.purchases, self.market)

    def test_mock_dataset_covers_12_months(self) -> None:
        self.assertEqual(len(self.dq), 12)
        self.assertTrue(self.dq["reconciled"].all())
        self.assertGreater(len(self.purchases), 500)
        self.assertFalse(self.market.empty)
        self.assertFalse(self.gaps.empty)

    def test_mock_dataset_has_no_pii_columns(self) -> None:
        pii_keywords = ("phone", "mobile", "contact", "email", "aadhaar")
        for col in self.purchases.columns:
            self.assertNotIn("farmer", col.lower())
            for kw in pii_keywords:
                self.assertNotIn(kw, col.lower())
        # Verify seller_code format is strictly anonymized
        self.assertTrue(self.purchases["seller_code"].str.startswith("SUP-").all())

    def test_kpis_and_summaries_non_empty(self) -> None:
        kpis = compute_kpis(self.enriched)
        self.assertEqual(kpis["total_lots"], len(self.enriched))
        self.assertGreater(kpis["total_qty_qtl"], 0)
        self.assertIsNotNone(kpis["avg_42_basis_price"])
        self.assertIsNotNone(kpis["msp_volume_change_pct"])

        ch = summarize_by_channel(self.enriched)
        self.assertEqual(set(ch["Channel"]), {"Gate", "Mandi"})

        msp = summarize_msp_impact(self.enriched)
        self.assertEqual(len(msp), 12)

        bands = summarize_oil_bands(self.enriched)
        self.assertEqual(len(bands), 6)

    def test_empty_dataframe_safety(self) -> None:
        empty = self.enriched.iloc[0:0].copy()
        kpis = compute_kpis(empty)
        self.assertEqual(kpis["total_lots"], 0)
        self.assertEqual(kpis["total_qty_qtl"], 0.0)
        self.assertIsNone(kpis["avg_42_basis_price"])
        self.assertTrue(summarize_by_channel(empty).empty)
        self.assertTrue(summarize_msp_impact(empty).empty)
        self.assertTrue(summarize_oil_bands(empty).empty)

    def test_loader_falls_back_to_mock_when_db_missing(self) -> None:
        bundle = load_raw_data(db_path=_REPO_ROOT / "data" / "nonexistent.duckdb")
        self.assertEqual(bundle["meta"]["source"], "mock")
        self.assertGreater(len(bundle["purchases"]), 0)


if __name__ == "__main__":
    unittest.main()
