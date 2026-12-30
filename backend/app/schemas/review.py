from typing import Literal

from pydantic import BaseModel, computed_field

from app.schemas.contract import ContractMetadata
from app.schemas.evaluation import EscalationReason, PolicyResult, PolicyStatus
from app.schemas.facts import Evidence

NOTICE = ("AI-assisted draft for human review. It is not legal advice, and no proposed wording "
          "has been legally approved or accepted.")
Step = Literal["parse", "understand", "retrieve", "validate_evidence", "evaluate", "redline",
               "validate_recommendations", "human_review", "assemble"]


class ReviewError(Exception):
    """The whole review failed. Codes are safe to show."""

    def __init__(self, code: str, status: int = 502):
        self.code = code
        self.status = status
        super().__init__(code)


class ModelCall(BaseModel):
    agent: Literal["understanding", "redlining", "verification"]
    model: str
    status: str  # ok or a sanitized error code
    attempts: int = 0
    latency_ms: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0


class TraceStep(BaseModel):
    """Counts and timings only. Contract wording never belongs here."""

    step: Step
    status: Literal["completed", "partial", "failed", "skipped"]
    started_ms: int
    duration_ms: int
    counts: dict[str, int] = {}
    calls: list[ModelCall] = []


class Finding(PolicyResult):
    id: str
    title: str


class PolicyCoverage(BaseModel):
    rule_id: str
    title: str
    category: str
    # no_clause_found is only claimed when every clause was read.
    state: Literal["evaluated", "no_clause_found", "unknown"]
    clause_ids: list[str]
    statuses: list[PolicyStatus]


class RecommendationCheck(BaseModel):
    code: Literal["source_text", "changes_text", "separate_edit", "numbers", "names", "policy"]
    outcome: Literal["passed", "failed", "unverified"]
    message: str


class Recommendation(BaseModel):
    finding_id: str
    clause_id: str
    rule_id: str
    kind: Literal["replacement", "conditional", "clarification"]
    original_text: str | None
    proposed_text: str | None  # withheld when a check fails
    explanation: str
    business_rationale: str
    evidence: list[Evidence]
    assumptions: list[str]
    unresolved_issues: list[str]
    checks: list[RecommendationCheck]
    # Escalation is triggered by policy or uncertainty. Approval is always needed.
    escalation_required: bool
    escalation_reasons: list[EscalationReason]
    approval_status: Literal["pending_human_approval"] = "pending_human_approval"

    @computed_field
    @property
    def validation(self) -> Literal["passed", "failed", "unverified"]:
        outcomes = {c.outcome for c in self.checks}
        return "failed" if "failed" in outcomes else \
            "passed" if outcomes == {"passed"} else "unverified"


class ProposedClause(BaseModel):
    clause_id: str
    text: str
    finding_ids: list[str]


class ReviewWarning(BaseModel):
    code: str
    message: str
    clause_id: str | None = None
    rule_id: str | None = None


class ReviewReport(BaseModel):
    playbook_id: str
    playbook_version: str
    model: str
    metadata: ContractMetadata
    status: Literal["complete", "incomplete"]
    incomplete_reasons: list[ReviewWarning]
    requires_human_review: bool
    coverage: list[PolicyCoverage]
    findings: list[Finding]
    recommendations: list[Recommendation]
    proposed_clauses: list[ProposedClause]
    warnings: list[ReviewWarning]
    unanalyzed_clause_ids: list[str]
    removed_sources: list[str]
    trace: list[TraceStep]
    notice: str = NOTICE


class ReviewProgress(BaseModel):
    type: Literal["progress"] = "progress"
    step: Step
    completed: int = 0
    total: int = 0
