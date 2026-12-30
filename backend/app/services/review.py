"""Contract review workflow: explicit steps, each recorded as it actually ran."""
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from starlette.concurrency import run_in_threadpool

from app.agents.groq import FATAL, GroqClient
from app.agents.redlining import Drafts, RedliningAgent
from app.agents.understanding import Understanding, UnderstandingAgent
from app.config import Settings
from app.guardrails.confidence import (
    assess_finding, assess_recommendation, escalate_for_confidence, uncorroborated, unstated_exception,
)
from app.guardrails.evidence import EvidenceChecker
from app.guardrails.injection import suspicious_clauses
from app.guardrails.numeric_edit import carry_facts
from app.guardrails.parties import Parties
from app.guardrails.recommendations import Span, apply_edits, check_draft, policy_check
from app.schemas.contract import Clause, ParseResult
from app.schemas.evaluation import EscalationReason, PolicyReport, PolicyStatus, ReasonCode
from app.schemas.facts import ClauseFacts, ContractFacts
from app.schemas.playbook import Playbook
from app.schemas.review import (
    Finding, PolicyCoverage, ProposedClause, Recommendation, ReviewError, ReviewProgress, ReviewReport,
    ReviewWarning, Step, TraceStep,
)
from app.services.extraction import extract
from app.tools.playbook import retrieve_rules
from app.tools.policy_engine import checker_for, evaluate_contract

# What a reader can do about clauses or edits that were not processed.
GUIDANCE = {
    "quota_exhausted": "The AI provider's usage quota is used up. Try again after it resets.",
    "rate_limited": "The AI provider limited our requests. Try again in a few minutes.",
    "deadline_exceeded": "The review ran out of time. Try again or split the contract.",
    "size_limit": "The contract exceeds the size limit for one review. Split it into parts.",
    "clause_too_long": "The clause is too long to analyze safely. Review it manually.",
    "clause_not_returned": "The AI did not return a reading. Review these clauses manually.",
}


class Trace:
    def __init__(self) -> None:
        self.origin = time.perf_counter()
        self.steps: list[TraceStep] = []

    @contextmanager
    def step(self, name: Step) -> Iterator[TraceStep]:
        started = time.perf_counter()
        entry = TraceStep(step=name, status="completed", duration_ms=0,
                          started_ms=round((started - self.origin) * 1000))
        self.steps.append(entry)
        try:
            yield entry
        except BaseException:
            entry.status = "failed"
            raise
        finally:
            entry.duration_ms = round((time.perf_counter() - started) * 1000)


def prioritize(clauses: list[Clause], playbook: Playbook, limit: int) -> tuple[list[Clause], list[Clause]]:
    """Read likely relevant clauses first and stop at the size limit."""
    cues = [q.lower() for r in playbook.rules for q in r.product_defaults.cues]
    ranked = sorted(clauses, key=lambda c: not any(q in c.text.lower() for q in cues))
    chosen: list[Clause] = []
    skipped: list[Clause] = []
    size = 0
    for clause in ranked:
        size += len(clause.text)
        (chosen if size <= limit else skipped).append(clause)
    return chosen, skipped


def missed_cues(contract: ParseResult, facts: ContractFacts, playbook: Playbook) -> list[ReviewWarning]:
    """Point out clauses that mention a policy topic the agent did not report."""
    categories = {f.clause_id: f.categories for f in facts.clauses}
    return [ReviewWarning(code="possible_missed_clause", clause_id=c.id, rule_id=r.id,
                          message=f"This clause may concern {r.title.lower()} but was not classified that way.")
            for c in contract.clauses if c.id in categories and c.kind != "heading"
            for r in playbook.rules if r.category not in categories[c.id]
            and any(q.lower() in c.text.lower() for q in r.product_defaults.cues)]


def build_findings(report: PolicyReport, playbook: Playbook, suspicious: bool) -> list[Finding]:
    titles = {r.id: r.title for r in playbook.rules}
    findings: list[Finding] = []
    for result in report.results:
        finding = Finding(**result.model_dump(exclude={"requires_human_review"}),
                          id=f"{result.rule_id}:{result.clause_id or 'none'}", title=titles[result.rule_id])
        if suspicious:
            # Embedded instructions may have influenced any reading in the document.
            finding.verification = "human_review"
            finding.escalation_reasons.append(EscalationReason(
                code="instruction_like_text", basis="guardrail",
                message="The document contains hidden text or text that looks like instructions to a reviewer or AI."))
        findings.append(finding)
    return findings


