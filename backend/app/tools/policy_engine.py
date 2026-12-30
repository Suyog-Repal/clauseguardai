"""Apply playbook rules to supplied facts. No model is called here.

Status answers "does the established wording meet the policy?". Human review is
decided separately, so a compliant clause can still need a person.
"""
from collections.abc import Sequence
from dataclasses import dataclass, field

from app.guardrails.evidence import EvidenceChecker
from app.guardrails.verification import review_reasons, verification_status
from app.schemas.contract import ParseResult
from app.schemas.evaluation import (
    ConditionResult, EscalationReason, PolicyReport, PolicyResult, PolicyStatus, ReasonCode,
)
from app.schemas.facts import (
    BooleanValue, ClauseFacts, ContractFacts, Evidence, Fact, NumberValue, Obligation, SemanticValue,
)
from app.schemas.playbook import (
    BooleanCondition, Condition, MutualObligationCondition, NumericCondition, Playbook, ReviewCheck,
    Rule, SemanticCondition,
)
from app.schemas.playbook import RetrievalResult
from app.tools.playbook import retrieve_rules
from app.tools.quantities import compare

REVISION_MESSAGES = {
    "tracked_changes": "The wording contains unaccepted tracked changes.",
    "revised_context": "A parent section contains unaccepted tracked changes.",
    "removed_text": "Tracked changes remove or move related text.",
}
Issue = tuple[ReasonCode, str]


@dataclass
class Assessment:
    outcome: str
    explanation: str
    observed: list[str] = field(default_factory=list)
    evidence: list[Evidence] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    claims: list[Fact | Obligation] = field(default_factory=list)
    invalid: int = 0


def words(value: str) -> str:
    return value.replace("_", " ")


def show(fact: Fact) -> str:
    value = fact.value
    if isinstance(value, NumberValue):
        text = "unlimited" if value.unlimited else f"{value.amount:g} {words(value.unit)}"
    elif isinstance(value, BooleanValue):
        text = "yes" if value.value else "no"
    else:
        text = words(value.value)
    return f"{text} ({words(fact.party)})" if fact.party else text


def expectation(condition: Condition) -> str:
    if isinstance(condition, NumericCondition):
        bound = "at most" if condition.operator == "lte" else "at least"
        return f"{condition.label}: {bound} {condition.value:g} {words(condition.unit)}"
    if isinstance(condition, BooleanCondition):
        return f"{condition.label}: {'yes' if condition.expected else 'no'}"
    if isinstance(condition, SemanticCondition):
        return f"{condition.label}: {' or '.join(words(v) for v in condition.accepted)}"
    return condition.label


def judge(condition: NumericCondition | BooleanCondition | SemanticCondition,
          fact: Fact) -> tuple[str, Issue | None]:
    """Evaluate one trusted fact against one condition."""
    value = fact.value
    if isinstance(condition, NumericCondition) and isinstance(value, NumberValue):
        verdict = compare(value, condition.operator, condition.value, condition.unit)
        if verdict == "unit_mismatch":
            return "review", ("unit_mismatch", f"{words(value.unit).capitalize()} cannot be compared with {words(condition.unit)}.")
        if verdict == "imprecise":
            return "review", ("imprecise_value", f"{show(fact).capitalize()} may fall on either side of the limit.")
        return verdict, None
    if isinstance(condition, BooleanCondition) and isinstance(value, BooleanValue):
        return "pass" if value.value == condition.expected else "fail", None
    if isinstance(condition, SemanticCondition) and isinstance(value, SemanticValue):
        if value.value in condition.accepted:
            return "pass", None
        if value.value in condition.rejected:
            return "fail", None
    return "review", ("unresolved_value", f"The value “{show(fact)}” does not settle this condition.")


