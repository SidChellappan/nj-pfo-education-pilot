import unittest
from decimal import Decimal
from pathlib import Path

from nj_pfo_education.changes import compare
from nj_pfo_education.ingest import load_records
from nj_pfo_education.schema import BudgetRecord, BudgetStage, SourceRef


def _make_record(
    fiscal_year: str = "2025-26",
    amount: str | None = "1000000",
    district_id: str = "4255",
    account_code: str = "11-000-270-XXX",
    category: str = "Student Transportation Services",
    stage: BudgetStage = "original_budget",
) -> BudgetRecord:
    return BudgetRecord(
        district_id=district_id,
        district_name="Princeton Public Schools",
        fiscal_year=fiscal_year,
        account_code=account_code,
        category=category,
        amount_usd=Decimal(amount) if amount is not None else None,
        stage=stage,
        source=SourceRef(
            url="https://nj.gov",
            page=5,
            column="Proposed",
            document_year=fiscal_year,
        ),
    )


class TestChanges(unittest.TestCase):
    def test_seed_transportation_checkpoint(self) -> None:
        seed_path = Path(__file__).resolve().parents[1] / "data" / "seed_records.csv"
        records = load_records(seed_path)
        result = compare(
            records[0],
            records[1],
            min_dollars=Decimal("100000"),
            min_percent=Decimal("5"),
        )
        self.assertEqual(result.status, "comparable")
        self.assertEqual(result.delta_usd, Decimal("629513"))
        self.assertIsNotNone(result.percent_change)
        self.assertAlmostEqual(float(result.percent_change), 9.87578263, places=5)
        self.assertTrue(result.flagged)
        self.assertIn("629,513.00", result.flag_reason or "")

    def test_threshold_boundaries_at_above_below(self) -> None:
        prior = _make_record("2025-26", "2000000")

        # Exactly at thresholds: +$100,000 and +5.0% -> Flagged
        at_thresh = compare(
            prior,
            _make_record("2026-27", "2100000"),
            min_dollars=Decimal("100000"),
            min_percent=Decimal("5"),
        )
        self.assertTrue(at_thresh.flagged)
        self.assertEqual(at_thresh.delta_usd, Decimal("100000"))
        self.assertEqual(at_thresh.percent_change, Decimal("5"))

        # Above dollars ($150k) but below percent (3.75% on $4M base) -> Not flagged
        below_pct = compare(
            _make_record("2025-26", "4000000"),
            _make_record("2026-27", "4150000"),
            min_dollars=Decimal("100000"),
            min_percent=Decimal("5"),
        )
        self.assertFalse(below_pct.flagged)

        # Above percent (10%) but below dollars (+$50,000 on $500k base) -> Not flagged
        below_dollars = compare(
            _make_record("2025-26", "500000"),
            _make_record("2026-27", "550000"),
            min_dollars=Decimal("100000"),
            min_percent=Decimal("5"),
        )
        self.assertFalse(below_dollars.flagged)

        # Negative decrease -> Visible, not flagged
        decrease = compare(
            prior,
            _make_record("2026-27", "1800000"),
            min_dollars=Decimal("100000"),
            min_percent=Decimal("5"),
        )
        self.assertEqual(decrease.status, "comparable")
        self.assertEqual(decrease.delta_usd, Decimal("-200000"))
        self.assertFalse(decrease.flagged)

    def test_zero_baseline_status(self) -> None:
        result = compare(
            _make_record("2025-26", "0"),
            _make_record("2026-27", "150000"),
            min_dollars=Decimal("100000"),
            min_percent=Decimal("5"),
        )
        self.assertEqual(result.status, "zero_baseline")
        self.assertEqual(result.delta_usd, Decimal("150000"))
        self.assertIsNone(result.percent_change)
        self.assertTrue(result.flagged)

    def test_missing_amount_status(self) -> None:
        result = compare(
            _make_record("2025-26", None),
            _make_record("2026-27", "7003823"),
        )
        self.assertEqual(result.status, "missing")
        self.assertIsNone(result.delta_usd)
        self.assertIsNone(result.percent_change)
        self.assertFalse(result.flagged)

    def test_incomparable_cases(self) -> None:
        # Stage mismatch
        stage_diff = compare(
            _make_record("2025-26", "1000000", stage="original_budget"),
            _make_record("2026-27", "1200000", stage="actual"),
        )
        self.assertEqual(stage_diff.status, "incomparable")
        self.assertIsNone(stage_diff.delta_usd)

        # Non-adjacent years
        year_skip = compare(
            _make_record("2024-25", "1000000"),
            _make_record("2026-27", "1200000"),
        )
        self.assertEqual(year_skip.status, "incomparable")

        # Reversed order (newer then older)
        reversed_years = compare(
            _make_record("2026-27", "1200000"),
            _make_record("2025-26", "1000000"),
        )
        self.assertEqual(reversed_years.status, "incomparable")


if __name__ == "__main__":
    unittest.main()