def assess_confidence(findings: list[Finding], facts: ContractFacts, playbook: Playbook,
                      checker: EvidenceChecker, unread: int, missed: list[ReviewWarning]) -> None:
    """Rate each finding from evidence and context, then escalate what is not well supported."""
    rules = {r.id: r for r in playbook.rules}
    by_clause = {f.clause_id: f for f in facts.clauses}
    for finding in findings:
        others = {f.status for f in findings if f.rule_id == finding.rule_id and f.id != finding.id}
        opposite = {PolicyStatus.COMPLIANT: PolicyStatus.VIOLATION,
                    PolicyStatus.VIOLATION: PolicyStatus.COMPLIANT}.get(finding.status)
        if opposite in others:
            finding.verification = "human_review"
            finding.escalation_reasons.append(EscalationReason(code="conflicting_clauses", basis="guardrail",
                message="Another clause on this topic leads to the opposite result. Decide which one prevails."))
        context: list[tuple[ReasonCode, str]] = []
        if unstated_exception(finding, checker):
            context.append(("unstated_exception", "The clause contains an exception or override that the evidence does not cover."))
        if any(w.rule_id == finding.rule_id for w in missed):
            context.append(("possible_missed_clause", "Another clause may also concern this policy."))
        if unread:
            context.append(("incomplete_review", "Some clauses were not analyzed and could change this result."))
        entry = by_clause.get(finding.clause_id or "")
        unsupported = uncorroborated(rules[finding.rule_id], entry, checker) if entry else []
        finding.confidence = assess_finding(finding, unsupported, context)
        escalate_for_confidence(finding)


def conclude(findings: list[Finding], incomplete: bool) -> str:
    """Summarize without ever implying approval."""
    if incomplete:
        return "Incomplete review. Parts of this contract were not assessed, so these results cannot support a decision to sign."
    violations = sum(f.status is PolicyStatus.VIOLATION for f in findings)
    escalated = sum(f.requires_human_review for f in findings)
    return (f"{violations} policy violation{'' if violations == 1 else 's'} found and {escalated} of {len(findings)} results "
            "escalated. A person must decide whether this contract is acceptable.")


def coverage(findings: list[Finding], playbook: Playbook, everything_read: bool) -> list[PolicyCoverage]:
    rows = []
    for rule in playbook.rules:
        matched = [f for f in findings if f.rule_id == rule.id and f.clause_id]
        rows.append(PolicyCoverage(
            rule_id=rule.id, title=rule.title, category=rule.category,
            state="evaluated" if matched else "no_clause_found" if everything_read else "unknown",
            clause_ids=[f.clause_id for f in matched if f.clause_id],
            statuses=[f.status for f in matched] or [PolicyStatus.NOT_EVALUATED]))
    return rows


def actionable(finding: Finding, flagged: set[str]) -> bool:
    """Violations, open questions, and compliant clauses with a concrete concern.

    A compliant clause where something is merely not stated is escalated with its
    reason, which needs no drafted text.
    """
    return finding.clause_id is not None and (
        finding.status in (PolicyStatus.VIOLATION, PolicyStatus.NEEDS_REVIEW)
        or finding.status is PolicyStatus.COMPLIANT
        and any(r.message in flagged for r in finding.escalation_reasons))


