"""Work out who the defined terms refer to, and who a sentence is about."""
import re
from dataclasses import dataclass, field

from app.schemas.contract import ParseResult

DEFINED = re.compile(r"\((?:[^()\"“”]{0,40})[\"“]([A-Z][\w&' -]{1,40})[\"”]\s*\)")
NOT_PARTIES = {"agreement", "effective date", "services", "term", "fees", "contract", "software", "msa"}
ROLES = ("customer", "client", "buyer", "purchaser", "vendor", "supplier", "seller", "provider",
         "service provider", "licensor", "licensee", "contractor", "company")
JOINT = r"(?:each|either|both|neither)\s+(?:party|parties)|the\s+parties"
MODAL = r"shall|will|must|may|agrees?\s+to|is\s+(?:obliged|required)\s+to"


@dataclass
class Parties:
    """Terms per side. Both stay empty unless the opening settles them."""

    organization: set[str] = field(default_factory=set)
    counterparty: set[str] = field(default_factory=set)

    @property
    def known(self) -> bool:
        return bool(self.organization and self.counterparty)

    def terms(self, side: str) -> set[str]:
        return {"organization": self.organization, "counterparty": self.counterparty}.get(side, set())

    def pattern(self, side: str) -> str:
        if side == "each_party":
            return JOINT + r"|mutual(?:ly)?"
        return "|".join(re.escape(t) for t in sorted(self.terms(side), key=len, reverse=True)) or r"(?!)"

    def mentions(self, side: str, text: str) -> bool:
        return re.search(rf"\b(?:{self.pattern(side)})\b", text, re.I) is not None

    def subjects(self, text: str) -> set[str]:
        """Sides that carry a duty in active voice, such as "Vendor shall defend"."""
        return {side for side in ("organization", "counterparty", "each_party") if re.search(
            rf"\b(?:{self.pattern(side)})\s+(?:{MODAL})\b(?!\s+(?:not\s+)?be\s+(?:indemnified|defended|held))", text, re.I)}

    def role(self, kind: str, text: str) -> set[str]:
        """Sides the wording names as owner, or as the one whose liability is limited."""
        found = set()
        for side in ("organization", "counterparty", "each_party"):
            who = rf"(?:the\s+)?(?:{self.pattern(side)})"
            shapes = {
                "owner": rf"(?:owned\s+(?:solely\s+|exclusively\s+)?by|property\s+of|belongs?\s+to|vests?\s+in)\s+{who}\b"
                         rf"|\b{who}\s+(?:shall\s+|will\s+)?(?:owns?|retains?)\b",
                "liable": rf"\b{who}(?:['’]s?)?\s+(?:\w+\s+){{0,3}}liability\b|\b{who}\s+(?:\w+\s+){{0,2}}(?:be\s+|is\s+)?liable\b"
                          rf"|\bliability\s+of\s+{who}\b",
            }
            if re.search(shapes[kind], text, re.I):
                found.add(side)
        return found


def side_of(value: str) -> str | None:
    """Map a classified value such as counterparty_home to the side it names."""
    return next((s for s in ("organization", "counterparty", "each_party") if value.startswith(s)), None)


def identify(contract: ParseResult, organization: str) -> Parties:
    """Read definitions like: Acme Ltd ("Vendor") and Zycus Inc. ("Customer")."""
    parties = Parties()
    if not organization:
        return parties
    opening = " ".join(c.text for c in contract.clauses[:6])[:4000]
    between = re.search(r"\b(?:between|among)\b", opening, re.I)
    start = between.end() if between else 0
    ours: set[str] = set()
    theirs: set[str] = set()
    for match in DEFINED.finditer(opening, start):
        term = match[1].strip().lower()
        described = opening[start:match.start()]
        start = match.end()
        if term in NOT_PARTIES or term.endswith("agreement"):
            continue
        # Only a named entity right before the definition counts.
        if not re.search(r"[A-Z]", described):
            continue
        (ours if re.search(rf"\b{re.escape(organization)}\b", described, re.I) else theirs).add(term)
    # More than one term per side means the reading is a guess, so make none.
    if len(ours) == 1 and len(theirs) == 1 and ours != theirs:
        parties.organization = ours | {organization.lower()}
        parties.counterparty = theirs
    return parties
