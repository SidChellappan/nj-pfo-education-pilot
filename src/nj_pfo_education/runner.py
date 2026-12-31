"""End-to-end CLI runner for ingesting, comparing, questioning, and exporting budget data."""
import argparse
import json
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

from .changes import DEFAULT_MIN_DOLLARS, DEFAULT_MIN_PERCENT, compare
from .ingest import load_records
from .questions import generate_question
from .schema import BudgetChange, BudgetRecord, ResidentQuestion, SourceRef


def _fiscal_year_sort_key(fiscal_year: str) -> int:
    """Extract the four-digit starting year from 'YYYY-YY' for chronological sorting."""
    return int(fiscal_year.split("-", 1)[0])


def _format_decimal(value: Decimal | None) -> str | None:
    if value is None:
        return None
    return str(value)


def _format_percent(value: Decimal | None) -> str | None:
    if value is None:
        return None
    return str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _serialize_source_ref(ref: SourceRef) -> dict[str, Any]:
    return {
        "url": ref.url,
        "page": ref.page,
        "column": ref.column,
        "document_year": ref.document_year,
    }


def _serialize_unmatched(record: BudgetRecord, reason: str) -> dict[str, Any]:
    return {
        "district_id": record.district_id,
        "district": record.district_name,
        "account_code": record.account_code,
        "category": record.category,
        "fiscal_year": record.fiscal_year,
        "stage": record.stage,
        "amount_usd": _format_decimal(record.amount_usd),
        "reason": reason,
        "source": record.source.url,
        "source_detail": _serialize_source_ref(record.source),
    }


def _serialize_comparison(
    change: BudgetChange,
    question: ResidentQuestion | None,
) -> dict[str, Any]:
    prior = change.prior
    current = change.current

    return {
        "district_id": current.district_id,
        "district": current.district_name,
        "account_code": current.account_code,
        "category": current.category,
        "prior_year": prior.fiscal_year,
        "current_year": current.fiscal_year,
        "stage": current.stage,
        "status": change.status,
        "prior_amount_usd": _format_decimal(prior.amount_usd),
        "current_amount_usd": _format_decimal(current.amount_usd),
        "delta_usd": _format_decimal(change.delta_usd),
        "percent_change": _format_percent(change.percent_change),
        "flagged": change.flagged,
        "flag_reason": change.flag_reason,
        "observed_change": question.observed_change if question else None,
        "explanation_status": question.explanation_status if question else None,
        "question": question.question if question else None,
        "sources": [prior.source.url, current.source.url],
        "source_details": [
            _serialize_source_ref(prior.source),
            _serialize_source_ref(current.source),
        ],
    }


def run_pipeline(
    records: list[BudgetRecord],
    min_dollars: Decimal = DEFAULT_MIN_DOLLARS,
    min_percent: Decimal = DEFAULT_MIN_PERCENT,
) -> dict[str, Any]:
    """Group records, compare adjacent years, generate questions, and build JSON payload."""
    # Group by (district_id, account_code, category, stage)
    groups: dict[tuple[str, str, str, str], list[BudgetRecord]] = defaultdict(list)
    for rec in records:
        key = (rec.district_id, rec.account_code, rec.category, rec.stage)
        groups[key].append(rec)

    comparisons: list[dict[str, Any]] = []
    unmatched_records: list[dict[str, Any]] = []

    for group_key in sorted(groups.keys()):
        sorted_group = sorted(
            groups[group_key],
            key=lambda r: _fiscal_year_sort_key(r.fiscal_year),
        )

        if len(sorted_group) == 1:
            unmatched_records.append(
                _serialize_unmatched(
                    sorted_group[0],
                    "Only one fiscal year present for this district, account, category, and stage.",
                )
            )
            continue

        for prior, current in zip(sorted_group, sorted_group[1:]):
            change = compare(
                prior=prior,
                current=current,
                min_dollars=min_dollars,
                min_percent=min_percent,
            )

            question: ResidentQuestion | None = None
            has_valid_evidence = (
                change.status in ("comparable", "zero_baseline")
                and bool(prior.source.url)
                and bool(current.source.url)
            )
            if change.flagged and has_valid_evidence:
                question = generate_question(change)

            comparisons.append(_serialize_comparison(change, question))

    flagged_count = sum(1 for item in comparisons if item["flagged"])

    return {
        "config": {
            "min_dollars": str(min_dollars),
            "min_percent": str(min_percent),
        },
        "summary": {
            "total_records": len(records),
            "total_comparisons": len(comparisons),
            "flagged_comparisons": flagged_count,
            "unmatched_records": len(unmatched_records),
        },
        "comparisons": comparisons,
        "unmatched_records": unmatched_records,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the NJ PFO education budget comparison and resident question pipeline."
    )
    parser.add_argument(
        "--input",
        type=Path,
        required=True,
        help="Path to the normalized source-backed CSV file.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="Path where the output JSON file will be written.",
    )
    parser.add_argument(
        "--min-dollars",
        type=Decimal,
        default=DEFAULT_MIN_DOLLARS,
        help=f"Minimum dollar increase required to flag a change (default: {DEFAULT_MIN_DOLLARS}).",
    )
    parser.add_argument(
        "--min-percent",
        type=Decimal,
        default=DEFAULT_MIN_PERCENT,
        help=f"Minimum percentage increase required to flag a change (default: {DEFAULT_MIN_PERCENT}).",
    )

    args = parser.parse_args(argv)

    records = load_records(args.input)
    payload = run_pipeline(
        records=records,
        min_dollars=args.min_dollars,
        min_percent=args.min_percent,
    )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