async def validate_drafts(
    contract: ParseResult, findings: list[Finding], drafts: Drafts, playbook: Playbook,
    agent: UnderstandingAgent, facts: ContractFacts, parties: Parties, deadline: float,
    progress: Callable[[int, int], None],
) -> tuple[list[Recommendation], list[ProposedClause], Understanding]:
    """Check each edit, then read the redrafted clauses afresh and re-run the engine."""
    clauses = {c.id: c for c in contract.clauses}
    rules = {r.id: r for r in playbook.rules}
    recommendations: list[Recommendation] = []
    edits: dict[str, list[tuple[Span, str, str]]] = {}
    for finding in findings:
        draft = drafts.by_finding.get(finding.id)
        if draft is None or finding.clause_id is None:
            continue
        taken = edits.setdefault(finding.clause_id, [])
        recommendation, span = check_draft(draft, finding, clauses[finding.clause_id], contract,
                                           rules[finding.rule_id], [s for s, _, _ in taken], parties)
        recommendations.append(recommendation)
        if span and recommendation.proposed_text:
            taken.append((span, recommendation.proposed_text, finding.id))
    edits = {k: v for k, v in edits.items() if v}
    if not edits:
        return recommendations, [], Understanding()
    redrafted = contract.model_copy(update={"clauses": [
        c.model_copy(update={"text": apply_edits(c.text, [(s, t) for s, t, _ in edits[c.id]])})
        if c.id in edits else c for c in contract.clauses]})
    changed = [c for c in redrafted.clauses if c.id in edits]
    # A changed amount can be checked exactly. Any other change needs a fresh reading.
    known = {f.clause_id: f for f in facts.clauses}
    calculated: dict[str, ClauseFacts] = {}
    for clause in changed:
        carried = carry_facts(clauses[clause.id], clause, known[clause.id],
                              [(s, t) for s, t, _ in edits[clause.id]])
        if carried:
            calculated[clause.id] = carried
    # The second reading is not told which finding or edit produced the wording.
    reading = await agent.read(redrafted, [c for c in changed if c.id not in calculated], deadline,
                               "verification", progress)
    results = evaluate_contract(
        redrafted, ContractFacts(clauses=[*calculated.values(), *reading.facts]), playbook).results
    after = {(r.clause_id, r.rule_id): r for r in results}
    before = {(f.clause_id, f.rule_id) for f in findings}
    proposed: list[ProposedClause] = []
    for clause in changed:
        related = [r for r in recommendations if r.clause_id == clause.id and r.proposed_text]
        broken = [rule_id for (clause_id, rule_id), r in after.items() if clause_id == clause.id
                  and r.status is PolicyStatus.VIOLATION and (clause_id, rule_id) not in before]
        for item in related:
            check, withhold = policy_check(after.get((clause.id, item.rule_id)), item.proposed_text or "",
                                           clause.id in calculated)
            if broken and check.outcome == "passed":
                check.outcome = "unverified"
                check.message = f"The redrafted clause may conflict with {', '.join(broken)}."
            item.checks.append(check)
            if withhold:
                item.proposed_text = None
                item.withheld_reason = check.message
        if any(r.proposed_text is None for r in related):
            for item in related:
                check = item.checks[-1]
                if item.proposed_text and check.outcome == "passed":
                    check.outcome = "unverified"
                    check.message = "This edit was checked together with another edit to the clause that is now withheld."
        elif related:
            proposed.append(ProposedClause(clause_id=clause.id, text=clause.text,
                                           finding_ids=[r.finding_id for r in related]))
    return recommendations, proposed, reading


