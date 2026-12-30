from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, computed_field

from app.schemas.facts import Evidence
from app.schemas.playbook import Severity


class PolicyStatus(StrEnum):
    COMPLIANT = "COMPLIANT"
    VIOLATION = "VIOLATION"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    NOT_EVALUATED = "NOT_EVALUATED"


ReasonCode = Literal[
    # policy and product escalation
    "policy_escalation", "violation_escalation", "review_check", "low_confidence",
    # facts that cannot settle a condition
    "missing_fact", "ambiguous_fact", "conflicting_facts", "unit_mismatch",
    "unresolved_value", "imprecise_value",
    # evidence and coverage
    "invalid_evidence", "party_attribution", "context_mismatch", "unknown_clause", "instruction_like_text", "no_clause_mapped",
    # weighed by guardrails/confidence.py
    "conflicting_clauses", "unstated_exception", "possible_missed_clause", "incomplete_review",
    "insufficient_confidence",
    # document revisions, from guardrails/verification.py
    "tracked_changes", "revised_context", "removed_text",
]


class EscalationReason(BaseModel):
    code: ReasonCode
    basis: Literal["official", "product", "guardrail"]
    message: str


class ConditionResult(BaseModel):
    condition_id: str
    outcome: Literal["pass", "fail", "review"]
    expected: str
    observed: list[str] = []
    explanation: str
    evidence: list[Evidence] = []  # only evidence that matched the document


class PolicyResult(BaseModel):
    """Status, severity, confidence and human review are independent fields."""

    rule_id: str
    category: str
    clause_id: str | None
    text_status: Literal["original", "proposed_final"] | None
    status: PolicyStatus
    observed: str | None
    expected: str
    explanation: str
    conditions: list[ConditionResult] = []
    evidence: list[Evidence] = []
    evidence_status: Literal["validated", "partial", "invalid", "none"]
    extraction_confidence: float | None  # self-reported by the model; can only lower trust
    severity: Severity | None  # impact if the issue is real; None when none was found
    verification: Literal["verified", "human_review"]
    escalation_reasons: list[EscalationReason] = []

    @computed_field
    @property
    def requires_human_review(self) -> bool:
        return self.verification == "human_review"


class PolicyReport(BaseModel):
    playbook_id: str
    playbook_version: str
    results: list[PolicyResult]
    unanalyzed_clause_ids: list[str] = []
    unmatched_categories: list[str] = []
    removed_sources: list[str] = []
    document_requires_review: bool = False

    @computed_field
    @property
    def requires_human_review(self) -> bool:
        return (self.document_requires_review or bool(self.unanalyzed_clause_ids)
                or bool(self.unmatched_categories)
                or any(r.requires_human_review for r in self.results))
