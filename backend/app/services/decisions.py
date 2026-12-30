"""Check reviewer decisions against the report before anything is exported."""
import re
from dataclasses import dataclass, field

from app.guardrails.redline_checks import placeholders
from app.schemas.contract import ParseResult
from app.schemas.evaluation import PolicyStatus
from app.schemas.export import Entry, ExportError, ExportRequest
from app.schemas.review import Finding, Recommendation, ReviewReport

UNPRINTABLE = re.compile(r"[\x00-\x1f\x7f\ufffe\uffff\ud800-\udfff]")


@dataclass
class Approved:
    """Wording a person explicitly approved for one passage."""

    finding: Finding
    original: str
    text: str
    edited: bool


@dataclass
class Decisions:
    report: ReviewReport
    entries: dict[str, Entry]
    drafts: dict[str, Recommendation]
    approved: list[Approved] = field(default_factory=list)

    def action(self, finding_id: str) -> str | None:
        entry = self.entries.get(finding_id)
        return entry.action if entry else None


def needs_decision(finding: Finding, draft: Recommendation | None) -> bool:
    return draft is not None or finding.requires_human_review or finding.status in (
        PolicyStatus.VIOLATION, PolicyStatus.NEEDS_REVIEW)


def check_decisions(request: ExportRequest, contract: ParseResult) -> Decisions:
    """Refuse anything the interface would not offer. The browser is not trusted."""
    report = request.report
    clauses = {c.id for c in contract.clauses}
    findings = {f.id: f for f in report.findings}
    if report.metadata != contract.metadata or any(
            f.clause_id is not None and f.clause_id not in clauses for f in report.findings):
        raise ExportError("export_mismatch", 409)
    drafts = {r.finding_id: r for r in report.recommendations}
    entries = {e.finding_id: e for e in request.entries}
    if len(entries) != len(request.entries) or len(findings) != len(report.findings) \
            or len(drafts) != len(report.recommendations) or not entries.keys() | drafts.keys() <= findings.keys():
        raise ExportError("invalid_export")
    decisions = Decisions(report, entries, drafts)
    for finding_id, entry in entries.items():
        if entry.action not in ("accept", "edit"):
            continue
        draft = drafts.get(finding_id)
        if draft is None or not draft.original_text:
            raise ExportError("decision_not_allowed")
        if entry.action == "accept":
            # Withheld wording and questions have nothing that could be accepted.
            if not draft.proposed_text or draft.disposition not in ("verified_suggestion", "review_required"):
                raise ExportError("decision_not_allowed")
            text = draft.proposed_text
        else:
            text = (entry.text or "").strip()
            if not text or UNPRINTABLE.search(text):
                raise ExportError("invalid_wording")
        if [p for p in placeholders(text) if p not in draft.original_text]:
            raise ExportError("placeholder_wording")
        decisions.approved.append(Approved(findings[finding_id], draft.original_text, text, entry.action == "edit"))
    return decisions
