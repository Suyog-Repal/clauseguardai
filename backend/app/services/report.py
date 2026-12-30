"""Lay out a review report once, so that the PDF and DOCX always say the same."""
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal

from app.schemas.contract import ParseResult
from app.schemas.evaluation import PolicyStatus
from app.schemas.review import Finding, Recommendation
from app.services.decisions import Decisions, needs_decision
from app.services.revise import Result, changes

Style = Literal["plain", "strong", "muted", "del", "ins"]
Run = tuple[str, Style]
NOTICE = ("AI-assisted review. Reviewer decisions were recorded in a session without sign-in, so names are not "
          "verified. This is not legal advice, and nothing here is a legal approval.")
STATUS = {"COMPLIANT": "Compliant", "VIOLATION": "Violation", "NEEDS_REVIEW": "Needs review",
          "NOT_APPLICABLE": "Not applicable", "NOT_EVALUATED": "Not evaluated"}
DISPOSITION = {"verified_suggestion": "Verified suggestion (passed automated checks, not an approval)",
               "review_required": "Needs further review", "withheld": "Wording withheld",
               "clarification": "Question for a reviewer"}
ACTION = {"accept": "Accepted", "edit": "Accepted with reviewer's wording", "reject": "Rejected",
          "defer": "Deferred", None: "Pending: no decision recorded"}


@dataclass
class Block:
    kind: Literal["title", "heading", "finding", "label", "text", "contract", "bullets", "table", "alert"]
    runs: list[Run] = field(default_factory=list)
    items: list[str] = field(default_factory=list)
    rows: list[tuple[str, ...]] = field(default_factory=list)
    header: bool = False


def text(kind: str, *parts: str | Run) -> Block:
    return Block(kind, [p if isinstance(p, tuple) else (p, "plain") for p in parts])  # type: ignore[arg-type]


def moment(value: datetime | None) -> str:
    return value.astimezone(UTC).strftime("%d %b %Y, %H:%M UTC") if value else ""


def difference(before: str, after: str) -> list[Run]:
    runs: list[Run] = []
    at = 0
    for start, end, new in changes(before, after):
        runs += [(before[at:start], "plain"), (before[start:end], "del"), (new, "ins")]
        at = end
    return [(t, s) for t, s in [*runs, (before[at:], "plain")] if t]


def counts(decisions: Decisions) -> dict[str, int]:
    open_ = [f for f in decisions.report.findings if needs_decision(f, decisions.drafts.get(f.id))]
    actions = [decisions.action(f.id) for f in open_]
    kept = sum(decisions.action(f.id) == "reject" and f.id not in decisions.drafts for f in open_)
    return {"Accepted": actions.count("accept"), "Accepted with edits": actions.count("edit"),
            "Rejected": actions.count("reject") - kept, "Kept as is": kept, "Deferred": actions.count("defer"),
            "Pending": actions.count(None),
            "Escalated": sum(f.requires_human_review for f in decisions.report.findings)}


def risks(decisions: Decisions, contract: ParseResult, result: Result) -> list[str]:
    """Everything still open. A rejected fix leaves its violation in the contract."""
    report = decisions.report
    found = [r.message for r in report.incomplete_reasons]
    for f in report.findings:
        action, draft = decisions.action(f.id), decisions.drafts.get(f.id)
        if not needs_decision(f, draft):
            continue
        if action == "reject" and not draft and f.status == PolicyStatus.COMPLIANT:
            continue  # a person checked it and kept compliant wording
        state = {"reject": "the suggestion was rejected" if draft else "the wording was kept as is", "defer": "the decision was deferred",
                 None: "no decision was recorded"}.get(action)
        if state:
            found.append(f"{f.title} ({f.rule_id}): {STATUS[f.status].lower()}, and {state}.")
            continue
        if reason := result.reason(f.id):
            found.append(f"{f.title} ({f.rule_id}): approved, but not in the revised contract. {reason}")
        if action == "edit":
            found.append(f"{f.title} ({f.rule_id}): the reviewer's wording was not checked against the policy.")
        elif draft and (open_checks := [c.message for c in draft.checks if c.outcome != "passed"]):
            found.append(f"{f.title} ({f.rule_id}): accepted with open checks. " + " ".join(open_checks))
    by_clause: dict[str, list[Recommendation]] = {}
    for draft in report.recommendations:
        if draft.proposed_text:
            by_clause.setdefault(draft.clause_id, []).append(draft)
    titles = {f.id: f.title for f in report.findings}
    for drafts in by_clause.values():
        actions = [decisions.action(d.finding_id) for d in drafts]
        if len(drafts) > 1 and "accept" in actions and set(actions) != {"accept"}:
            found.append("Edits to one clause were checked together, but only some were accepted: "
                         + ", ".join(titles[d.finding_id] for d in drafts) + ".")
    found += [f"{c.title}: " + ("no clause was found." if c.state == "no_clause_found" else "not known, because parts were not read.")
              for c in report.coverage if c.state != "evaluated"]
    found += [w.message for w in report.warnings if w.code in ("instruction_like_text", "possible_missed_clause")]
    found += [w.message for w in contract.warnings if w.code in ("tracked_changes", "removed_text", "hidden_text")]
    return list(dict.fromkeys(found))


