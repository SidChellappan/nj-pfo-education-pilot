"""TODO: grounded resident question generation."""
from .schema import BudgetChange, ResidentQuestion

def generate_question(change: BudgetChange) -> ResidentQuestion:
    """Return one specific, neutrally phrased question with supporting source refs.

    Never invent explanations for a change. A possible cause belongs in a
    question, not a factual assertion, unless independently documented.
    """
    raise NotImplementedError("Student implementation required")
