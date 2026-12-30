"""Check drafted edits before anyone sees them as usable wording."""
import re
from collections.abc import Iterable

from app.guardrails import redline_checks as wording
from app.guardrails.evidence import QUOTES
from app.guardrails.injection import instruction_like
from app.guardrails.parties import Parties
from app.schemas.agents import Draft
from app.schemas.contract import Clause, ParseResult
from app.schemas.evaluation import PolicyResult, PolicyStatus
from app.schemas.playbook import (
    BooleanCondition, MutualObligationCondition, NumericCondition, Rule,
)
from app.schemas.review import Finding, Recommendation, RecommendationCheck
from app.tools.quantities import NUMBER, PERIOD, WORDS

# Ordinary contract vocabulary that is often capitalized without naming anyone.
COMMON = set("""agreement article clause section schedule exhibit party parties each either neither
both net fees services data term notice effective date customer vendor supplier the this any all
such upon if in no notwithstanding provided except for""".split())
Span = tuple[int, int]
UNSAFE = re.compile(r"https?://|www\.|\blegally (?:approved|binding|enforceable)\b|\bpre-?approved\b"
                    r"|\bno (?:further |human |legal )*(?:review|approval) (?:is )?(?:needed|required|necessary)\b", re.I)
REVISION_CODES = {"tracked_changes", "revised_context", "removed_text"}


def locate(quote: str, text: str) -> list[Span]:
    """Find a quote in the raw text, ignoring only spacing and typography."""
    translated = text.translate({k: v for k, v in QUOTES.items() if v is not None})
    tokens = quote.translate(QUOTES).split()
    if not tokens:
        return []
    pattern = r"\s+".join(re.escape(t) for t in tokens)
    return [m.span() for m in re.finditer(rf"(?<!\w){pattern}(?!\w)", translated)]


def numbers(text: str) -> set[float]:
    """Digits anywhere, and number words that count a period or percentage."""
    found: set[float] = set()
    for m in NUMBER.finditer(text):
        if m[1]:
            found.add(float(m[1].replace(",", "")))
        elif PERIOD.match(text, m.end()) or re.match(r"\s*(?:\(|per\s?cent)", text[m.end():], re.I):
            words = " ".join(w for w in re.split(r"[\s-]+", m[2].lower()) if w != "and")
            found.add(float(WORDS.get(words, -1)))
    return found


def unfamiliar_names(text: str, known: str) -> list[str]:
    """Capitalized words that the contract and policy never use."""
    text = re.sub(r"\[[^\]]*\]", " ", text)  # placeholders are declared unknowns
    vocabulary = {w.lower() for w in re.findall(r"[^\W\d_]+", known)} | COMMON
    found = []
    for m in re.finditer(r"[^\W\d_]{3,}", text):
        starts_sentence = re.search(r"(?:^|[.!?:;]\s*|[(\"“]\s*)$", text[:m.start()])
        if m[0][0].isupper() and not starts_sentence and m[0].lower() not in vocabulary:
            found.append(m[0])
    return list(dict.fromkeys(found))


