"""Compare an edit with the wording it replaces and the clause it produces."""
import re
from typing import NamedTuple

from app.guardrails.parties import JOINT, MODAL, ROLES, Parties

PLACEHOLDER = re.compile(r"\[[^\]]+\]|_{3,}|<[^<>]{2,60}>|\bT\.?B\.?[DC]\b|\bto be (?:determined|confirmed|agreed)\b|\bX{2,}\b", re.I)
SENTENCE = re.compile(r"(?<=[.;])\s+(?=[A-Z(])")
TRIGGER = re.compile(r"\b(?:arising\s+(?:out\s+of|from|under)|resulting\s+from|caused\s+by|relat(?:ing|ed)\s+to"
                     r"|in\s+connection\s+with|due\s+to|based\s+on)\s+(.+?)(?=[.;]|$)", re.I | re.S)
LOSSES = ("claim", "damage", "liabilit", "expense", "loss", "cost", "fine", "penalt", "judgment", "settlement")
COVER = ("indemnif", "defend", "hold harmless")


class Duty(NamedTuple):
    subject: str
    verb: str
    negated: bool
    permission: bool


def duties(text: str, parties: Parties) -> dict[Duty, tuple[int, int]]:
    """Find "<party> shall [not] <verb>" statements and where they appear."""
    who = "|".join([JOINT, *(re.escape(t) for t in sorted(
        {*ROLES, *parties.organization, *parties.counterparty}, key=len, reverse=True))])
    found: dict[Duty, tuple[int, int]] = {}
    for m in re.finditer(rf"\b({who})\s+({MODAL})\s+(not\s+|have\s+no\s+)?(?:be\s+)?(\w+)", text, re.I):
        subject = " ".join(m[1].lower().split())
        negated = bool(m[3]) != subject.startswith("neither")
        found.setdefault(Duty(subject, m[4].lower(), negated, m[2].lower() == "may"), m.span())
    return found


def placeholders(text: str) -> list[str]:
    return list(dict.fromkeys(m[0] for m in PLACEHOLDER.finditer(text)))


def foreign_roles(proposed: str, contract: str) -> list[str]:
    """Party names such as Licensor that this contract never uses."""
    return [r for r in ROLES if re.search(rf"\b{r}\b", proposed, re.I)
            and re.search(rf"\b{r}\b", proposed, re.I)[0][0].isupper()  # type: ignore[index]
            and not re.search(rf"\b{r}\b", contract, re.I)]


def changed_duties(original: str, proposed: str, disputed: list[str],
                   parties: Parties) -> tuple[list[str], list[str]]:
    """Return duties reversed by the edit, and duties it drops or adds.

    Wording quoted as evidence for the finding is what the edit is meant to
    change, so it is not counted as an unintended change.
    """
    before, after = duties(original, parties), duties(proposed, parties)
    intended = [m.span() for q in disputed for m in re.finditer(re.escape(q), original)]
    kept = {(d.subject, d.verb) for d in after}
    reversed_, moved = [], []
    for duty, (start, end) in before.items():
        if any(a <= start and end <= b for a, b in intended):
            continue
        name = f"{duty.subject} {'may' if duty.permission else 'shall'}{' not' if duty.negated else ''} {duty.verb}"
        if duty._replace(negated=not duty.negated) in after and duty not in after:
            reversed_.append(name)
        elif (duty.subject, duty.verb) not in kept:
            moved.append(f"removes “{name}”")
    return reversed_, moved


def new_duties(original: str, proposed: str, parties: Parties) -> list[str]:
    """Duties the edit places on our own organization."""
    before = {(d.subject, d.verb) for d in duties(original, parties)}
    return [f"adds “{d.subject} shall {d.verb}”" for d in duties(proposed, parties)
            if d.subject in parties.organization and not d.permission and not d.negated
            and (d.subject, d.verb) not in before]


def contradictions(before: str, after: str, parties: Parties) -> list[str]:
    """Duties that the finished clause both imposes and denies, where the original did not."""
    def both(text: str) -> set[tuple[str, str]]:
        found = [d for d in duties(text, parties) if not d.permission]
        return {(d.subject, d.verb) for d in found if d._replace(negated=not d.negated) in found}

    return [f"{s} shall and shall not {v}" for s, v in sorted(both(after) - both(before))]


def _scope(text: str, side: str, parties: Parties) -> tuple[set[str], set[str], str] | None:
    """What one party's indemnity covers: protections, losses and trigger."""
    for sentence in SENTENCE.split(text):
        if "indemnif" in sentence.lower() and side in parties.subjects(sentence) \
                and not re.search(r"\b(?:not|no)\b[^.]{0,40}indemnif", sentence, re.I):
            low = sentence.lower()
            match = TRIGGER.search(sentence)
            trigger = " ".join(match[1].split()) if match else ""
            return {c for c in COVER if c in low}, {x for x in LOSSES if x in low}, trigger
    return None


def _mirror(trigger: str, side: str, parties: Parties) -> str:
    """Rewrite party names as "own" and "other" so that two duties can be compared."""
    other = "counterparty" if side == "organization" else "organization"
    text = re.sub(rf"\b(?:{parties.pattern(side)})(?:['’]s)?\b", "own", trigger.lower())
    text = re.sub(rf"\b(?:{parties.pattern(other)})(?:['’]s)?\b", "other", text)
    return re.sub(r"\b(?:its|(?:the\s+indemnifying|such|that)\s+party['’]s)\b", "own", text)


def indemnity_scope(before: str, after: str, parties: Parties) -> str | None:
    """Explain any imbalance or change in indemnity scope. None means balanced."""
    joint = _scope(after, "each_party", parties)
    ours_before = _scope(before, "organization", parties)
    if joint:
        # One shared duty is balanced, but it may still widen or narrow what we owe today.
        if ours_before and _mirror(ours_before[2], "organization", parties) != _mirror(
                joint[2], "organization", parties):
            return (f"The duty is shared equally, but its trigger changes from “{ours_before[2] or 'none stated'}” "
                    f"to “{joint[2] or 'none stated'}”. Confirm this is intended.")
        return None
    if not parties.known:
        return "The parties are not clearly defined, so the scope of each indemnity could not be compared."
    ours, theirs = _scope(after, "organization", parties), _scope(after, "counterparty", parties)
    if not ours or not theirs:
        return "The scope of both indemnities could not be found in the redrafted clause."
    differences = []
    if _mirror(ours[2], "organization", parties) != _mirror(theirs[2], "counterparty", parties):
        differences.append(f"our duty covers “{ours[2] or 'no stated trigger'}” but theirs covers “{theirs[2] or 'no stated trigger'}”")
    if ours[0] != theirs[0]:
        differences.append("only one party must indemnify, defend and hold harmless to the same extent")
    if ours[1] != theirs[1]:
        differences.append("the kinds of loss covered differ")
    return "The indemnities are mutual but not equally broad: " + "; ".join(differences) + "." if differences else None
