"""Verify edits that change nothing but an amount, without another model call."""
import re

from app.schemas.contract import Clause
from app.schemas.facts import ClauseFacts, NumberValue
from app.tools.quantities import NUMBER, WORDS

LEAD = re.compile(r"\b(?:at least|not less than|no less than|a minimum of|no fewer than)\s+(?=#)", re.I)
Span = tuple[int, int]


def _shape(text: str) -> tuple[str, list[float]]:
    """Replace each amount with a mark. "thirty (30)" counts as one amount."""
    values: list[float] = []

    def mark(match: re.Match[str]) -> str:
        spoken = " ".join(w for w in re.split(r"[\s-]+", (match[2] or "").lower()) if w and w != "and")
        values.append(float(match[1].replace(",", "")) if match[1] else float(WORDS.get(spoken, -1)))
        return "#"

    marked = NUMBER.sub(mark, text)
    kept: list[float] = []
    index = 0
    for pair in re.finditer(r"#(\s*\(\s*#\s*\))?", marked):
        if pair[1]:
            if values[index] != values[index + 1]:
                return "", []  # the words and the digits disagree
            index += 1
        kept.append(values[index])
        index += 1
    marked = re.sub(r"#\s*\(\s*#\s*\)", "#", marked)
    return " ".join(LEAD.sub("", marked).lower().split()), kept


def amount_change(original: str, proposed: str) -> dict[float, float] | None:
    """Map old amounts to new ones if amounts are the only difference."""
    before, old = _shape(original)
    after, new = _shape(proposed)
    if not old or before != after or len(old) != len(new):
        return None
    changes = dict(zip(old, new, strict=True))
    return changes if all(changes[a] == b for a, b in zip(old, new, strict=True)) else None


def carry_facts(clause: Clause, redrafted: Clause, facts: ClauseFacts,
                edits: list[tuple[Span, str]]) -> ClauseFacts | None:
    """Move validated facts onto the redrafted wording. None means a fresh reading is needed.

    The results are claims like any other: the engine checks every carried quotation
    and amount against the redrafted text.
    """
    from app.guardrails.recommendations import locate

    changes = {span: amount_change(clause.text[slice(*span)], text) for span, text in edits}
    if any(c is None for c in changes.values()):
        return None

    def moved(offset: int) -> int:
        return offset + sum(len(text) - (b - a) for (a, b), text in edits if b <= offset)

    carried = facts.model_copy(deep=True)
    for claim in [*carried.facts, *carried.obligations]:
        for evidence in claim.evidence:
            if evidence.clause_id != clause.id:
                continue
            spans = locate(evidence.quote, clause.text)
            if len(spans) != 1:
                return None
            start, end = spans[0]
            for (a, b), change in changes.items():
                if a < end and start < b:
                    start, end = min(start, a), max(end, b)
                    value = getattr(claim, "value", None)
                    if isinstance(value, NumberValue) and value.amount is not None and change:
                        value.amount = change.get(value.amount, value.amount)
            evidence.quote = redrafted.text[moved(start):moved(end)]
    return carried
