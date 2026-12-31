"""Compare adjacent-year budget records and screen for material increases.

Comparison & Screening Policy:
- Comparability: Requires matching district_id, matching account_code, normalized
  category label match, matching budget stage, and strictly consecutive fiscal years
  (e.g., '2025-26' -> '2026-27'). Otherwise returns status='incomparable' with None metrics.
- Missing amounts: If either prior.amount_usd or current.amount_usd is None, returns
  status='missing' with None metrics rather than substituting zero.
- Zero baseline: If prior.amount_usd == 0, computes delta_usd and returns
  status='zero_baseline' with percent_change=None (never infinity or 100%).
- Negative baseline: If prior.amount_usd < 0, computes delta_usd and flags the record
  for manual review with percent_change=None so percentage division by a negative
  denominator is not treated as straightforward.
- Screening rule: Flags strictly positive increases (delta_usd > 0) when BOTH
  delta_usd >= min_dollars AND percent_change >= min_percent (inclusive >= boundary).
  Screening thresholds identify items warranting public questions; they are not
  statistical outliers or proof of waste.
"""
import re
from decimal import Decimal

from .schema import BudgetChange, BudgetRecord

FISCAL_YEAR_PATTERN = re.compile(r"^(\d{4})-(\d{2})$")
DEFAULT_MIN_DOLLARS = Decimal("100000")
DEFAULT_MIN_PERCENT = Decimal("5")


def _normalize_label(text: str) -> str:
    """Normalize punctuation and whitespace to compare equivalent category labels."""
    cleaned = re.sub(r"[^a-z0-9]+", " ", text.lower())
    return " ".join(cleaned.split())


def _are_adjacent_fiscal_years(prior_fy: str, current_fy: str) -> bool:
    """Return True if current_fy is the school year immediately after prior_fy."""
    m_prior = FISCAL_YEAR_PATTERN.match(prior_fy.strip())
    m_curr = FISCAL_YEAR_PATTERN.match(current_fy.strip())
    if not m_prior or not m_curr:
        return False

    prior_start = int(m_prior.group(1))
    curr_start = int(m_curr.group(1))
    return curr_start == prior_start + 1


def compare(
    prior: BudgetRecord,
    current: BudgetRecord,
    min_dollars: Decimal = DEFAULT_MIN_DOLLARS,
    min_percent: Decimal = DEFAULT_MIN_PERCENT,
) -> BudgetChange:
    """Compare two budget records and return a BudgetChange contract."""
    # 1. Comparability checks (district, account/category scope, stage, adjacent years)
    if prior.district_id != current.district_id:
        return BudgetChange(
            prior=prior,
            current=current,
            status="incomparable",
            delta_usd=None,
            percent_change=None,
            flagged=False,
            flag_reason=f"District mismatch: {prior.district_id} vs {current.district_id}.",
        )

    if prior.account_code != current.account_code:
        return BudgetChange(
            prior=prior,
            current=current,
            status="incomparable",
            delta_usd=None,
            percent_change=None,
            flagged=False,
            flag_reason=f"Account code mismatch: {prior.account_code} vs {current.account_code}.",
        )

    if _normalize_label(prior.category) != _normalize_label(current.category):
        return BudgetChange(
            prior=prior,
            current=current,
            status="incomparable",
            delta_usd=None,
            percent_change=None,
            flagged=True,
            flag_reason=(
                f"Category definition mismatch for {prior.account_code}: "
                f"{prior.category!r} vs {current.category!r} (flagged for review)."
            ),
        )

    if prior.stage != current.stage:
        return BudgetChange(
            prior=prior,
            current=current,
            status="incomparable",
            delta_usd=None,
            percent_change=None,
            flagged=False,
            flag_reason=f"Budget stage mismatch: {prior.stage} vs {current.stage}.",
        )

    if not _are_adjacent_fiscal_years(prior.fiscal_year, current.fiscal_year):
        return BudgetChange(
            prior=prior,
            current=current,
            status="incomparable",
            delta_usd=None,
            percent_change=None,
            flagged=False,
            flag_reason=(
                f"Fiscal years are not adjacent in older-to-newer order: "
                f"{prior.fiscal_year} -> {current.fiscal_year}."
            ),
        )

    # 2. Missing amount check
    if prior.amount_usd is None or current.amount_usd is None:
        return BudgetChange(
            prior=prior,
            current=current,
            status="missing",
            delta_usd=None,
            percent_change=None,
            flagged=False,
            flag_reason="Missing dollar amount in prior or current record.",
        )

    # 3. Compute dollar delta with full Decimal precision
    delta_usd = current.amount_usd - prior.amount_usd

    # 4. Zero baseline handling
    if prior.amount_usd == Decimal("0"):
        flagged = delta_usd > Decimal("0") and delta_usd >= min_dollars
        reason = (
            f"Zero baseline in {prior.fiscal_year}; increase of ${delta_usd:,.2f} "
            f"meets screening threshold of ${min_dollars:,.2f}."
            if flagged
            else f"Zero baseline in {prior.fiscal_year}; percentage change undefined."
        )
        return BudgetChange(
            prior=prior,
            current=current,
            status="zero_baseline",
            delta_usd=delta_usd,
            percent_change=None,
            flagged=flagged,
            flag_reason=reason,
        )

    # 5. Negative baseline handling (documented review flag; percentage omitted)
    if prior.amount_usd < Decimal("0"):
        return BudgetChange(
            prior=prior,
            current=current,
            status="incomparable",
            delta_usd=delta_usd,
            percent_change=None,
            flagged=True,
            flag_reason=(
                f"Negative prior baseline (${prior.amount_usd:,.2f} in {prior.fiscal_year}); "
                f"dollar change is ${delta_usd:,.2f}, percentage omitted for manual review."
            ),
        )

    # 6. Standard positive baseline comparison (full Decimal precision retained)
    percent_change = (delta_usd / prior.amount_usd) * Decimal("100")

    if delta_usd > Decimal("0") and delta_usd >= min_dollars and percent_change >= min_percent:
        return BudgetChange(
            prior=prior,
            current=current,
            status="comparable",
            delta_usd=delta_usd,
            percent_change=percent_change,
            flagged=True,
            flag_reason=(
                f"Increase of ${delta_usd:,.2f} ({percent_change:.2f}%) meets or exceeds "
                f"screening thresholds (${min_dollars:,.2f} and {min_percent}%)."
            ),
        )

    return BudgetChange(
        prior=prior,
        current=current,
        status="comparable",
        delta_usd=delta_usd,
        percent_change=percent_change,
        flagged=False,
        flag_reason=None,
    )