async def review_contract(
    data: bytes, filename: str, playbook: Playbook, settings: Settings, client: GroqClient,
    emit: Callable[[ReviewProgress], None] = lambda event: None,
) -> ReviewReport:
    trace = Trace()
    start = time.monotonic()
    budget = settings.review_timeout_seconds

    def announce(name: Step) -> Callable[[int, int], None]:
        emit(ReviewProgress(step=name))
        return lambda done, total: emit(ReviewProgress(step=name, completed=done, total=total))

    announce("parse")
    with trace.step("parse") as step:
        contract = await run_in_threadpool(extract, data, filename)
        step.counts = {"clauses": len(contract.clauses), "removed": len(contract.removed)}

    reader = UnderstandingAgent(client, playbook)
    progress = announce("understand")
    with trace.step("understand") as step:
        chosen, skipped = prioritize(contract.clauses, playbook, settings.review_max_characters)
        # Reserve time for drafting and checking even when reading is slow.
        reading = await reader.read(contract, chosen, start + budget * 0.6, progress=progress)
        reading.unread.update({c.id: "size_limit" for c in skipped})
        step.calls = reading.calls
        step.counts = {"read": len(reading.facts), "titles": reading.titles, "unread": len(reading.unread),
                       "rejected_claims": reading.rejected_claims}
        step.status = "partial" if reading.unread else "completed"
        if len(reading.facts) == reading.titles and reading.unread:  # nothing of substance was assessed
            code = next(iter(reading.unread.values()))
            raise ReviewError(code, 503 if code in FATAL else 502, client.retry_after)
    facts = ContractFacts(clauses=reading.facts)

    announce("retrieve")
    with trace.step("retrieve") as step:
        retrieved = {f.clause_id: retrieve_rules(playbook, categories=f.categories) for f in facts.clauses}
        step.counts = {"matches": sum(len(r.rules) for r in retrieved.values()),
                       "rules": len({r.id for found in retrieved.values() for r in found.rules})}

    announce("validate_evidence")
    with trace.step("validate_evidence") as step:
        checker = checker_for(contract, playbook)
        problems = [checker.check(claim, f.clause_id)[1] for f in facts.clauses
                    for claim in [*f.facts, *f.obligations]]
        step.counts = {"claims": len(problems), "rejected": sum(p is not None for p in problems)}

    announce("evaluate")
    suspicious = suspicious_clauses(contract)
    hidden = any(w.code == "hidden_text" for w in contract.warnings)
    with trace.step("evaluate") as step:
        policy = await run_in_threadpool(evaluate_contract, contract, facts, playbook, retrieved)
        findings = build_findings(policy, playbook, bool(suspicious) or hidden)
        step.counts = {s.value.lower(): sum(f.status is s for f in findings) for s in PolicyStatus}

    announce("assess_confidence")
    with trace.step("assess_confidence") as step:
        missed = missed_cues(contract, facts, playbook)
        assess_confidence(findings, facts, playbook, checker, len(reading.unread), missed)
        step.counts = {level: sum(f.confidence.level == level for f in findings)
                       for level in ("high", "medium", "low")}

    flagged = {c.message for r in playbook.rules for c in r.product_defaults.review_checks}
    targets = [f for f in findings if actionable(f, flagged)]
    progress = announce("redline")
    with trace.step("redline") as step:
        drafts = await RedliningAgent(client, playbook).draft(contract, targets, start + budget * 0.85, progress)
        step.calls = drafts.calls
        step.counts = {"requested": len(targets), "drafted": len(drafts.by_finding)}
        step.status = "skipped" if not targets else "completed" if not drafts.failed else \
            "partial" if drafts.by_finding else "failed"

    progress = announce("validate_recommendations")
    with trace.step("validate_recommendations") as step:
        recommendations, proposed, second = await validate_drafts(
            contract, targets, drafts, playbook, reader, facts, checker.parties, start + budget, progress)
        by_id = {f.id: f for f in findings}
        for item in recommendations:
            assess_recommendation(item, by_id[item.finding_id])
        step.calls = second.calls
        step.counts = {k: sum(r.validation == k for r in recommendations if r.checks)
                       for k in ("passed", "unverified", "failed")}
        step.status = "skipped" if not recommendations else "partial" if second.unread else "completed"

    announce("human_review")
    with trace.step("human_review") as step:
        warnings = [ReviewWarning(**w.model_dump()) for w in contract.warnings]
        warnings += [ReviewWarning(code="instruction_like_text", clause_id=c.id,
            message="This clause contains text that looks like instructions to a reviewer or AI.")
            for c in suspicious]
        warnings += missed
        incomplete: list[ReviewWarning] = []
        for code in dict.fromkeys(reading.unread.values()):
            ids = [i for i, c in reading.unread.items() if c == code]
            incomplete.append(ReviewWarning(code=code, clause_id=ids[0],
                message=f"{len(ids)} clause{'s were' if len(ids) > 1 else ' was'} not analyzed. {GUIDANCE.get(code, 'Try again.')}"))
        for code in dict.fromkeys(drafts.failed.values()):
            count = sum(c == code for c in drafts.failed.values())
            incomplete.append(ReviewWarning(code=code,
                message=f"{count} finding{'s have' if count > 1 else ' has'} no recommendation. {GUIDANCE.get(code, 'Try again.')}"))
        for code in dict.fromkeys(second.unread.values()):
            incomplete.append(ReviewWarning(code=code,
                message=f"Some proposed wording could not be checked and was withheld. {GUIDANCE.get(code, 'Try again.')}"))
        required = bool(policy.requires_human_review or incomplete or suspicious or hidden
                        or any(w.code == "possible_missed_clause" for w in warnings))
        step.counts = {"escalated": sum(f.requires_human_review for f in findings),
                       "suggested": sum(r.disposition == "verified_suggestion" for r in recommendations),
                       "withheld": sum(r.disposition == "withheld" for r in recommendations)}

    announce("assemble")
    with trace.step("assemble") as step:
        report = ReviewReport(
            playbook_id=playbook.id, playbook_version=playbook.version, model=client.model,
            metadata=contract.metadata, status="incomplete" if incomplete else "complete",
            incomplete_reasons=incomplete, conclusion=conclude(findings, bool(incomplete)),
            requires_human_review=required,
            coverage=coverage(findings, playbook, not reading.unread), findings=findings,
            recommendations=recommendations, proposed_clauses=proposed, warnings=warnings,
            unanalyzed_clause_ids=policy.unanalyzed_clause_ids,
            removed_sources=policy.removed_sources, trace=[])
        step.counts = {"findings": len(findings), "recommendations": len(recommendations)}
    report.trace = trace.steps
    return report
