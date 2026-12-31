import unittest
from decimal import Decimal
from pathlib import Path

from nj_pfo_education.changes import compare
from nj_pfo_education.ingest import load_records
from nj_pfo_education.schema import BudgetRecord, BudgetStage, SourceRef

URL_25 = (
    "https://nj.gov"
    "reports/21/UFB26_4255.pdf#page=5"
)
URL_26 = (
    "https://nj.gov"
    "reports/21/UFB27_4255.pdf#page=4"
)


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
            url=URL_25 if fiscal_year == "2025-26" else URL_26,
            page=5 if fiscal_year == "2025-26" else 4,
            column="Proposed",
            document_year=fiscal_year,
        ),
    )


class TestChanges(unittest.TestCase):
    def test_transportation_fixture(self) -> None:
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

    def test_non_seed_category_employee_benefits(self) -> None:
        # Verified from UFB26_4255.pdf p.5 (20,684,860) and UFB27_4255.pdf p.4 (22,984,358)
        prior = _make_record(
            fiscal_year="2025-26",
            amount="20684860",
            account_code="11-XXX-XXX-2XX",
            category="Personal Services-Employee Benefits",
        )
        current = _make_record(
            fiscal_year="2026-27",
            amount="22984358",
            account_code="11-XXX-XXX-2XX",
            category="Personal Services-Employee Benefits",
        )
        result = compare(
            prior,
            current,
            min_dollars=Decimal("100000"),
            min_percent=Decimal("5"),
        )
        self.assertEqual(result.status, "comparable")
        self.assertEqual(result.delta_usd, Decimal("2299498"))
        self.assertIsNotNone(result.percent_change)
        self.assertAlmostEqual(float(result.percent_change), 11.11681684, places=5)
        self.assertTrue(result.flagged)

    def test_same_amount_zero_change_no_positive_flag(self) -> None:
        result = compare(
            _make_record("2025-26", "500000"),
            _make_record("2026-27", "500000"),
            min_dollars=Decimal("0"),
            min_percent=Decimal("0"),
        )
        self.assertEqual(result.status, "comparable")
        self.assertEqual(result.delta_usd, Decimal("0"))
        self.assertEqual(result.percent_change, Decimal("0"))
        self.assertFalse(result.flagged)

    def test_decrease_negative_dollar_and_percent_retained(self) -> None:
        # Regular Programs-Instruction: 29,701,658 -> 29,549,428 (-152,230; -0.5125...)
        result = compare(
            _make_record("2025-26", "29701658", "4255", "11-1XX-100-XXX", "Regular Programs-Instruction"),
            _make_record("2026-27", "29549428", "4255", "11-1XX-100-XXX", "Regular Programs-Instruction"),
            min_dollars=Decimal("100000"),
            min_percent=Decimal("5"),
        )
        self.assertEqual(result.status, "comparable")
        self.assertEqual(result.delta_usd, Decimal("-152230"))
        self.assertIsNotNone(result.percent_change)
        self.assertLess(result.percent_change, Decimal("0"))
        self.assertAlmostEqual(float(result.percent_change), -0.51253031, places=5)
        self.assertFalse(result.flagged)

    def test_100_to_110(self) -> None:
        result = compare(
            _make_record("2025-26", "100"),
            _make_record("2026-27", "110"),
            min_dollars=Decimal("10"),
            min_percent=Decimal("10"),
        )
        self.assertEqual(result.status, "comparable")
        self.assertEqual(result.delta_usd, Decimal("10"))
        self.assertEqual(result.percent_change, Decimal("10"))
        self.assertTrue(result.flagged)

    def test_100_to_0(self) -> None:
        result = compare(
            _make_record("2025-26", "100"),
            _make_record("2026-27", "0"),
            min_dollars=Decimal("10"),
            min_percent=Decimal("10"),
        )
        self.assertEqual(result.status, "comparable")
        self.assertEqual(result.delta_usd, Decimal("-100"))
        self.assertEqual(result.percent_change, Decimal("-100"))
        self.assertFalse(result.flagged)

    def test_0_to_100_zero_baseline(self) -> None:
        result = compare(
            _make_record("2025-26", "0"),
            _make_record("2026-27", "100"),
            min_dollars=Decimal("100"),
            min_percent=Decimal("5"),
        )
        self.assertEqual(result.status, "zero_baseline")
        self.assertEqual(result.delta_usd, Decimal("100"))
        self.assertIsNone(result.percent_change)
        self.assertTrue(result.flagged)

    def test_missing_prior_amount(self) -> None:
        result = compare(
            _make_record("2025-26", None),
            _make_record("2026-27", "7003823"),
        )
        self.assertEqual(result.status, "missing")
        self.assertIsNone(result.delta_usd)
        self.assertIsNone(result.percent_change)
        self.assertFalse(result.flagged)

    def test_different_districts_accounts_stages_incomparable(self) -> None:
        base = _make_record("2025-26", "1000000")

        diff_district = compare(base, _make_record("2026-27", "1200000", district_id="9999"))
        self.assertEqual(diff_district.status, "incomparable")
        self.assertIsNone(diff_district.delta_usd)

        diff_account = compare(base, _make_record("2026-27", "1200000", account_code="11-1XX-100-XXX"))
        self.assertEqual(diff_account.status, "incomparable")
        self.assertIsNone(diff_account.delta_usd)

        diff_stage = compare(base, _make_record("2026-27", "1200000", stage="actual"))
        self.assertEqual(diff_stage.status, "incomparable")
        self.assertIsNone(diff_stage.delta_usd)

    def test_non_adjacent_or_reversed_years_incomparable(self) -> None:
        skipped = compare(
            _make_record("2024-25", "1000000"),
            _make_record("2026-27", "1200000"),
        )
        self.assertEqual(skipped.status, "incomparable")
        self.assertIsNone(skipped.delta_usd)

        reversed_order = compare(
            _make_record("2026-27", "1200000"),
            _make_record("2025-26", "1000000"),
        )
        self.assertEqual(reversed_order.status, "incomparable")
        self.assertIsNone(reversed_order.delta_usd)

    def test_threshold_boundaries_inclusive_exclusive(self) -> None:
        # Policy: both delta_usd >= min_dollars AND percent_change >= min_percent (inclusive)
        prior = _make_record("2025-26", "2000000")

        # Exactly at both thresholds (+$100,000 and +5.00%) -> inclusive True
        exact = compare(
            prior,
            _make_record("2026-27", "2100000"),
            min_dollars=Decimal("100000"),
            min_percent=Decimal("5"),
        )
        self.assertTrue(exact.flagged)

        # 1 dollar below dollar threshold (+$99,999, 4.99995%) -> False
        just_below_dollars = compare(
            prior,
            _make_record("2026-27", "2099999"),
            min_dollars=Decimal("100000"),
            min_percent=Decimal("5"),
        )
        self.assertFalse(just_below_dollars.flagged)

        # Above dollar threshold (+$150,000) but below percent threshold (3.75% on $4M) -> False
        just_below_percent = compare(
            _make_record("2025-26", "4000000"),
            _make_record("2026-27", "4150000"),
            min_dollars=Decimal("100000"),
            min_percent=Decimal("5"),
        )
        self.assertFalse(just_below_percent.flagged)


if __name__ == "__main__":
    unittest.main()
