import unittest
from decimal import Decimal
from pathlib import Path

from nj_pfo_education.changes import compare
from nj_pfo_education.ingest import load_records
from nj_pfo_education.questions import generate_question
from nj_pfo_education.schema import BudgetRecord, BudgetStage, SourceRef


def _make_record(
    fiscal_year: str = "2025-26",
    amount: str | None = "1000000",
    account_code: str = "11-000-270-XXX",
    category: str = "Student Transportation Services",
    stage: BudgetStage = "original_budget",
    url: str = "https://nj.gov",
    page: int = 5,
    column: str = "Proposed",
) -> BudgetRecord:
    return BudgetRecord(
        district_id="4255",
        district_name="Princeton Public Schools",
        fiscal_year=fiscal_year,
        account_code=account_code,
        category=category,
        amount_usd=Decimal(amount) if amount is not None else None,
        stage=stage,
        source=SourceRef(
            url=url,
            page=page,
            column=column,
            document_year=fiscal_year,
        ),
    )


class TestQuestions(unittest.TestCase):
    def test_seed_transportation_checkpoint(self) -> None:
        seed_path = Path(__file__).resolve().parents[1] / "data" / "seed_records.csv"
        records = load_records(seed_path)
        change = compare(records[0], records[1])
        rq = generate_question(change)

        # Observed figures and years come directly from inputs
        self.assertIn("$629,513", rq.observed_change)
        self.assertIn("9.88%", rq.observed_change)
        self.assertIn("2025-26", rq.observed_change)
        self.assertIn("2026-27", rq.observed_change)

        # Neutral, investigative transportation question (not an assertion)
        self.assertTrue(rq.question.endswith("?"))
        self.assertIn("contracted route rates", rq.question)
        self.assertIn("Student Transportation Services", rq.question)

        # Unknown status and both clickable SourceRef citations preserved
        self.assertEqual(rq.explanation_status, "unknown")
        self.assertEqual(len(rq.evidence), 2)
        self.assertEqual(rq.evidence[0], records[0].source)
        self.assertEqual(rq.evidence[1], records[1].source)
        self.assertTrue(rq.evidence[0].url.startswith("https://"))
        self.assertTrue(rq.evidence[1].url.startswith("https://"))

    def test_instruction_and_tuition_templates(self) -> None:
        instr_change = compare(
            _make_record("2025-26", "29701658", "11-1XX-100-XXX", "Regular Programs-Instruction"),
            _make_record("2026-27", "29549428", "11-1XX-100-XXX", "Regular Programs-Instruction"),
        )
        instr_q = generate_question(instr_change)
        self.assertIn("staffing FTE", instr_q.question)
        self.assertIn("enrollment", instr_q.question)
        self.assertEqual(instr_q.explanation_status, "unknown")

        tuition_change = compare(
            _make_record("2025-26", "3802500", "11-000-100-XXX", "Undistributed Expenditures-Instruction (Tuition)"),
            _make_record("2026-27", "3914966", "11-000-100-XXX", "Undistributed Expenditures-Instruction (Tuition)"),
        )
        tuition_q = generate_question(tuition_change)
        self.assertIn("placements", tuition_q.question)
        self.assertIn("tuition rates", tuition_q.question)
        self.assertEqual(tuition_q.explanation_status, "unknown")

    def test_missing_or_incomparable_returns_unavailable(self) -> None:
        missing_change = compare(
            _make_record("2025-26", None),
            _make_record("2026-27", "7003823"),
        )
        rq = generate_question(missing_change)
        self.assertIn("Unavailable comparison", rq.observed_change)
        self.assertIn("unavailable", rq.question)
        self.assertEqual(rq.explanation_status, "unknown")
        self.assertEqual(len(rq.evidence), 2)


if __name__ == "__main__":
    unittest.main()
