"""Explain how far the evidence supports a finding, without trusting the model's score."""
import re
from collections.abc import Sequence

from app.guardrails.evidence import EvidenceChecker, normalize
from app.guardrails.parties import side_of
from app.schemas.evaluation import EscalationReason, PolicyStatus
from app.schemas.facts import BooleanValue, ClauseFacts, SemanticValue
from app.schemas.playbook import BooleanCondition, MutualObligationCondition, Rule, SemanticCondition
from app.schemas.review import Confidence, ConfidenceReason, Finding, Recommendation

# Doubts about whether the conclusion itself is right.
LOW = {"invalid_evidence", "party_attribution", "ambiguous_fact", "conflicting_facts", "unit_mismatch",
       "unresolved_value", "context_mismatch", "unknown_clause", "no_clause_mapped", "instruction_like_text"}
# The conclusion is supported, but something around it is open.
MEDIUM = {"imprecise_value", "tracked_changes", "revised_context", "removed_text", "low_confidence",
          "conflicting_clauses", "unstated_exception", "possible_missed_clause", "incomplete_review"}
EXCEPTION = re.compile(r"\b(?:notwithstanding|provided,?\s+(?:however|that)|except\s+(?:that|where|as|if|for|in)"
                       r"|save\s+(?:that|as|for)|subject\s+to\s+(?:section|clause|article))\b", re.I)
ORDER = ("low", "medium", "high")


def uncorroborated(rule: Rule, facts: ClauseFacts, checker: EvidenceChecker) -> list[str]:
    """List conditions that rest only on the model's reading of the wording.

    Amounts are always confirmed against the quotation, so only yes/no answers,
    classifications and party roles are considered here.
    """
    open_labels: list[str] = []
    for condition in [*([rule.applies_when] if rule.applies_when else []), *rule.conditions]:
        if isinstance(condition, MutualObligationCondition):
            for duty in (o for o in facts.obligations if o.obligation == condition.obligation):
                quote = " ".join(e.quote for e in duty.evidence)
                if duty.obligor not in checker.parties.subjects(quote) or not (
                        checker.parties.known or duty.obligor == "each_party"):
                    open_labels.append(condition.label)
        elif isinstance(condition, (BooleanCondition, SemanticCondition)):
            for fact in (f for f in facts.facts if f.attribute == condition.fact):
                quote = normalize(" ".join(e.quote for e in fact.evidence)).lower()
                if isinstance(condition, BooleanCondition) and isinstance(fact.value, BooleanValue):
                    terms = condition.true_terms if fact.value.value else condition.false_terms
                    supported = any(t.lower() in quote for t in terms)
                elif isinstance(fact.value, SemanticValue):
                    side = side_of(fact.value.value)
                    supported = bool(side and checker.parties.known and checker.parties.mentions(side, quote))
                else:
                    supported = False
                if not supported:
                    open_labels.append(condition.label)
    return list(dict.fromkeys(open_labels))


def unstated_exception(finding: Finding, checker: EvidenceChecker) -> bool:
    """True when the clause qualifies itself in words that no quotation includes."""
    clause = checker.clauses.get(finding.clause_id or "")
    if clause is None:
        return False
    quoted = " ".join(normalize(e.quote) for e in finding.evidence).lower()
    return any(m[0].lower() not in quoted for m in EXCEPTION.finditer(normalize(clause.text)))


def assess_finding(finding: Finding, unsupported: list[str],
                   context: Sequence[tuple[str, str]] = ()) -> Confidence:
    level = "high"
    reasons: list[ConfidenceReason] = []

    def cap(limit: str, code: str, message: str) -> None:
        nonlocal level
        level = min(level, limit, key=ORDER.index)
        if message not in {r.message for r in reasons}:
            reasons.append(ConfidenceReason.model_validate({"code": code, "effect": limit, "message": message}))

    for reason in finding.escalation_reasons:
        if reason.code in LOW:
            cap("low", reason.code, reason.message)
        elif reason.code in MEDIUM:
            cap("medium", reason.code, reason.message)
        elif reason.code == "missing_fact":
            # One failed condition proves a violation even if another is unknown.
            cap("medium" if finding.status is PolicyStatus.VIOLATION else "low", reason.code, reason.message)
    for code, message in context:
        cap("medium", code, message)
    for label in unsupported:
        cap("medium", "interpretation", f"{label}: this rests on AI interpretation that the quoted words do not confirm by themselves.")
    if finding.evidence_status == "validated":
        reasons.insert(0, ConfidenceReason(code="evidence", effect="supports",
            message="Every quotation matches the contract, including stated amounts."))
    return Confidence(level=level, reasons=reasons)


def escalate_for_confidence(finding: Finding) -> None:
    """Low confidence always needs a person. So does reassurance that is not well supported."""
    level = finding.confidence.level
    reassuring = finding.status in (PolicyStatus.COMPLIANT, PolicyStatus.NOT_APPLICABLE)
    if finding.requires_human_review or level == "high" or (level == "medium" and not reassuring):
        return
    finding.verification = "human_review"
    finding.escalation_reasons.append(EscalationReason(code="insufficient_confidence", basis="guardrail",
        message=f"Confidence is {level}: " + next(r.message for r in finding.confidence.reasons if r.effect != "supports")))


def assess_recommendation(item: Recommendation, finding: Finding) -> None:
    """Combine finding confidence with redline checks, then decide how to present the edit."""
    level = finding.confidence.level
    reasons = [r for r in finding.confidence.reasons if r.effect != "supports"]
    open_checks = [c for c in item.checks if c.outcome != "passed"]
    for check in open_checks:
        limit = "low" if check.outcome == "failed" or item.withheld_reason else "medium"
        level = min(level, limit, key=ORDER.index)
        reasons.append(ConfidenceReason.model_validate(
            {"code": check.code, "effect": limit, "message": check.message}))
    if item.checks and not open_checks:
        reasons.insert(0, ConfidenceReason(code="redline_verified", effect="supports",
            message="The edit passed every automated check, including re-evaluation against the policy."))
    item.confidence = Confidence(level=level, reasons=reasons)
    if item.kind == "clarification":
        item.disposition = "clarification"
    elif item.proposed_text is None:
        item.disposition = "withheld"
    elif item.kind == "replacement" and item.validation == "passed" and level == "high":
        item.disposition = "verified_suggestion"
    else:
        item.disposition = "review_required"
