"""TODO: parse, normalize and validate only public source records."""
from pathlib import Path
from .schema import BudgetRecord

def load_records(path: Path) -> list[BudgetRecord]:
    """Read the normalized source-backed CSV; reject missing provenance/duplicates."""
    raise NotImplementedError("Student implementation required")

def validate_records(records: list[BudgetRecord]) -> None:
    """Check unique keys, stage, fiscal year, amount and provenance."""
    raise NotImplementedError("Student implementation required")
