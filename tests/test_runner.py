import csv
import json
import tempfile
import unittest
from pathlib import Path

from nj_pfo_education.runner import main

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

URL_25 = (
    "https://www.nj.gov/education/budget/ufb/2526/"
    "reports/21/UFB26_4255.pdf#page=5"
)
URL_26 = (
    "https://nj.gov/education/budget/ufb/2627/"
    "reports/21/UFB27_4255.pdf#page=4"
)


class TestRunner(unittest.TestCase):
    def test_seed_records_cli_checkpoint(self) -> None:
        seed_path = Path(__file__).resolve().parents[1] / "data" / "seed_records.csv"
        with tempfile.TemporaryDirectory() as tmpdir:
            out_path = Path(tmpdir) / "nested" / "results.json"
            exit_code = main(
                [
                    "--input",
                    str(seed_path),
                    "--output",
                    str(out_path),
                    "--min-dollars",
                    "100000",
                    "--min-percent",
                    "5",
                ]
            )
            self.assertEqual(exit_code, 0)
            self.assertTrue(out_path.exists())

            data = json.loads(out_path.read_text(encoding="utf-8"))
            self.assertEqual(data["summary"]["total_records"], 2)
            self.assertEqual(data["summary"]["flagged_comparisons"], 1)
            self.assertEqual(data["summary"]["unmatched_records"], 0)

            comp = data["comparisons"][0]
            self.assertEqual(comp["district"], "Princeton Public Schools")
            self.assertEqual(comp["category"], "Student Transportation Services")
            self.assertEqual(comp["prior_year"], "2025-26")
            self.assertEqual(comp["current_year"], "2026-27")
            self.assertEqual(comp["stage"], "original_budget")
            self.assertEqual(comp["prior_amount_usd"], "6374310")
            self.assertEqual(comp["current_amount_usd"], "7003823")
            self.assertEqual(comp["delta_usd"], "629513")
            self.assertEqual(comp["percent_change"], "9.88")
            self.assertTrue(comp["flagged"])
            self.assertEqual(comp["explanation_status"], "unknown")
            self.assertTrue(comp["question"].endswith("?"))
            self.assertEqual(comp["sources"], [URL_25, URL_26])

    def test_multiple_categories_unmatched_and_custom_thresholds(self) -> None:
        rows = [
            # Transportation: +$629,513 (+9.88%) -> Flagged at $500k / 8%
            ["4255", "Princeton Public Schools", "2025-26", "11-000-270-XXX", "Student Transportation Services", "6374310", "original_budget", URL_25, "5", "Proposed", "2025-26"],
            ["4255", "Princeton Public Schools", "2026-27", "11-000-270-XXX", "Student Transportation Services", "7003823", "original_budget", URL_26, "4", "Proposed", "2026-27"],
            # Special Ed Instruction: +$624,361 (+6.05%) -> NOT flagged when min_percent=8
            ["4255", "Princeton Public Schools", "2025-26", "11-2XX-100-XXX", "Special Education-Instruction", "10316032", "original_budget", URL_25, "5", "Proposed", "2025-26"],
            ["4255", "Princeton Public Schools", "2026-27", "11-2XX-100-XXX", "Special Education-Instruction", "10940393", "original_budget", URL_26, "4", "Proposed", "2026-27"],
            # Non-adjacent gap (2024-25 -> 2026-27) -> Incomparable
            ["4255", "Princeton Public Schools", "2024-25", "11-000-100-XXX", "Undistributed Expenditures-Instruction (Tuition)", "3881718", "original_budget", URL_25, "5", "Actual", "2025-26"],
            ["4255", "Princeton Public Schools", "2026-27", "11-000-100-XXX", "Undistributed Expenditures-Instruction (Tuition)", "3914966", "original_budget", URL_26, "4", "Proposed", "2026-27"],
            # Single-year record -> Unmatched
            ["4255", "Princeton Public Schools", "2025-26", "11-000-217-XXX", "Extraordinary Services", "0", "original_budget", URL_25, "5", "Proposed", "2025-26"],
        ]

        with tempfile.TemporaryDirectory() as tmpdir:
            in_path = Path(tmpdir) / "multi.csv"
            out_path = Path(tmpdir) / "out.json"
            with in_path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(COLUMNS)
                writer.writerows(rows)

            main(
                [
                    "--input",
                    str(in_path),
                    "--output",
                    str(out_path),
                    "--min-dollars",
                    "500000",
                    "--min-percent",
                    "8",
                ]
            )

            data = json.loads(out_path.read_text(encoding="utf-8"))
            self.assertEqual(data["summary"]["total_comparisons"], 3)
            self.assertEqual(data["summary"]["flagged_comparisons"], 1)
            self.assertEqual(data["summary"]["unmatched_records"], 1)

            by_code = {c["account_code"]: c for c in data["comparisons"]}
            self.assertTrue(by_code["11-000-270-XXX"]["flagged"])
            self.assertIsNotNone(by_code["11-000-270-XXX"]["question"])

            # Special Ed is below the 8% threshold -> unflagged, no question generated
            self.assertFalse(by_code["11-2XX-100-XXX"]["flagged"])
            self.assertIsNone(by_code["11-2XX-100-XXX"]["question"])

            # Skipped fiscal year -> incomparable status preserved
            self.assertEqual(by_code["11-000-100-XXX"]["status"], "incomparable")
            self.assertFalse(by_code["11-000-100-XXX"]["flagged"])

            # Single-year record -> explicitly listed in unmatched_records
            self.assertEqual(data["unmatched_records"][0]["account_code"], "11-000-217-XXX")


if __name__ == "__main__":
    unittest.main()
