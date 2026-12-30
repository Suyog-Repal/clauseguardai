"""Synthetic wording and facts, independent of any supplied sample contract."""
import pytest
from pydantic import ValidationError
from test_reliability import CHANGED, deleted, lines, p, parse, r

from app.schemas.contract import ParseResult
from app.schemas.evaluation import PolicyReport, PolicyResult
from app.schemas.facts import ClauseFacts, ContractFacts, NumberValue
from app.schemas.playbook import Playbook
from app.tools.playbook import PlaybookStore
from app.tools.policy_engine import evaluate_contract
from app.tools.quantities import compare, stated_in

BOOK = PlaybookStore.load().get("zycus-standard")
assert BOOK


def number(amount: float | None, unit: str = "days", **extra: object) -> dict:
    return {"kind": "number", "amount": amount, "unit": unit, **extra}


def claim(quote: str, clause: str = "cl-P1", source: str = "P1", **extra: object) -> dict:
    return {"confidence": 0.95, "evidence": [{"clause_id": clause, "sources": [source], "quote": quote}], **extra}


def fact(attribute: str, value: object, quote: str, **extra: object) -> dict:
    if isinstance(value, bool):
        value = {"kind": "boolean", "value": value}
    elif isinstance(value, str):
        value = {"kind": "semantic", "value": value}
    return {"attribute": attribute, "value": value, **claim(quote, **extra)}


def report(contract: ParseResult, categories: list[str], book: Playbook = BOOK,
           **claims: object) -> PolicyReport:
    entry = ClauseFacts.for_clause(contract.clauses[0], categories=categories, **claims)
    return evaluate_contract(contract, ContractFacts(clauses=[entry]), book)


def run(text: str, category: str, facts: list[dict], **claims: object) -> PolicyResult:
    return next(x for x in report(lines(text), [category], facts=facts, **claims).results
                if x.category == category)


def codes(result: PolicyResult) -> set[str]:
    return {x.code for x in result.escalation_reasons}


def payment(days: int, **extra: object) -> PolicyResult:
    text = f"1. Invoices are payable within {days} days."
    return run(text, "payment", [fact("payment_term", number(days), text, **extra)])


@pytest.mark.parametrize("days,status", [(29, "VIOLATION"), (30, "COMPLIANT"), (31, "COMPLIANT"), (0, "VIOLATION")])
def test_payment_boundary(days: int, status: str) -> None:
    result = payment(days)
    assert result.status == status
    assert result.requires_human_review is (status == "VIOLATION")
    assert (result.severity is None) is (status == "COMPLIANT")
    if status == "VIOLATION":
        assert [(x.code, x.basis) for x in result.escalation_reasons] == [("policy_escalation", "official")]


@pytest.mark.parametrize("days,status", [(29, "VIOLATION"), (30, "COMPLIANT")])
def test_termination_boundary(days: int, status: str) -> None:
    text = f"1. Either party may terminate for convenience on {days} days' written notice."
    result = run(text, "termination", [fact("termination_notice", number(days), text),
                                       fact("termination_notice_written", True, text)])
    assert result.status == status
    # Status and review are independent: this violation is not escalated by default.
    assert result.requires_human_review is False
    assert result.evidence_status == "validated"


def test_unwritten_or_unstated_form_is_not_compliant() -> None:
    text = "1. Either party may terminate for convenience on 45 days' notice."
    notice = fact("termination_notice", number(45), text)
    assert run(text, "termination", [notice]).status == "NEEDS_REVIEW"
    assert run(text, "termination", [notice, fact("termination_notice_written", False, text)]).status == "VIOLATION"


CLEAR = [("liability_cap_protects", "each_party"), ("damages_exclusion_protects", "none")]


@pytest.mark.parametrize("amount,status", [(3, "COMPLIANT"), (12, "COMPLIANT"), (13, "VIOLATION")])
def test_liability_is_a_maximum(amount: int, status: str) -> None:
    text = f"1. Each party's total liability is limited to the fees paid in the prior {amount} months."
    facts = [fact("liability_cap", number(amount, "months_of_fees"), text),
             *(fact(k, v, text) for k, v in CLEAR)]
    result = run(text, "liability", facts)
    assert result.status == status
    assert result.requires_human_review is (status == "VIOLATION")


