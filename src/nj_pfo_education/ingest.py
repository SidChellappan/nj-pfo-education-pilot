"""Parse, normalize and validate only public source records.

Validation Policy (Documented Acceptance Rules):
- Required fields: district_id, district_name, fiscal_year, account_code, category,
  stage, and all SourceRef provenance fields must be non-empty.
- Fiscal & document years: Must match 'YYYY-YY' where the second two-digit year
  immediately follows the first (e.g., '2025-26', '1999-00').
- Stages: Must be one of 'original_budget', 'revised_budget', or 'actual'.
- Amounts: Empty string maps to None (missing). Valid numeric strings (including '0')
  parse to finite Decimal values. Negative appropriations are accepted so real
  adjustments/credits are not lost, but emit a UserWarning for manual review.
- Provenance: Requires a positive PDF page (>= 1), non-empty source column, and an
  http(s) URL (official .gov / district archive domains preferred; non-official domains
  emit a UserWarning).
- Uniqueness: Rejects duplicate (district_id, fiscal_year, account_code, stage) keys
  to prevent double counting.
"""
import csv
import re
import warnings
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import get_args
from urllib.parse import urlparse

from .schema import BudgetRecord, BudgetStage, SourceRef

REQUIRED_COLUMNS = (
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
)

NON_EMPTY_FIELDS = (
    "district_id",
    "district_name",
    "fiscal_year",
    "account_code",
    "category",
    "stage",
    "source_url",
    "source_page",
    "source_column",
    "document_year",
)

VALID_STAGES: tuple[str, ...] = get_args(BudgetStage)
FISCAL_YEAR_PATTERN = re.compile(r"^(\d{4})-(\d{2})$")
OFFICIAL_DOMAINS = ("nj.gov", "princetonk12.org")


def _validate_school_year(value: str, field_name: str, idx: int) -> None:
    match = FISCAL_YEAR_PATTERN.match(value)
    if not match:
        raise ValueError(
            f"Record {idx}: invalid {field_name} {value!r} (expected format 'YYYY-YY')."
        )
    start_year = int(match.group(1))
    end_two_digits = int(match.group(2))
    expected_end = (start_year + 1) % 100
    if end_two_digits != expected_end:
        raise ValueError(
            f"Record {idx}: non-sequential {field_name} {value!r} "
            f"(expected '{start_year}-{expected_end:02d}')."
        )


def _parse_amount(raw: str, row_num: int) -> Decimal | None:
    cleaned = raw.strip()
    if cleaned == "":
        return None

    normalized = cleaned.replace(",", "")
    try:
        value = Decimal(normalized)
    except InvalidOperation as exc:
        raise ValueError(f"Row {row_num}: malformed currency amount_usd {raw!r}.") from exc

    if not value.is_finite():
        raise ValueError(f"Row {row_num}: non-finite amount_usd {raw!r}.")

    return value


def _parse_page(raw: str, row_num: int) -> int:
    cleaned = raw.strip()
    try:
        page = int(cleaned)
    except ValueError as exc:
        raise ValueError(f"Row {row_num}: invalid source_page {raw!r}.") from exc

    if page < 1:
        raise ValueError(f"Row {row_num}: source_page must be >= 1, got {page}.")

    return page


