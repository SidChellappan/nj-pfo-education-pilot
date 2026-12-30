"""Data contracts. Student developers should implement validation and logic."""
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

BudgetStage = Literal["original_budget", "revised_budget", "actual"]
ChangeStatus = Literal["comparable", "missing", "zero_baseline", "incomparable"]

@dataclass(frozen=True)
class SourceRef:
    url: str
    page: int
    column: str
    document_year: str

@dataclass(frozen=True)
class BudgetRecord:
    district_id: str
    district_name: str
    fiscal_year: str
    account_code: str
    category: str
    amount_usd: Decimal | None
    stage: BudgetStage
    source: SourceRef

@dataclass(frozen=True)
class BudgetChange:
    prior: BudgetRecord
    current: BudgetRecord
    status: ChangeStatus
    delta_usd: Decimal | None
    percent_change: Decimal | None
    flagged: bool
    flag_reason: str | None

@dataclass(frozen=True)
class ResidentQuestion:
    observed_change: str
    question: str
    explanation_status: Literal["unknown", "documented"]
    evidence: tuple[SourceRef, ...]