def test_short_one_sided_cap_is_compliant_but_reviewed() -> None:
    text = "1. Supplier's liability is limited to fees paid in the prior 3 months. Supplier has no liability for lost profit."
    facts = [fact("liability_cap", number(3, "months_of_fees"), text, party="counterparty"),
             fact("liability_cap_protects", "counterparty", text)]
    result = run(text, "liability", facts)
    assert (result.status, result.severity, result.requires_human_review) == ("COMPLIANT", None, True)
    checks = [x for x in result.escalation_reasons if x.code == "review_check"]
    assert len(checks) == 2 and {x.basis for x in checks} == {"product"}


def test_uncapped_liability() -> None:
    text = "1. The liability of each party is unlimited."
    assert run(text, "liability", [fact("liability_cap", number(None, "months_of_fees", unlimited=True), text)]).status == "VIOLATION"


@pytest.mark.parametrize("days,free,status", [
    (30, True, "COMPLIANT"), (29, True, "VIOLATION"), (30, False, "VIOLATION"),
    (30, None, "NEEDS_REVIEW"), (None, True, "NEEDS_REVIEW"), (10, None, "VIOLATION")])
def test_compound_auto_renewal(days: int | None, free: bool | None, status: str) -> None:
    text = f"1. This renews yearly unless cancelled {days or 'some'} days before renewal, subject to the cancellation terms."
    facts = [fact("auto_renews", True, text)]
    if days is not None:
        facts.append(fact("renewal_notice", number(days), text))
    if free is not None:
        facts.append(fact("renewal_cancellable_without_penalty", free, text))
    result = run(text, "auto_renewal", facts)
    assert result.status == status
    assert ("missing_fact" in codes(result)) is (None in (days, free))


def test_not_applicable_needs_evidence_and_no_contradiction() -> None:
    text = "1. This agreement expires after 12 months and does not renew automatically."
    never = fact("auto_renews", False, text)
    result = run(text, "auto_renewal", [never])
    assert (result.status, result.requires_human_review) == ("NOT_APPLICABLE", False)
    assert run(text, "auto_renewal", [{**never, "evidence": []}]).status == "NEEDS_REVIEW"
    both = run(text, "auto_renewal", [never, fact("renewal_cancellable_without_penalty", True, text)])
    assert both.status == "NEEDS_REVIEW" and "conflicting_facts" in codes(both)


def test_missing_ambiguous_and_conflicting_facts() -> None:
    text = "1. Invoices are payable within 45 days or within 60 days as agreed."
    first, second = (fact("payment_term", number(n), text) for n in (45, 60))
    assert codes(run(text, "payment", [])) == {"missing_fact"}
    gap = {"attribute": "payment_term", "reason": "ambiguous"}
    for result, code in [
        (run(text, "payment", [{**first, "ambiguous": True}]), "ambiguous_fact"),
        (run(text, "payment", [], gaps=[gap]), "ambiguous_fact"),
        (run(text, "payment", [first], gaps=[gap]), "ambiguous_fact"),
        (run(text, "payment", [first, second]), "conflicting_facts"),
        (run(text, "payment", [fact("payment_term", True, text)]), "unresolved_value"),
    ]:
        assert result.status == "NEEDS_REVIEW" and result.requires_human_review
        assert code in codes(result)


def test_configurable_threshold() -> None:
    raw = BOOK.model_dump()
    raw["rules"][5]["conditions"][0]["value"] = 45
    text = "1. Invoices are payable within 30 days."
    facts = [fact("payment_term", number(30), text)]
    strict = report(lines(text), ["payment"], Playbook.model_validate(raw), facts=facts).results[0]
    assert (strict.rule_id, strict.status) == ("PB-006", "VIOLATION")
    assert run(text, "payment", facts).status == "COMPLIANT"


@pytest.mark.parametrize("amount,unit,outcome", [
    (5, "weeks", "pass"), (4, "weeks", "fail"), (1, "months", "imprecise"), (2, "months", "pass"),
    (30, "business_days", "pass"), (20, "business_days", "imprecise"), (5, "business_days", "fail"),
    (30, "percent", "unit_mismatch"), (30, "months_of_fees", "unit_mismatch")])
def test_units_against_thirty_days(amount: float, unit: str, outcome: str) -> None:
    assert compare(NumberValue(amount=amount, unit=unit), "gte", 30, "days") == outcome