def load_records(path: Path | str) -> list[BudgetRecord]:
    """Read the normalized source-backed CSV; reject missing provenance/duplicates."""
    records: list[BudgetRecord] = []

    with open(path, mode="r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)

        if reader.fieldnames is None:
            raise ValueError("CSV file is empty or missing a header row.")

        missing_cols = [col for col in REQUIRED_COLUMNS if col not in reader.fieldnames]
        if missing_cols:
            raise ValueError(f"CSV missing required column(s): {', '.join(missing_cols)}")

        for row_num, row in enumerate(reader, start=2):
            if None in row:
                raise ValueError(f"Row {row_num}: extra columns found beyond header.")

            for field in NON_EMPTY_FIELDS:
                val = row.get(field)
                if val is None or val.strip() == "":
                    raise ValueError(f"Row {row_num}: missing required field '{field}'.")

            raw_amount = row.get("amount_usd")
            if raw_amount is None:
                raise ValueError(f"Row {row_num}: missing 'amount_usd' cell.")

            amount_usd = _parse_amount(raw_amount, row_num)
            source_page = _parse_page(row["source_page"], row_num)

            source = SourceRef(
                url=row["source_url"].strip(),
                page=source_page,
                column=row["source_column"].strip(),
                document_year=row["document_year"].strip(),
            )

            records.append(
                BudgetRecord(
                    district_id=row["district_id"].strip(),
                    district_name=row["district_name"].strip(),
                    fiscal_year=row["fiscal_year"].strip(),
                    account_code=row["account_code"].strip(),
                    category=row["category"].strip(),
                    amount_usd=amount_usd,
                    stage=row["stage"].strip(),  # type: ignore[arg-type]
                    source=source,
                )
            )

    validate_records(records)
    return records


def validate_records(records: list[BudgetRecord]) -> None:
    """Check unique keys, stage, fiscal year, amount and provenance."""
    seen_keys: set[tuple[str, str, str, str]] = set()

    for idx, rec in enumerate(records, start=1):
        # 1. Required non-empty identifiers and labels
        if not rec.district_id.strip() or not rec.district_name.strip():
            raise ValueError(f"Record {idx}: missing district_id or district_name.")
        if not rec.account_code.strip() or not rec.category.strip():
            raise ValueError(f"Record {idx}: missing account_code or category.")

        # 2. Fiscal year and document year format + consecutive sequence
        _validate_school_year(rec.fiscal_year, "fiscal_year", idx)
        _validate_school_year(rec.source.document_year, "document_year", idx)

        # 3. Stage validity
        if rec.stage not in VALID_STAGES:
            raise ValueError(
                f"Record {idx}: invalid stage {rec.stage!r}; expected one of {VALID_STAGES}."
            )

        # 4. Amount validation (None allowed; negative values flagged for review)
        if rec.amount_usd is not None:
            if not isinstance(rec.amount_usd, Decimal) or not rec.amount_usd.is_finite():
                raise ValueError(f"Record {idx}: amount_usd must be a finite Decimal or None.")
            if rec.amount_usd < Decimal("0"):
                warnings.warn(
                    f"Record {idx}: negative appropriation {rec.amount_usd} for "
                    f"{rec.account_code} ({rec.fiscal_year}) flagged for review.",
                    UserWarning,
                    stacklevel=2,
                )

        # 5. Provenance validation
        parsed_url = urlparse(rec.source.url.strip())
        if parsed_url.scheme not in ("http", "https") or not parsed_url.netloc:
            raise ValueError(
                f"Record {idx}: source.url must be a valid http(s) URL, got {rec.source.url!r}."
            )
        host = parsed_url.netloc.lower()
        if not any(host == d or host.endswith(f".{d}") for d in OFFICIAL_DOMAINS):
            warnings.warn(
                f"Record {idx}: non-official source domain {host!r}; prefer official NJDOE/district URLs.",
                UserWarning,
                stacklevel=2,
            )

        if rec.source.page < 1:
            raise ValueError(f"Record {idx}: source.page must be >= 1, got {rec.source.page}.")
        if not rec.source.column.strip():
            raise ValueError(f"Record {idx}: missing source.column.")

        # 6. Unique key check: (district_id, fiscal_year, account_code, stage)
        unique_key = (rec.district_id, rec.fiscal_year, rec.account_code, rec.stage)
        if unique_key in seen_keys:
            raise ValueError(
                f"Record {idx}: duplicate key {unique_key} detected (possible double counting)."
            )
        seen_keys.add(unique_key)
