"""Gate between extraction and any later policy evaluation."""
from typing import Literal

from app.schemas.contract import ParseResult

ReviewReason = Literal["tracked_changes", "revised_context", "removed_text"]


def review_reasons(result: ParseResult, clause_id: str) -> list[ReviewReason]:
    """Explain why a clause needs a human. Unknown IDs raise KeyError."""
    by_id = {c.id: c for c in result.clauses}
    clause = by_id[clause_id]
    lineage = [clause_id]
    while (parent := by_id[lineage[-1]].parent_id) is not None:
        lineage.append(parent)
    reasons: list[ReviewReason] = []
    if clause.requires_human_review:
        reasons.append("tracked_changes")
    if any(by_id[i].requires_human_review for i in lineage[1:]):
        reasons.append("revised_context")
    if any(r.parent_id in lineage for r in result.removed):
        reasons.append("removed_text")
    return reasons


def verification_status(
    result: ParseResult, clause_id: str, checks_passed: bool,
) -> Literal["verified", "human_review"]:
    """Passing policy checks never overrides unresolved document revisions."""
    if checks_passed and not review_reasons(result, clause_id):
        return "verified"
    return "human_review"