def test_fee_units() -> None:
    assert compare(NumberValue(amount=1, unit="years_of_fees"), "lte", 12, "months_of_fees") == "pass"
    assert compare(NumberValue(amount=5000, unit="currency"), "lte", 12, "months_of_fees") == "unit_mismatch"
    with pytest.raises(ValidationError):
        NumberValue(amount=True, unit="days")
    with pytest.raises(ValidationError):
        NumberValue(unit="days")


@pytest.mark.parametrize("quote,amount,unit,found", [
    ("within thirty (30) days", 30, "days", True), ("forty-five calendar days", 45, "days", True),
    ("payment terms are Net 30", 30, "days", True), ("THREE (3) MONTHS of FEES", 3, "months_of_fees", True),
    ("one hundred and twenty days", 120, "days", True), ("within 15 days", 30, "days", False),
    ("within 130 days", 30, "days", False), ("30 invoices within 15 days", 30, "days", False),
    ("30 business days", 30, "days", False), ("30 business days", 30, "business_days", True),
    ("a term of 3 months", 3, "months_of_fees", False)])
def test_quote_must_state_the_value(quote: str, amount: float, unit: str, found: bool) -> None:
    assert stated_in(NumberValue(amount=amount, unit=unit), quote) is found


@pytest.mark.parametrize("change", [
    {"quote": "payable within 60 days"}, {"clause_id": "cl-P99"}, {"sources": ["P2"]}, {"quote": "Invoices"},
])
def test_invalid_evidence_is_never_compliant(change: dict) -> None:
    text = "1. Invoices are payable within 45 days."
    bad = fact("payment_term", number(45), text)
    bad["evidence"][0].update(change)
    result = run(text, "payment", [bad])
    assert (result.status, result.evidence_status) == ("NEEDS_REVIEW", "invalid")
    assert "invalid_evidence" in codes(result)


def test_evidence_only_from_an_unrelated_clause() -> None:
    contract = lines("1. Fees", "2. Invoices are payable within 45 days.")
    entry = fact("payment_term", number(45), "payable within 45 days", clause="cl-P2", source="P2")
    assert report(contract, ["payment"], facts=[entry]).results[0].status == "NEEDS_REVIEW"


def test_low_confidence_changes_review_not_status() -> None:
    text = "1. Invoices are payable within 45 days."
    result = run(text, "payment", [{**fact("payment_term", number(45), text), "confidence": 0.5}])
    assert (result.status, result.requires_human_review, result.extraction_confidence) == ("COMPLIANT", True, 0.5)
    assert codes(result) == {"low_confidence"}


@pytest.mark.parametrize("category,attribute,value,status", [
    ("data_ownership", "data_owner", "organization_customer", "COMPLIANT"),
    ("data_ownership", "data_owner", "counterparty", "VIOLATION"),
    ("data_ownership", "data_owner", "shared", "NEEDS_REVIEW"),
    ("jurisdiction", "governing_jurisdiction", "neutral", "COMPLIANT"),
    ("jurisdiction", "governing_jurisdiction", "counterparty_home", "VIOLATION"),
    ("jurisdiction", "governing_jurisdiction", "unknown", "NEEDS_REVIEW")])
def test_semantic_policies(category: str, attribute: str, value: str, status: str) -> None:
    text = "1. This clause sets out the position agreed by the parties."
    assert run(text, category, [fact(attribute, value, text)]).status == status


ORG, OTHER, EACH = "organization", "counterparty", "each_party"


@pytest.mark.parametrize("duties,status", [
    ([(EACH, EACH, "affirmed")], "COMPLIANT"),
    ([(ORG, OTHER, "affirmed"), (OTHER, ORG, "affirmed")], "COMPLIANT"),
    ([(ORG, OTHER, "affirmed"), (OTHER, ORG, "denied")], "VIOLATION"),
    ([(ORG, OTHER, "affirmed")], "NEEDS_REVIEW"),
    ([(EACH, EACH, "affirmed"), (OTHER, ORG, "denied")], "NEEDS_REVIEW"),
    ([("unknown", ORG, "affirmed")], "NEEDS_REVIEW"),
    ([(EACH, EACH, "denied")], "NEEDS_REVIEW"),
    ([], "NEEDS_REVIEW")])
