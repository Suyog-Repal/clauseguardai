"""Check drafted edits before anyone sees them as usable wording."""
import re
from collections.abc import Iterable

from app.guardrails.evidence import QUOTES
from app.schemas.agents import Draft
from app.schemas.contract import Clause, ParseResult
from app.schemas.evaluation import PolicyResult, PolicyStatus
from app.schemas.playbook import MutualObligationCondition, NumericCondition, Rule
from app.schemas.review import Finding, Recommendation, RecommendationCheck
from app.tools.quantities import NUMBER, PERIOD, WORDS

# Ordinary contract vocabulary that is often capitalized without naming anyone.
COMMON = set("""agreement article clause section schedule exhibit party parties each either neither
both net fees services data term notice effective date customer vendor supplier the this any all
such upon if in no notwithstanding provided except for""".split())
Span = tuple[int, int]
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
                taken: Iterable[Span]) -> tuple[Recommendation, Span | None]:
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
        if any(isinstance(c, MutualObligationCondition) for c in rule.conditions):
            # The engine confirms both duties exist, not that they are equally broad.
            issues.append("Confirm that both parties' obligations have a comparable scope.")
        placeholders = re.findall(r"\[[^\]]+\]", proposed)
        if placeholders and not any(p in i for p in placeholders for i in issues):
            issues.append("Complete before use: " + ", ".join(placeholders) + ".")
    failed = any(c.outcome == "failed" for c in checks)
    usable = bool(span and not failed)
    return Recommendation(
        finding_id=finding.id, clause_id=clause.id, rule_id=rule.id,
        # The engine's status, not the model, decides how firm the advice is.
        kind="clarification" if not (original and proposed) else
        "replacement" if finding.status is PolicyStatus.VIOLATION else "conditional",
        original_text=original if span else None, proposed_text=proposed if usable else None,
        explanation=draft.explanation, business_rationale=draft.business_rationale,
        evidence=finding.evidence, assumptions=draft.assumptions, unresolved_issues=issues,
        checks=checks, escalation_required=finding.requires_human_review,
        escalation_reasons=finding.escalation_reasons), span if usable else None


def apply_edits(text: str, edits: list[tuple[Span, str]]) -> str:
    for (start, end), replacement in sorted(edits, reverse=True):
        text = text[:start] + replacement + text[end:]
    return text


def policy_check(result: PolicyResult | None, proposed: str) -> RecommendationCheck:
    """Record what the engine concluded about the redrafted clause."""
    status = result.status if result else None
    # Revision flags concern the uploaded file, not the quality of the new wording.
    open_points = [r.message for r in result.escalation_reasons
                   if r.code not in REVISION_CODES] if result else []
    if status is PolicyStatus.COMPLIANT and re.search(r"\[[^\]]+\]", proposed):
        return RecommendationCheck(code="policy", outcome="unverified",
            message="The policy cannot be confirmed until the bracketed placeholder is completed.")
    if status is PolicyStatus.COMPLIANT and open_points:
        return RecommendationCheck(code="policy", outcome="unverified",
            message="The redrafted clause meets the policy limit, but points remain: " + " ".join(open_points))
    if status is PolicyStatus.COMPLIANT:
        return RecommendationCheck(code="policy", outcome="passed",
            message="A second reading and the policy engine found that the redrafted clause meets the policy.")
    if status is PolicyStatus.VIOLATION:
        return RecommendationCheck(code="policy", outcome="failed",
            message="The redrafted clause would still not meet the policy.")
    return RecommendationCheck(code="policy", outcome="unverified",
        message="The redrafted clause could not be confirmed against the policy.")