def assess_fact(condition: NumericCondition | BooleanCondition | SemanticCondition,
                facts: ClauseFacts, checker: EvidenceChecker) -> Assessment:
    claims = [f for f in facts.facts if f.attribute == condition.fact]
    gap = next((g for g in facts.gaps if g.attribute == condition.fact), None)
    result = Assessment("review", "", claims=list(claims))
    if not claims:
        reason: ReasonCode = "ambiguous_fact" if gap and gap.reason == "ambiguous" else "missing_fact"
        state = "ambiguous" if reason == "ambiguous_fact" else "not established"
        result.issues.append((reason, f"{condition.label} is {state} in this clause."))
        result.explanation = result.issues[0][1]
        return result
    outcomes: list[str] = []
    values: dict[str | None, str] = {}
    if gap:
        outcomes.append("review")
        result.issues.append(("ambiguous_fact", f"{condition.label} was reported as {gap.reason} despite a supplied value."))
    for fact in claims:
        evidence, problem = checker.check(fact, facts.clause_id)
        result.evidence += evidence
        result.observed.append(show(fact))
        if problem:
            result.invalid += 1
            outcome, issue = "review", (getattr(problem, "code", "invalid_evidence"), problem)
        elif fact.ambiguous:
            outcome, issue = "review", ("ambiguous_fact", f"{condition.label} is ambiguous.")
        else:
            outcome, issue = judge(condition, fact)
        outcomes.append(outcome)
        if issue:
            result.issues.append(issue)
        if values.setdefault(fact.party, show(fact)) != show(fact):
            outcomes.append("review")
            result.issues.append(("conflicting_facts", f"{condition.label} has more than one value."))
    result.outcome = next((o for o in ("fail", "review") if o in outcomes), "pass")
    result.explanation = {
        "pass": f"{condition.label} meets the policy.",
        "fail": f"{condition.label} does not meet the policy.",
        "review": result.issues[0][1] if result.issues else "",
    }[result.outcome]
    return result


def assess_mutual(condition: MutualObligationCondition, facts: ClauseFacts,
                  checker: EvidenceChecker) -> Assessment:
    claims = [o for o in facts.obligations if o.obligation == condition.obligation]
    result = Assessment("review", "", claims=list(claims))
    directions: dict[str, set[str]] = {"organization": set(), "counterparty": set()}
    blocked = False
    for claim in claims:
        evidence, problem = checker.check(claim, facts.clause_id)
        result.evidence += evidence
        verb = "owes" if claim.status == "affirmed" else "does not owe"
        result.observed.append(f"{words(claim.obligor)} {verb} {words(claim.beneficiary)}")
        if problem:
            result.invalid += 1
            result.issues.append((getattr(problem, "code", "invalid_evidence"), problem))
        elif claim.ambiguous:
            result.issues.append(("ambiguous_fact", f"{condition.label} is ambiguous."))
        elif claim.obligor == claim.beneficiary == "each_party":
            for statuses in directions.values():
                statuses.add(claim.status)
            continue
        elif claim.obligor in directions and claim.beneficiary in (*directions, "each_party") \
                and claim.obligor != claim.beneficiary:
            directions[claim.obligor].add(claim.status)
            continue
        else:
            result.issues.append(("unresolved_value", "The parties to an obligation are not established."))
        blocked = True
    gap = next((g for g in facts.gaps if g.attribute == condition.obligation), None)
    if gap:
        blocked = True
        result.issues.append(("ambiguous_fact" if gap.reason == "ambiguous" else "missing_fact",
                              f"{condition.label} was reported as {gap.reason}."))
    if any(len(s) > 1 for s in directions.values()):
        result.issues.append(("conflicting_facts", "An obligation is both stated and denied."))
    else:
        ours, theirs = (next(iter(s), None) for s in directions.values())
        if not blocked and ours == theirs == "affirmed":
            result.outcome = "pass"
        elif {ours, theirs} == {"affirmed", "denied"}:
            result.outcome = "fail"
        elif ours == theirs == "denied":
            result.issues.append(("unresolved_value", "Both parties disclaim the obligation."))
        elif not blocked:
            result.issues.append(("missing_fact", "The clause does not establish obligations for both parties."))
    result.explanation = {
        "pass": "Both parties carry the obligation.",
        "fail": "Only one party carries the obligation and the other expressly does not.",
        "review": result.issues[0][1] if result.issues else "",
    }[result.outcome]
    return result