def test_indemnity_mutuality(duties: list[tuple[str, str, str]], status: str) -> None:
    text = "1. The indemnity obligations are as follows."
    obligations = [{"obligation": "indemnify", "obligor": a, "beneficiary": b, "status": s, **claim(text)}
                   for a, b, s in duties]
    assert run(text, "indemnification", [], obligations=obligations).status == status


def test_multiple_rules_and_coverage_gaps() -> None:
    text = "1. Renews unless cancelled 10 days before renewal. Terminate for convenience on 60 days' written notice."
    result = report(lines(text, "2. Other"), ["termination", "auto_renewal", "travel"], facts=[
        fact("termination_notice", number(60), text), fact("termination_notice_written", True, text),
        fact("renewal_notice", number(10), text)])
    found = {x.rule_id: x for x in result.results}
    assert (found["PB-002"].status, found["PB-003"].status) == ("COMPLIANT", "VIOLATION")
    assert len(found) == 7
    rest = [x for x in result.results if x.clause_id is None]
    assert {x.status for x in rest} == {"NOT_EVALUATED"} and all(x.requires_human_review for x in rest)
    assert result.unanalyzed_clause_ids == ["cl-P2"]
    assert result.unmatched_categories == ["travel"]


def test_unknown_clause_is_not_evaluated() -> None:
    facts = ContractFacts(clauses=[ClauseFacts(clause_id="cl-P9", categories=["payment"])])
    results = [x for x in evaluate_contract(lines("1. Fees"), facts, BOOK).results if x.rule_id == "PB-006"]
    assert [x.status for x in results] == ["NOT_EVALUATED"] * 2
    assert codes(results[0]) == {"unknown_clause"}


def test_tracked_revision_is_compliant_but_never_verified() -> None:
    contract = parse(CHANGED)
    facts = [fact("payment_term", number(60), "Pay within 60 days")]
    result = report(contract, ["payment"], facts=facts).results[0]
    assert (result.status, result.verification, result.text_status) == ("COMPLIANT", "human_review", "proposed_final")
    assert codes(result) == {"tracked_changes"}
    # Struck wording is not evidence of the proposed text.
    old = report(contract, ["payment"], facts=[fact("payment_term", number(30), "Pay within 30 days")]).results[0]
    assert old.status == "NEEDS_REVIEW"
    # A caller that hides the revision is caught.
    hidden = ClauseFacts(clause_id="cl-P1", categories=["payment"], facts=facts)
    result = evaluate_contract(contract, ContractFacts(clauses=[hidden]), BOOK).results[0]
    assert codes(result) == {"tracked_changes", "context_mismatch"}


def test_revised_parent_and_removed_text_require_review() -> None:
    text = "(a) Invoices are payable within 45 days."
    for contract, code in [
        (parse(CHANGED, p(r(text))), "revised_context"),
        (parse(p(r("1. Payment")), p(r(text)), p(deleted("(b) Interest is waived."), "del")), "removed_text"),
    ]:
        entry = ClauseFacts.for_clause(contract.clauses[1], categories=["payment"], facts=[
            fact("payment_term", number(45), text, clause="cl-P2", source="P2")])
        result = evaluate_contract(contract, ContractFacts(clauses=[entry]), BOOK)
        assert (result.results[0].status, codes(result.results[0])) == ("COMPLIANT", {code})
        assert result.results[0].requires_human_review and result.requires_human_review


def test_removed_policy_clause_is_reported_as_uncovered() -> None:
    result = evaluate_contract(parse(p(r("1. Scope")), p(deleted("2. Liability is capped."), "del")),
                               ContractFacts(clauses=[]), BOOK)
    assert result.removed_sources == ["P2"]
    assert all("removed_text" in codes(x) for x in result.results)


@pytest.mark.parametrize("before,after,status", [
    ("Liability shall not be limited to", "", "NEEDS_REVIEW"),
    ("Liability is limited to", " Liability for fraud is unlimited.", "NEEDS_REVIEW"),
    ("Liability for loss, including without limitation tort, is limited to", "", "COMPLIANT"),
    ("Liability for loss, including but not limited to tort, is limited to", "", "COMPLIANT")])
def test_quote_cannot_hide_uncapped_wording(before: str, after: str, status: str) -> None:
    quote = "fees paid in the prior 3 months."
    result = run(f"1. {before} {quote}{after}", "liability", [
        fact("liability_cap", number(3, "months_of_fees"), quote)])
    assert result.status == status