def check_draft(draft: Draft, finding: Finding, clause: Clause, contract: ParseResult, rule: Rule,
                taken: Iterable[Span], parties: Parties) -> tuple[Recommendation, Span | None]:
    """Apply deterministic checks. The policy check is added after re-evaluation."""
    checks: list[RecommendationCheck] = []
    issues = list(draft.unresolved_issues)

    def add(code: str, ok: bool, good: str, bad: str, soft: bool = False) -> bool:
        checks.append(RecommendationCheck.model_validate({
            "code": code, "outcome": "passed" if ok else "unverified" if soft else "failed",
            "message": good if ok else bad}))
        return ok

    original, proposed = (draft.original_text or "").strip(), (draft.replacement_text or "").strip()
    span: Span | None = None
    if original and proposed:
        spans = locate(original, clause.text)
        if add("source_text", len(spans) == 1, "The original wording appears once in the clause.",
               "The original wording does not appear exactly once in the clause."):
            span = spans[0]
            original = clause.text[slice(*span)]
            add("separate_edit", not any(span[0] < b and a < span[1] for a, b in taken),
                "The edit does not overlap another edit.",
                "The edit overlaps another recommendation for this clause.")
        add("changes_text", " ".join(original.split()) != " ".join(proposed.split()),
            "The proposed wording changes the clause.", "The proposed wording changes nothing.")
        limits = {float(c.value) for c in rule.conditions if isinstance(c, NumericCondition)}
        extra = numbers(proposed) - numbers(clause.text) - limits
        add("numbers", not extra, "Every number comes from the clause or the policy.",
            "The proposed wording contains a number found in neither the clause nor the policy.")
        names = unfamiliar_names(proposed, " ".join(
            [*(c.text for c in contract.clauses), rule.official.description, rule.title]))
        if not add("names", not names, "No unfamiliar names were introduced.",
                   "The proposed wording introduces capitalized terms not used in the contract.", soft=True):
            issues.append("Confirm these terms, which the contract does not use: " + ", ".join(names[:8]) + ".")
        source = " ".join(c.text for c in contract.clauses)
        foreign = wording.foreign_roles(proposed, source)
        add("party_terms", not foreign, "The parties are named as in the contract.",
            "The proposed wording names a party this contract does not define: " + ", ".join(foreign) + ".")
        add("safe_text", not (instruction_like(proposed) or UNSAFE.search(proposed)),
            "The proposed wording contains only contract language.",
            "The proposed wording contains a link, an approval claim or instruction-like text.")
        if span:
            result = apply_edits(clause.text, [(span, proposed)])
            conflicts = wording.contradictions(clause.text, result, parties)
            add("contradiction", not conflicts, "The redrafted clause does not contradict itself.",
                "The redrafted clause would contradict itself: " + "; ".join(conflicts) + ".")
            # Only a rule about who owes or owns what may reverse such a statement.
            about_amounts = any(isinstance(c, (NumericCondition, BooleanCondition)) for c in rule.conditions)
            disputed = [] if about_amounts else [
                original[slice(*s)] for e in finding.evidence for s in locate(e.quote, original)]
            reversed_, moved = wording.changed_duties(original, proposed, disputed, parties)
            moved += wording.new_duties(original, proposed, parties) if not isinstance(
                rule.conditions[0], MutualObligationCondition) else []
            if add("obligations", not reversed_, "No unrelated obligation is changed.",
                   "The edit reverses an unrelated obligation: " + "; ".join(reversed_) + ".") and moved:
                checks[-1].outcome = "unverified"
                checks[-1].message = "The edit " + "; ".join(moved) + ". Confirm this is intended."
            if any(isinstance(c, MutualObligationCondition) for c in rule.conditions):
                imbalance = wording.indemnity_scope(clause.text, result, parties)
                add("scope", imbalance is None, "Both parties' obligations have the same scope.",
                    imbalance or "", soft=True)
        placeholders = wording.placeholders(proposed)
        add("placeholders", not placeholders, "The wording is complete.",
            "The wording has placeholders to complete: " + ", ".join(placeholders) + ".", soft=True)
        if placeholders and not any(p in i for p in placeholders for i in issues):
            issues.append("Complete before use: " + ", ".join(placeholders) + ".")
    if not (original and proposed) and not issues:  # a question must ask something
        issues = [r.message for r in finding.escalation_reasons]
    failed = any(c.outcome == "failed" for c in checks)
    usable = bool(span and not failed)
    explanation, rationale = draft.explanation, draft.business_rationale
    if any(instruction_like(t) or UNSAFE.search(t) for t in (explanation, rationale)):
        explanation, rationale = finding.explanation, rule.official.rationale
    reason = next((c.message for c in checks if c.outcome == "failed"), None)
    return Recommendation(
        finding_id=finding.id, clause_id=clause.id, rule_id=rule.id,
        # The engine's status, not the model, decides how firm the advice is.
        kind="clarification" if not (original and proposed) else
        "replacement" if finding.status is PolicyStatus.VIOLATION else "conditional",
        original_text=original if span else None, proposed_text=proposed if usable else None,
        withheld_reason=reason, explanation=explanation, business_rationale=rationale,
        evidence=finding.evidence, assumptions=draft.assumptions, unresolved_issues=issues,
        checks=checks, escalation_required=finding.requires_human_review,
        escalation_reasons=finding.escalation_reasons), span if usable else None


def apply_edits(text: str, edits: list[tuple[Span, str]]) -> str:
    for (start, end), replacement in sorted(edits, reverse=True):
        text = text[:start] + replacement + text[end:]
    return text


def policy_check(result: PolicyResult | None, proposed: str,
                 calculated: bool) -> tuple[RecommendationCheck, bool]:
    """Record the engine's view of the redrafted clause, and whether to withhold the edit."""
    status = result.status if result else None
    # Revision flags concern the uploaded file, not the quality of the new wording.
    open_points = [r.message for r in result.escalation_reasons
                   if r.code not in REVISION_CODES] if result else []

    def check(outcome: str, message: str) -> RecommendationCheck:
        return RecommendationCheck.model_validate({"code": "policy", "outcome": outcome, "message": message})

    if status is PolicyStatus.VIOLATION:
        return check("failed", "The redrafted clause would still not meet the policy."), True
    if wording.placeholders(proposed):
        return check("unverified", "The policy cannot be confirmed until the placeholders are completed."), False
    if status is PolicyStatus.COMPLIANT and open_points:
        return check("unverified", "The redrafted clause meets the policy limit, but points remain: "
                     + " ".join(open_points)), False
    if status is PolicyStatus.COMPLIANT:
        return check("passed", "The policy engine confirmed the changed amount." if calculated else
                     "A second reading and the policy engine found that the redrafted clause meets the policy."), False
    if result is None:
        return check("unverified", "The redrafted clause could not be checked against the policy."), True
    return check("unverified", "The redrafted clause does not clearly meet the policy: "
                 + (" ".join(open_points) or result.explanation)), True