def assess(condition: Condition, facts: ClauseFacts, checker: EvidenceChecker) -> Assessment:
    if isinstance(condition, MutualObligationCondition):
        return assess_mutual(condition, facts, checker)
    return assess_fact(condition, facts, checker)


def review_check(check: ReviewCheck, facts: ClauseFacts,
                 checker: EvidenceChecker) -> tuple[str | None, list[Fact]]:
    """Return a prompt for the reviewer unless trusted facts clear every concern."""
    claims = [f for f in facts.facts if f.attribute == check.fact]
    values = [f.value.value if isinstance(f.value, SemanticValue) else None for f in claims]
    if any(v in check.flag_values for v in values if v):
        return check.message, claims
    if claims and all(v in check.clear_values for v in values) and not any(
            f.ambiguous or checker.check(f, facts.clause_id)[1] for f in claims) \
            and all(g.attribute != check.fact for g in facts.gaps):
        return None, claims
    return f"{check.label} is not established.", claims


def evaluate_rule(rule: Rule, facts: ClauseFacts, contract: ParseResult,
                  checker: EvidenceChecker | None = None) -> PolicyResult:
    checker = checker or EvidenceChecker(contract)
    expected = "; ".join(expectation(c) for c in rule.conditions)
    clause = checker.clauses.get(facts.clause_id)
    if clause is None:
        return not_evaluated(rule, facts.clause_id, "unknown_clause",
                             f"Clause {facts.clause_id} is not in the parsed contract.")
    assessed = [(c, assess(c, facts, checker)) for c in rule.conditions]
    outcomes = [a.outcome for _, a in assessed]
    status = (PolicyStatus.VIOLATION if "fail" in outcomes
              else PolicyStatus.NEEDS_REVIEW if "review" in outcomes else PolicyStatus.COMPLIANT)
    explanation = " ".join(dict.fromkeys(a.explanation for _, a in assessed))
    used = [a for _, a in assessed]
    if rule.applies_when:
        gate = assess_fact(rule.applies_when, facts, checker)
        if gate.outcome == "fail":
            used = [*used, gate]
            if any(a.claims for _, a in assessed):
                status = PolicyStatus.NEEDS_REVIEW
                explanation = "The clause is said not to trigger this policy, yet it supplies related terms."
                gate.issues.append(("conflicting_facts", explanation))
            else:
                status = PolicyStatus.NOT_APPLICABLE
                explanation = f"{rule.applies_when.label}: no."
                assessed, used = [], [gate]
        elif gate.claims:
            used = [*used, gate]
            if gate.outcome == "review" and status is PolicyStatus.COMPLIANT:
                status, explanation = PolicyStatus.NEEDS_REVIEW, gate.explanation

    reasons: list[EscalationReason] = [
        EscalationReason(code=code, basis="guardrail", message=message)
        for a in used for code, message in a.issues]
    claims = [c for a in used for c in a.claims]
    defaults = rule.product_defaults
    if status is PolicyStatus.VIOLATION:
        if rule.official.escalation_required:
            reasons.append(EscalationReason(code="policy_escalation", basis="official",
                message="The official policy requires escalation of this deviation."))
        elif defaults.escalate_violations:
            reasons.append(EscalationReason(code="violation_escalation", basis="product",
                message="Violations of this rule are escalated by default."))
    if status is not PolicyStatus.NOT_APPLICABLE:
        for check in defaults.review_checks:
            message, related = review_check(check, facts, checker)
            claims += related
            if message:
                reasons.append(EscalationReason(code="review_check", basis="product", message=message))
    confidence = min((c.confidence for c in claims), default=None)
    if confidence is not None and confidence < defaults.min_extraction_confidence:
        reasons.append(EscalationReason(code="low_confidence", basis="product",
            message="The AI reported doubt about its own reading."))
    if not checker.context_matches(facts):
        reasons.append(EscalationReason(code="context_mismatch", basis="guardrail",
            message="Supplied section or revision details differ from the parsed contract."))

    # Revisions in the clause or anywhere the evidence comes from hold back verification.
    cited = dict.fromkeys([clause.id, *(e.clause_id for c in claims for e in c.evidence
                                        if e.clause_id in checker.clauses)])
    revision_codes = dict.fromkeys(code for i in cited for code in review_reasons(contract, i))
    settled = not reasons and status is not PolicyStatus.NEEDS_REVIEW
    verified = all(verification_status(contract, i, settled) == "verified" for i in cited)
    reasons += [EscalationReason(code=code, basis="guardrail", message=REVISION_MESSAGES[code])
                for code in revision_codes]

    invalid = sum(a.invalid for a in used)
    total = sum(len(a.claims) for a in used)
    evidence = unique([e for a in used for e in a.evidence])
    return PolicyResult(
        rule_id=rule.id, category=rule.category, clause_id=clause.id, text_status=clause.text_status,
        status=status, observed="; ".join(o for a in used for o in a.observed) or None,
        expected=expected, explanation=explanation,
        conditions=[ConditionResult(condition_id=c.id, outcome=a.outcome, expected=expectation(c),
            observed=a.observed, explanation=a.explanation, evidence=a.evidence) for c, a in assessed],
        evidence=evidence,
        evidence_status="none" if not total else "validated" if not invalid
        else "invalid" if invalid == total else "partial",
        extraction_confidence=confidence,
        severity=None if status in (PolicyStatus.COMPLIANT, PolicyStatus.NOT_APPLICABLE)
        else defaults.severity,
        verification="verified" if verified else "human_review",
        escalation_reasons=unique(reasons),
    )


