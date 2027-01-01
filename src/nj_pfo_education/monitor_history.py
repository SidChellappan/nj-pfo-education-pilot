"""Build the resident-facing history from the versioned, source-backed reports."""

from dataclasses import replace
from decimal import Decimal, ROUND_HALF_UP
import json

from .changes import DEFAULT_MIN_DOLLARS, DEFAULT_MIN_PERCENT, compare
from .monitor_sources import CATEGORIES, DISTRICT_ID, DISTRICT_NAME, FIRST_YEAR, fiscal_year, source_provenance
from .monitor_store import connect, current_versions, latest_status
from .questions import generate_question
from .schema import BudgetRecord, SourceRef


STAGES = {"original_budget": "Proposed appropriations", "actual": "Actual expenditures"}


def as_record(observation, normalized_label):
    return BudgetRecord(
        district_id=DISTRICT_ID, district_name=DISTRICT_NAME, fiscal_year=observation["year"],
        account_code=observation["account"], category=normalized_label,
        amount_usd=Decimal(observation["amount"]) if observation["amount"] is not None else None,
        stage=observation["stage"],
        source=SourceRef(observation["url"], observation["page"], observation["column"], observation["edition"]),
    )


def pair(prior, current, category_label, context, min_dollars, min_percent):
    if prior is None or current is None or prior["amount"] is None or current["amount"] is None:
        return {"state": "missing", "note": "One or both annual amounts are unavailable."}
    if prior["definition_review"] or current["definition_review"]:
        return {"state": "review", "note": "The account description changed and needs a comparability review."}
    change = compare(as_record(prior, category_label), as_record(current, category_label), min_dollars, min_percent)
    dollar = str(change.delta_usd) if change.delta_usd is not None else None
    if change.status == "zero_baseline":
        return {"state": "review", "note": "The earlier amount is zero, so percentage change is undefined.", "delta": dollar}
    if change.status != "comparable" or change.current.amount_usd < 0:
        note = ("A negative amount needs review before screening." if
                change.prior.amount_usd < 0 or change.current.amount_usd < 0
                else change.flag_reason or "The fiscal records need a comparability review.")
        return {"state": "review", "note": note, "delta": dollar}

    percent = change.percent_change
    direction = "increase" if change.delta_usd > 0 else "decrease" if change.delta_usd < 0 else "flat"
    # Apply both cutoffs to absolute magnitudes. Zero, negative and review cases never enter the flag feed.
    flagged = direction != "flat" and abs(change.delta_usd) >= min_dollars and abs(percent) >= min_percent
    question = None
    if flagged:
        question = generate_question(replace(change, flagged=True)).question
    return {
        "state": "comparable", "direction": direction, "delta": dollar,
        "percent": str(percent.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
        "percent_unrounded": str(percent),
        "flagged": flagged,
        "question": question,
        "evidence_status": "District context available" if context else "Budget figures verified",
        "context": context,
        "effect_status": "The effect on students and families is unknown from these records.",
    }


def gap_reason(observation, year, available_years, stage):
    if observation and observation["definition_review"]:
        return "Source description requires a comparability review."
    if observation:
        return "Source cell is blank or a dash." if observation["amount"] is None else None
    if stage == "actual" and available_years and year > max(available_years):
        return "Actual expenditure column has yet to be verified in a published edition."
    if year not in available_years:
        return "No verified NJDOE Advertised Appropriations column for this year."
    return "Account row unavailable in the verified edition."


def build_history(database, annotations=(), min_dollars=DEFAULT_MIN_DOLLARS, min_percent=DEFAULT_MIN_PERCENT):
    if any(not number.is_finite() or number <= 0 for number in (min_dollars, min_percent)):
        raise ValueError("Screening thresholds must be finite positive numbers.")
    with connect(database) as db:
        db.execute("BEGIN")
        reports = current_versions(db)
        update = latest_status(db)
        edition_history = [{**dict(row), **source_provenance(row["url"])} for row in db.execute("""
            SELECT start_year, version, url, sha256, retrieved_at
            FROM report_versions ORDER BY start_year, version
        """)]

    observed = {}
    editions = []
    for report in reports:
        meta = json.loads(report["metadata"])
        edition = fiscal_year(report["start_year"])
        source = {
            "edition": edition, "sha256": report["sha256"], "version": report["version"],
            "retrieved_at": report["retrieved_at"], "generated": meta["generated"],
            **source_provenance(report["url"]),
        }
        editions.append({**source, "url": report["url"], "warnings": meta["warnings"]})
        for row in meta["rows"]:
            url = f'{report["url"]}#page={row["page"]}'
            key = (row["stage"], row["category"], row["year"])
            if key in observed:
                raise ValueError(f"Multiple active observations for {key}.")
            observed[key] = {**row, **source, "url": url}

    last_report_year = max((report["start_year"] for report in reports), default=FIRST_YEAR)
    years = [fiscal_year(year) for year in range(FIRST_YEAR, last_report_year + 1)]
    available = {
        stage: {year for (row_stage, _, year), row in observed.items()
                if row_stage == stage and row["amount"] is not None}
        for stage in STAGES
    }
    latest = {stage: max(values, default=None) for stage, values in available.items()}
    context_index = {}
    for item in annotations:
        key = (item["stage"], item["category"], item["year"])
        context_index.setdefault(key, []).append(item)

    coverage = []
    comparisons = []
    for stage in STAGES:
        for category in CATEGORIES:
            previous = None
            prior_flags = {"increase": 0, "decrease": 0}
            for index, year in enumerate(years):
                key = (stage, category.key, year)
                current = observed.get(key)
                reason = gap_reason(current, year, available[stage], stage)
                state = ("review" if current and current["definition_review"]
                         else "missing" if reason else "verified")
                coverage.append({
                    "year": year, "stage": stage, "category": category.key,
                    "state": state, "reason": reason, "observation": current,
                })
                if index:
                    change = pair(previous, current, category.label, context_index.get(key, []), min_dollars, min_percent)
                    direction = change.get("direction")
                    if change.get("flagged"):
                        prior_flags[direction] += 1
                    comparisons.append({
                        **change, "key": f"{stage}/{category.key}/{year}", "stage": stage,
                        "category": category.key, "year": year, "prior_year": years[index - 1],
                        "prior": previous, "current": current,
                        "flags_through_year": dict(prior_flags),
                    })
                previous = current
    return {
        "district": DISTRICT_NAME, "district_id": DISTRICT_ID, "stages": STAGES,
        "years": years, "latest": latest, "update": update, "reports": editions,
        "report_versions": edition_history,
        "categories": [
            {"key": item.key, "label": item.label, "account": item.account, "relevance": item.relevance}
            for item in CATEGORIES
        ],
        "config": {"min_dollars": str(min_dollars), "min_percent": str(min_percent)},
        "coverage": coverage, "comparisons": comparisons,
        "revised_observations": [row for (stage, _, _), row in observed.items() if stage == "revised_budget"],
    }
