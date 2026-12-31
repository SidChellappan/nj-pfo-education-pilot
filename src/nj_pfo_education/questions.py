"""Generate neutral, source-cited resident questions from BudgetChange records.

Question Generation Policy:
- Non-meaningful comparisons (status 'missing' or 'incomparable', or missing amounts)
  return a transparent unavailable result without fabricating explanations.
- Category-specific templates inject exact observed figures, category names, and
  fiscal years from the input records without hard-coding district-specific claims.
- Questions frame potential drivers (routes/contracts, staffing/enrollment,
  placements/rates, or benefit rates) as neutral items for Board of Education
  inquiry—never assertions of waste or confirmed causes.
- Always cites both prior.source and current.source and sets
  explanation_status = "unknown" unless verified documentary evidence is attached.
"""
from decimal import Decimal

from .schema import BudgetChange, ResidentQuestion


def _format_observed_change(change: BudgetChange) -> str:
    """Format the observed dollar and percentage change for display."""
    prior = change.prior
    current = change.current

    if (
        change.status in ("missing", "incomparable")
        or prior.amount_usd is None
        or current.amount_usd is None
        or change.delta_usd is None
    ):
        reason = change.flag_reason or f"Comparison status is '{change.status}'."
        return (
            f"Unavailable comparison for {current.category} ({current.account_code}) "
            f"from {prior.fiscal_year} to {current.fiscal_year}: {reason}"
        )

    direction = "increased" if change.delta_usd >= Decimal("0") else "decreased"
    abs_delta = abs(change.delta_usd)

    if change.percent_change is not None:
        abs_pct = abs(change.percent_change)
        pct_text = f" ({abs_pct:.2f}%)"
    else:
        pct_text = " (percentage undefined due to zero baseline)"

    return (
        f"{current.category} ({current.account_code}, {current.stage}) {direction} by "
        f"${abs_delta:,.0f}{pct_text}, from ${prior.amount_usd:,.0f} in {prior.fiscal_year} "
        f"to ${current.amount_usd:,.0f} in {current.fiscal_year}."
    )


def _select_category_question(change: BudgetChange) -> str:
    """Select a neutral, category-specific Board of Education question template."""
    prior = change.prior
    current = change.current
    code = current.account_code.upper()
    cat_lower = current.category.lower()

    direction_noun = (
        "increase"
        if (change.delta_usd is not None and change.delta_usd >= Decimal("0"))
        else "change"
    )
    delta_str = f"${abs(change.delta_usd):,.0f}" if change.delta_usd is not None else "the observed amount"
    pct_str = f" ({abs(change.percent_change):.2f}%)" if change.percent_change is not None else ""

    # 1. Transportation (11-000-270-XXX or 'transportation')
    if code.startswith("11-000-270") or "transportation" in cat_lower:
        return (
            f"What portion of the {delta_str}{pct_str} {direction_noun} in {current.category} "
            f"({current.account_code}) between {prior.fiscal_year} and {current.fiscal_year} is "
            f"attributable to contracted route rates, new or modified bus routes, or changes in "
            f"eligible student ridership?"
        )

    # 2. Tuition (11-000-100-XXX or 'tuition') — strictly avoids referring to individual students
    if code.startswith("11-000-100") or "tuition" in cat_lower:
        return (
            f"How much of the {delta_str}{pct_str} {direction_noun} in {current.category} "
            f"({current.account_code}) from {prior.fiscal_year} to {current.fiscal_year} reflects "
            f"changes in receiving-school tuition rates versus total out-of-district placements?"
        )

    # 3. Instructional spending (11-1XX-100, 11-2XX-100, 11-230, 11-240, or 'instruction')
    if (
        code.startswith(("11-1", "11-2"))
        or "instruction" in cat_lower
        or "bilingual" in cat_lower
        or "basic skills" in cat_lower
    ):
        return (
            f"What share of the {delta_str}{pct_str} {direction_noun} in {current.category} "
            f"({current.account_code}) from {prior.fiscal_year} to {current.fiscal_year} is driven "
            f"by contractual salary guide movement, staffing FTE adjustments, enrollment shifts, "
            f"or program changes?"
        )

    # 4. Employee Benefits (11-XXX-XXX-2XX or 'benefit')
    if code.endswith("-2XX") or "benefit" in cat_lower:
        return (
            f"How much of the {delta_str}{pct_str} {direction_noun} in {current.category} "
            f"({current.account_code}) between {prior.fiscal_year} and {current.fiscal_year} is "
            f"attributable to health benefit premium renewals, pension/FICA obligations, or changes "
            f"in covered staff headcount?"
        )

    # 5. General fallback template for any other line item
    return (
        f"What operational, contractual, or enrollment factors account for the {delta_str}{pct_str} "
        f"{direction_noun} in {current.category} ({current.account_code}) between "
        f"{prior.fiscal_year} and {current.fiscal_year}?"
    )


def generate_question(change: BudgetChange) -> ResidentQuestion:
    """Build a ResidentQuestion contract from a BudgetChange."""
    evidence = (change.prior.source, change.current.source)
    observed = _format_observed_change(change)

    if (
        change.status in ("missing", "incomparable")
        or change.prior.amount_usd is None
        or change.current.amount_usd is None
        or change.delta_usd is None
    ):
        return ResidentQuestion(
            observed_change=observed,
            question=(
                f"No comparative spending question can be generated for {change.current.category} "
                f"({change.current.account_code}) because a valid baseline-to-current comparison "
                f"is unavailable ({change.status})."
            ),
            explanation_status="unknown",
            evidence=evidence,
        )

    return ResidentQuestion(
        observed_change=observed,
        question=_select_category_question(change),
        explanation_status="unknown",
        evidence=evidence,
    )
