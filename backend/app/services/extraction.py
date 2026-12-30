import re

from docx.oxml.ns import qn
from lxml import etree

from app.guardrails.docx import read_package
from app.schemas.contract import (
    Clause, ContractMetadata, ExtractionWarning, ParseError, ParseResult, RemovedText,
)
from app.services.structure import Entry, Outline, Styles, find_marker
from app.services.word_text import paragraphs, value

# Content whose wording or tracked changes the extractor cannot fully represent.
COMPLEX = {qn("w:" + name) for name in (
    "drawing", "pict", "fldChar", "altChunk", "txbxContent", "sym", "rPrChange", "pPrChange",
    "numberingChange", "cellMerge", "tblPrChange", "trPrChange", "tcPrChange", "sectPrChange")}


def hidden(run: etree._Element) -> bool:
    """Text with hidden formatting or a size of 2 points or less (w:sz counts half-points)."""
    props = run.find(qn("w:rPr"))
    if props is None or not "".join(t.text or "" for t in run.iter(qn("w:t"))).strip():
        return False
    vanish, size = props.find(qn("w:vanish")), value(props, "sz")
    return (vanish is not None and vanish.get(qn("w:val"), "1") not in ("0", "false")) \
        or (size.isdigit() and int(size) <= 4)


def extract(data: bytes, filename: str) -> ParseResult:
    body, style_root, extra = read_package(data)
    styles = Styles(style_root)
    outline = Outline()
    clauses: list[Clause] = []
    removed: list[RemovedText] = []
    warnings: list[ExtractionWarning] = []
    previous: Clause | None = None  # main-flow text only, excluding text boxes
    ambiguous: str | None = None
    auto = False
    gap = False
    length = 0
    for item in paragraphs(body):
        source, text = item.sources[0], item.text
        length += len(text) + sum(len(r.text) for r in item.revisions)
        if length > 1_000_000 or len(clauses) + len(removed) >= 5000:
            raise ParseError("archive_limit")
        boxed = ".X" in source
        gone = not text.strip()
        if gone:
            text = "".join(r.text for r in item.revisions)
            if not text.strip():
                gap = gap or not boxed
                continue
        num, depth = styles.list_info(item.element)
        marker = find_marker(text)
        heading = styles.heading_level(value(item.element, "pPr/pStyle"))
        level = 0
        if re.search(r"(?:^|\.)T\d+\.", source):
            kind = "table"
        elif heading is not None:
            kind, level = "heading", heading
        elif marker:
            kind, level = "heading" if marker.article else "numbered", marker.level
        elif num:
            kind, level = "numbered", int(depth) if re.fullmatch("[0-8]", depth) else 0
        elif not gone and not boxed and not gap and previous \
                and previous.kind in ("heading", "numbered"):
            previous.text += "\n" + text
            previous.sources += item.sources
            previous.revisions += item.revisions
            ambiguous = ambiguous or previous.id
            continue
        else:
            kind = "unclassified"

        entry: Entry | None = None
        if kind in ("heading", "numbered") and not boxed:
            entry = outline.entry(f"cl-{source}", text, kind, level, marker)
            ancestors = outline.ancestors(entry)
        else:
            ancestors = outline.container()
        parent_id = ancestors[-1].id if ancestors else None
        section = [a.label for a in ancestors]
        if gone:
            # Keep struck paragraphs visible: a deleted safeguard is itself a finding.
            removed.append(RemovedText(source=source, parent_id=parent_id, section=section,
                                       revisions=item.revisions))
            continue
        clause = Clause(id=f"cl-{source}", sources=item.sources, text=text, kind=kind,
                        level=level, parent_id=parent_id, section=section,
                        revisions=item.revisions)
        clauses.append(clause)
        if entry:
            outline.open(entry, ancestors)
        if kind == "unclassified":
            ambiguous = ambiguous or clause.id
        auto = auto or bool(num and not marker)
        if not boxed:
            previous = clause
            gap = False

    if not clauses:
        raise ParseError("empty_document")
    revised = next((c.id for c in clauses if c.revisions), None)
    if revised:
        warnings.append(ExtractionWarning(code="tracked_changes",
            message="Unresolved tracked changes found. Affected clauses show the proposed final text, which has not been accepted, and require human review.",
            clause_id=revised))
    if removed:
        warnings.append(ExtractionWarning(code="removed_text",
            message="Tracked changes remove or move entire paragraphs. Review the removed text listed below."))
    if not any(c.kind == "heading" for c in clauses):
        warnings.append(ExtractionWarning(code="no_headings",
            message="No headings found. Check the outline against the original."))
    if ambiguous:
        warnings.append(ExtractionWarning(code="ambiguous_boundaries",
            message="Unmarked paragraphs were kept separately or joined to the preceding heading or numbered clause. Check these boundaries.",
            clause_id=ambiguous))
    if auto:
        warnings.append(ExtractionWarning(code="automatic_numbering",
            message="Word list items are preserved. Generated list labels are not reproduced."))
    if any(hidden(run) for run in body.iter(qn("w:r"))):
        warnings.append(ExtractionWarning(code="hidden_text",
            message="The document contains hidden or unreadably small text. It is included below and may not be visible in Word."))
    if extra or any(node.tag in COMPLEX for node in body.iter()):
        warnings.append(ExtractionWarning(code="complex_content",
            message="Compare with the original. Formatting revisions, fields, drawings, notes and headers or footers may be incomplete."))
    return ParseResult(metadata=ContractMetadata(filename=filename, size_bytes=len(data),
                       clause_count=len(clauses)), clauses=clauses, removed=removed,
                       warnings=warnings)
