from decimal import Decimal
from pathlib import Path
import pytest

from nj_pfo_education.ingest import load_records, validate_records
from nj_pfo_education.schema import BudgetRecord, SourceRef

HEADER = (
    "district_id,district_name,fiscal_year,account_code,category,amount_usd,"
    "stage,source_url,source_page,source_column,document_year\n"
)


def _write_csv(tmp_path: Path, body: str) -> Path:
    csv_file = tmp_path / "records.csv"
    csv_file.write_text(HEADER + body, encoding="utf-8")
    return csv_file


def test_load_valid_records(tmp_path: Path) -> None:
    path = _write_csv(
        tmp_path,
        "4255,Princeton Public Schools,2025-26,11-000-270-XXX,Student Transportation Services,6374310,original_budget,https://nj.gov"
        "4255,Princeton Public Schools,2026-27,11-1XX-100-XXX,Regular Programs-Instruction,29549428,original_budget,https://nj.gov",
    )
    records = load_records(path)
    assert len(records) == 2
    assert records[0].amount_usd == Decimal("6374310")
    assert isinstance(records[0].amount_usd, Decimal)
    assert records[0].source.page == 5


def test_blank_amount_maps_to_none_and_zero_maps_to_decimal_zero(tmp_path: Path) -> None:
    path = _write_csv(
        tmp_path,
        "4255,Princeton Public Schools,2025-26,11-000-217-XXX,Extraordinary Services,,original_budget,https://nj.gov"
        "4255,Princeton Public Schools,2026-27,11-000-217-XXX,Extraordinary Services,0,original_budget,https://nj.gov",
    )
    records = load_records(path)
    assert records[0].amount_usd is None
    assert records[1].amount_usd == Decimal("0")
    assert records[1].amount_usd is not None


def test_duplicate_key_raises_error(tmp_path: Path) -> None:
    row = "4255,Princeton Public Schools,2025-26,11-000-270-XXX,Student Transportation Services,6374310,original_budget,https://nj.gov"
    path = _write_csv(tmp_path, row + row)
    with pytest.raises(ValueError, match="duplicate key"):
        load_records(path)


@pytest.mark.parametrize("bad_amount", ["$6,374,310", "N/A", "abc", "NaN"])
def test_malformed_currency_raises_error(tmp_path: Path, bad_amount: str) -> None:
    path = _write_csv(
        tmp_path,
        f"4255,Princeton Public Schools,2025-26,11-000-270-XXX,Student Transportation Services,{bad_amount},original_budget,https://nj.gov",
    )
    with pytest.raises(ValueError, match="amount_usd"):
        load_records(path)


@pytest.mark.parametrize(
    "url,page,col",
    [
        ("", "5", "Proposed"),
        ("not-a-url", "5", "Proposed"),
        ("https://nj.gov", "0", "Proposed"),
        ("https://nj.gov", "5", ""),
    ],
)
def test_missing_or_invalid_provenance_raises_error(
    tmp_path: Path, url: str, page: str, col: str
) -> None:
    path = _write_csv(
        tmp_path,
        f"4255,Princeton Public Schools,2025-26,11-000-270-XXX,Student Transportation Services,6374310,original_budget,{url},{page},{col},2025-26\n",
    )
    with pytest.raises(ValueError):
        load_records(path)


def test_non_sequential_fiscal_year_raises_error(tmp_path: Path) -> None:
    path = _write_csv(
        tmp_path,
        "4255,Princeton Public Schools,2025-28,11-000-270-XXX,Student Transportation Services,6374310,original_budget,https://nj.gov",
    )
    with pytest.raises(ValueError, match="non-sequential fiscal_year"):
        load_records(path)


def test_negative_appropriation_emits_warning_for_review() -> None:
    rec = BudgetRecord(
        district_id="4255",
        district_name="Princeton Public Schools",
        fiscal_year="2025-26",
        account_code="11-000-270-XXX",
        category="Student Transportation Services",
        amount_usd=Decimal("-500"),
        stage="revised_budget",
        source=SourceRef(
            url="https://nj.gov",
            page=5,
            column="Revised",
            document_year="2025-26",
        ),
    )
    with pytest.warns(UserWarning, match="negative appropriation"):
        validate_records([rec])
