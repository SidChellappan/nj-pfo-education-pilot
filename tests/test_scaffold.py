"""Starter tests for the scaffolding only; model behavior is not implemented."""
import csv
import unittest
from pathlib import Path
from decimal import Decimal

from nj_pfo_education import schema, ingest, changes, questions

class TestScaffold(unittest.TestCase):
    def test_interfaces_available(self):
        self.assertTrue(hasattr(schema, "BudgetRecord"))
        self.assertTrue(callable(ingest.load_records))
        self.assertTrue(callable(changes.compare))
        self.assertTrue(callable(questions.generate_question))

    def test_reference_fixture(self):
        path = Path(__file__).resolve().parents[1] / "data" / "seed_records.csv"
        with path.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["account_code"], rows[1]["account_code"])
        self.assertEqual(rows[0]["stage"], rows[1]["stage"])
        # Expected result for a future model test; not a computed model output.
        self.assertEqual(Decimal(rows[1]["amount_usd"]) - Decimal(rows[0]["amount_usd"]), Decimal("629513"))

if __name__ == "__main__":
    unittest.main()
