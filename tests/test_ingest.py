import csv
import io
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from nj_pfo_education.ingest import load_records, validate_records
from nj_pfo_education.schema import BudgetRecord, SourceRef

COLUMNS = [
    "district_id",
    "district_name",
    "fiscal_year",
    "account_code",
    "category",
    "amount_usd",
    "stage",
    "source_url",
    "source_page",
    "source_column",
    "document_year",
]

URL_25 = "https://nj.gov"
URL_26 = "https://nj.gov"


class TestIngest(unittest.TestCase):
    def _load_rows(self, rows: list[list[str]]) -> list[BudgetRecord]:
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow(COLUMNS)
        writer.writerows(rows)

        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "records.csv"
            path.write_text(buf.getvalue(), encoding="utf-8")
            return load_records(path)

    def test_load_seed_fixture(self) -> None:
        seed_path = Path(__file__).resolve().parents[1] / "data" / "seed_records.csv"
        records = load_records(seed_path)
        self.assertEqual(len(records), 2)
        self.assertEqual(records[0].amount_usd, Decimal("6374310"))
        self.assertEqual(records[1].amount_usd, Decimal("7003823"))
        self.assertEqual(records[0].source.page, 5)

    def test_blank_amount_vs_zero(self) -> None:
        rows = [
            ["4255", "Princeton Public Schools", "2025-26", "11-000-217-XXX", "Extraordinary Services", "", "original_budget", URL_25, "5", "Proposed", "2025-26"],
            ["4255", "Princeton Public Schools", "2026-27", "11-000-217-XXX", "Extraordinary Services", "0", "original_budget", URL_26, "4", "Proposed", "2026-27"],
        ]
        records = self._load_rows(rows)
        self.assertIsNone(records[0].amount_usd)
        self.assertEqual(records[1].amount_usd, Decimal("0"))
        self.assertIsNotNone(records[1].amount_usd)

    def test_duplicate_key_rejected(self) -> None:
        row = ["4255", "Princeton Public Schools", "2025-26", "11-000-270-XXX", "Student Transportation Services", "6374310", "original_budget", URL_25, "5", "Proposed", "2025-26"]
        with self.assertRaisesRegex(ValueError, "duplicate key"):
            self._load_rows([row, row])

    def test_malformed_currency_rejected(self) -> None:
        for bad_amount in ("$6,374,310", "N/A", "abc", "NaN"):
            with self.subTest(bad_amount=bad_amount):
                row = ["4255", "Princeton Public Schools", "2025-26", "11-000-270-XXX", "Student Transportation Services", bad_amount, "original_budget", URL_25, "5", "Proposed", "2025-26"]
                with self.assertRaisesRegex(ValueError, "amount_usd"):
                    self._load_rows([row])

    def test_missing_or_invalid_provenance_rejected(self) -> None:
        cases = [
            ("", "5", "Proposed"),
            ("not-a-url", "5", "Proposed"),
            (URL_25, "0", "Proposed"),
            (URL_25, "5", ""),
        ]
        for url, page, col in cases:
            with self.subTest(url=url, page=page, col=col):
                row = ["4255", "Princeton Public Schools", "2025-26", "11-000-270-XXX", "Student Transportation Services", "6374310", "original_budget", url, page, col, "2025-26"]
                with self.assertRaises(ValueError):
                    self._load_rows([row])

    def test_non_sequential_fiscal_year_rejected(self) -> None:
        row = ["4255", "Princeton Public Schools", "2025-28", "11-000-270-XXX", "Student Transportation Services", "6374310", "original_budget", URL_25, "5", "Proposed", "2025-26"]
        with self.assertRaisesRegex(ValueError, "non-sequential fiscal_year"):
            self._load_rows([row])

    def test_negative_appropriation_flagged_with_warning(self) -> None:
        rec = BudgetRecord(
            district_id="4255",
            district_name="Princeton Public Schools",
            fiscal_year="2025-26",
            account_code="11-000-270-XXX",
            category="Student Transportation Services",
            amount_usd=Decimal("-500"),
            stage="revised_budget",
            source=SourceRef(
                url=URL_25,
                page=5,
                column="Revised",
                document_year="2025-26",
            ),
        )
        with self.assertWarnsRegex(UserWarning, "negative appropriation"):
            validate_records([rec])


if __name__ == "__main__":
    unittest.main()
