"""TODO: transparent change calculations and screening."""
from decimal import Decimal
from .schema import BudgetChange, BudgetRecord

def compare(prior: BudgetRecord, current: BudgetRecord, *,
            min_dollars: Decimal, min_percent: Decimal) -> BudgetChange:
    """Compare equivalent accounts/stages across adjacent years.

    Retain unknowns. A zero baseline has no defined percentage change.
    Explicit thresholds are screening rules, not statistical findings.
    """
    raise NotImplementedError("Student implementation required")