def unique[T](items: Sequence[T]) -> list[T]:
    return [item for i, item in enumerate(items) if item not in items[:i]]


def not_evaluated(rule: Rule, clause_id: str | None, code: ReasonCode, message: str,
                  removed: bool = False) -> PolicyResult:
    reasons = [EscalationReason(code=code, basis="guardrail", message=message)]
    if removed:
        reasons.append(EscalationReason(code="removed_text", basis="guardrail",
                                        message="Tracked changes remove text that may be relevant."))
    return PolicyResult(
        rule_id=rule.id, category=rule.category, clause_id=clause_id, text_status=None,
        status=PolicyStatus.NOT_EVALUATED, observed=None,
        expected="; ".join(expectation(c) for c in rule.conditions), explanation=message,
        evidence_status="none", extraction_confidence=None,
        severity=rule.product_defaults.severity, verification="human_review",
        escalation_reasons=reasons)


def checker_for(contract: ParseResult, playbook: Playbook) -> EvidenceChecker:
    """Build an evidence checker that knows this playbook's party roles."""
    roles = {item.fact: item.party_role for rule in playbook.rules
             for item in [*rule.conditions, *rule.product_defaults.review_checks]
             if isinstance(item, (SemanticCondition, ReviewCheck)) and item.party_role}
    return EvidenceChecker(contract, playbook.organization, dict(roles))


def evaluate_contract(contract: ParseResult, facts: ContractFacts, playbook: Playbook,
                      retrieved: dict[str, RetrievalResult] | None = None) -> PolicyReport:
    """Evaluate every applicable rule for every clause and report all gaps in coverage."""
    checker = checker_for(contract, playbook)
    results: list[PolicyResult] = []
    unmatched: list[str] = []
    for entry in facts.clauses:
        found = (retrieved or {}).get(entry.clause_id) \
            or retrieve_rules(playbook, categories=entry.categories)
        unmatched += found.unmatched_categories
        results += [evaluate_rule(rule, entry, contract, checker) for rule in found.rules]
    covered = {r.rule_id for r in results if r.clause_id in checker.clauses}
    results += [not_evaluated(rule, None, "no_clause_mapped",
                              "No clause was matched to this policy. This does not show compliance.",
                              bool(contract.removed))
                for rule in playbook.rules if rule.id not in covered]
    supplied = {c.clause_id for c in facts.clauses}
    return PolicyReport(
        playbook_id=playbook.id, playbook_version=playbook.version, results=results,
        unanalyzed_clause_ids=[c.id for c in contract.clauses if c.id not in supplied],
        unmatched_categories=list(dict.fromkeys(unmatched)),
        removed_sources=[r.source for r in contract.removed],
        document_requires_review=contract.requires_human_review)