def finding_blocks(f: Finding, decisions: Decisions, result: Result, sources: dict[str, str]) -> list[Block]:
    draft, entry = decisions.drafts.get(f.id), decisions.entries.get(f.id)
    where = f" · Position {sources[f.clause_id]}" if f.clause_id in sources else ""
    blocks = [text("finding", f.title),
              text("text", (STATUS[f.status], "strong"), (f" · {f.rule_id}{where}", "muted")),
              text("text", f.explanation),
              Block("table", rows=[
                  ("Policy", f.expected), ("Contract", f.observed or "Not established"),
                  ("Risk", (f.severity or "none").capitalize()), ("Confidence", f.confidence.level.capitalize()),
                  ("Escalated", "Yes" if f.requires_human_review else "No")])]
    if f.escalation_reasons:
        blocks += [text("label", "Why a person must review this"),
                   Block("bullets", items=[r.message for r in f.escalation_reasons])]
    if f.confidence.reasons:
        blocks += [text("label", "Basis for confidence"),
                   Block("bullets", items=[r.message for r in f.confidence.reasons])]
    blocks.append(text("label", f"Evidence ({f.evidence_status})"))
    blocks += [text("contract", f"“{e.quote}”") for e in f.evidence] or [text("text", ("No quotation supports this result.", "muted"))]
    if draft:
        blocks += [text("label", "AI suggestion"), text("text", (DISPOSITION[draft.disposition], "strong"))]
        if draft.withheld_reason:
            blocks.append(text("text", f"Why it was withheld: {draft.withheld_reason}"))
        if draft.original_text and draft.proposed_text:
            blocks.append(Block("contract", difference(draft.original_text, draft.proposed_text)))
        blocks.append(text("text", f"{draft.explanation} {draft.business_rationale}".strip()))
        notes = [c.message for c in draft.checks if c.outcome != "passed" and c.message != draft.withheld_reason]
        if items := list(dict.fromkeys([*notes, *draft.unresolved_issues, *(f"Assumption: {a}" for a in draft.assumptions)])):
            blocks.append(Block("bullets", items=items))
    if needs_decision(f, draft) or entry:
        action = entry.action if entry else None
        blocks += [text("label", "Reviewer decision"),
                   text("text", ("Reviewed: wording kept as is" if action == "reject" and not draft else ACTION[action], "strong"), (f" · {moment(entry.decided_at)}" if entry and entry.decided_at and action else "", "muted"))]
        if action == "edit" and entry and entry.text and draft and draft.original_text:
            blocks.append(Block("contract", difference(draft.original_text, entry.text.strip())))
        if action in ("accept", "edit"):
            reason = result.reason(f.id)
            blocks.append(text("text", f"Not included in the revised contract: {reason}" if reason
                               else "Can be included in the revised contract."))
        if entry and entry.note.strip():
            blocks.append(text("text", ("Note: ", "strong"), entry.note.strip()))
    return blocks


def build(decisions: Decisions, contract: ParseResult, result: Result, reviewer: str, now: datetime) -> list[Block]:
    report = decisions.report
    blocks = [text("title", "Contract review report"), text("text", (report.metadata.filename, "strong"))]
    if report.status == "incomplete":
        blocks.append(text("alert", ("This review is incomplete. ", "strong"),
                           "Parts of the contract were not assessed, so this report cannot support a decision to sign."))
    blocks += [text("text", (NOTICE, "muted")), text("heading", "Contract details"), Block("table", rows=[
        ("Document", report.metadata.filename),
        ("Size", f"{max(1, round(report.metadata.size_bytes / 1024))} KB, {report.metadata.clause_count} clauses"),
        ("Playbook", f"{report.playbook_id}, version {report.playbook_version}"),
        ("AI model", report.model), ("Review status", report.status.capitalize()),
        ("Reviewer", f"{reviewer.strip()} (self-entered)" if reviewer.strip() else "Not stated"),
        ("Report created", moment(now))])]
    summary = counts(decisions)
    blocks += [text("heading", "Summary"), text("text", report.conclusion),
               Block("table", header=True, rows=[tuple(summary), tuple(str(n) for n in summary.values())])]
    open_ = risks(decisions, contract, result)
    blocks += [text("heading", "Unresolved risks"), Block("bullets", items=open_) if open_ else
               text("text", "No open points were recorded. This is not a legal approval.")]
    blocks.append(text("heading", "Findings"))
    if not report.findings:
        blocks.append(text("text", "No clause was matched to a policy. This is not a sign of compliance."))
    sources = {c.id: c.sources[0] for c in contract.clauses}
    order = [PolicyStatus.VIOLATION, PolicyStatus.NEEDS_REVIEW, PolicyStatus.NOT_EVALUATED,
             PolicyStatus.COMPLIANT, PolicyStatus.NOT_APPLICABLE]
    for f in sorted(report.findings, key=lambda f: order.index(f.status)):
        blocks += finding_blocks(f, decisions, result, sources)
    blocks += [text("heading", "Policy coverage"), Block("table", header=True, rows=[("Policy", "Result"), *(
        (c.title, ", ".join(STATUS[s] for s in c.statuses) if c.state == "evaluated"
         else "No clause found" if c.state == "no_clause_found" else "Unknown: parts were not read")
        for c in report.coverage)])]
    return blocks
