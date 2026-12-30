"""Check supplied claims against the parsed contract."""
import re

from app.schemas.contract import ParseResult
from app.schemas.facts import ClauseFacts, Evidence, Fact, NumberValue, Obligation
from app.tools.quantities import FEE_MONTHS, UNCAPPED, stated_in

QUOTES = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
                        "\u2011": "-", "\u00a0": " ", "\u00ad": None})


def normalize(text: str) -> str:
    """Ignore only typography and spacing. Wording and case must match."""
    return " ".join(text.translate(QUOTES).split())


def expand_elision(quote: str, text: str) -> str:
    """Replace a shortened quote ("A ... B") with the full passage it was taken from.

    Every fragment must appear in order. The omitted words are restored, so a
    skipped negation or exception becomes visible. Otherwise the quote is unchanged
    and validation rejects it.
    """
    parts = [normalize(p) for p in re.split(r"\s*(?:\.\s?\.\s?\.|\u2026)\s*", quote)]
    parts = [p for p in parts if p]
    if len(parts) < 2 or any(len(p) < 8 for p in parts):
        return quote
    source = normalize(text)
    start = end = -1
    for part in parts:
        found = source.find(part, max(end, 0))
        if found < 0:
            return quote
        start = found if start < 0 else start
        end = found + len(part)
    return source[start:end]


class EvidenceChecker:
    def __init__(self, contract: ParseResult):
        self.clauses = {c.id: c for c in contract.clauses}
        self._text = {c.id: normalize(c.text) for c in contract.clauses}

    def lineage(self, clause_id: str) -> list[str]:
        found: list[str] = []
        current: str | None = clause_id
        while current is not None and current in self.clauses and current not in found:
            found.append(current)
            current = self.clauses[current].parent_id
        return found

    def problem(self, evidence: Evidence) -> str | None:
        clause = self.clauses.get(evidence.clause_id)
        if clause is None:
            return f"Evidence cites unknown clause {evidence.clause_id}."
        if not set(evidence.sources) <= set(clause.sources):
            return f"Evidence cites source references outside clause {clause.id}."
        quote = normalize(evidence.quote)
        if not quote or not re.search(rf"(?<!\w){re.escape(quote)}(?!\w)", self._text[clause.id]):
            return f"The quoted text does not appear in clause {clause.id}."
        return None

    def check(self, claim: Fact | Obligation, clause_id: str) -> tuple[list[Evidence], str | None]:
        """Return matching evidence and the first problem. Any problem disqualifies the claim."""
        if not claim.evidence:
            return [], "No supporting quotation was supplied."
        valid = [e for e in claim.evidence if self.problem(e) is None]
        problem = next((p for e in claim.evidence if (p := self.problem(e))), None)
        if problem:
            return valid, problem
        if not any(e.clause_id in self.lineage(clause_id) for e in valid):
            return valid, "No evidence comes from this clause or its parent sections."
        if isinstance(claim, Fact) and isinstance(claim.value, NumberValue):
            if not any(stated_in(claim.value, normalize(e.quote)) for e in valid):
                return valid, "The quoted text does not state the supplied value and unit."
            # A short quote can hide "shall not be limited to" just before the amount.
            if claim.value.unit in FEE_MONTHS and not claim.value.unlimited and any(
                    UNCAPPED.search(self._text[e.clause_id]) for e in valid):
                return valid, "The clause also contains uncapped wording that the quotation omits."
        elif not any(len(normalize(e.quote)) >= 10 for e in valid):
            return valid, "The quotation is too short to support this claim."
        return valid, None

    def context_matches(self, facts: ClauseFacts) -> bool:
        clause = self.clauses[facts.clause_id]
        return (facts.section == clause.section and facts.text_status == clause.text_status
                and facts.revisions == clause.revisions)
