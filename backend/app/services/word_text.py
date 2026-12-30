"""Read ordered paragraphs and tracked changes from WordprocessingML."""
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import NamedTuple

from docx.oxml.ns import qn
from lxml import etree

from app.schemas.contract import Revision

MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
SPECIAL = {qn("w:tab"): "\t", qn("w:br"): "\n", qn("w:cr"): "\n",
           qn("w:noBreakHyphen"): "\u2011", qn("w:softHyphen"): "\u00ad"}
KINDS = {qn("w:ins"): "insertion", qn("w:del"): "deletion",
         qn("w:moveTo"): "move_to", qn("w:moveFrom"): "move_from",
         qn("w:cellIns"): "insertion", qn("w:cellDel"): "deletion"}
REMOVED = {"deletion", "move_from"}


class Mark(NamedTuple):
    kind: str
    element: etree._Element


@dataclass
class Paragraph:
    element: etree._Element  # supplies style and list properties
    text: str
    sources: list[str]
    revisions: list[Revision] = field(default_factory=list)


def value(node: etree._Element, path: str) -> str:
    for token in path.split("/"):
        child = node.find(qn("w:" + token))
        if child is None:
            return ""
        node = child
    return node.get(qn("w:val"), "")


def content(node: etree._Element) -> list[etree._Element]:
    """Children to read. AlternateContent holds equivalent copies, so pick one."""
    if node.tag != MC + "AlternateContent":
        return list(node)
    options = list(node)
    return [next((o for o in options if next(o.iter(qn("w:t")), None) is not None),
                 options[0])] if options else []


def enter(node: etree._Element, mark: Mark | None) -> Mark | None:
    """Apply a revision wrapper. Text inserted and then deleted stays deleted."""
    if node.tag not in KINDS or (mark and mark.kind in REMOVED):
        return mark
    return Mark(KINDS[node.tag], node)


def property_mark(node: etree._Element, path: str, mark: Mark | None) -> Mark | None:
    """Read row, cell or paragraph-mark revisions stored as property children."""
    for token in path.split("/"):
        child = node.find(qn("w:" + token))
        if child is None:
            return mark
        node = child
    for child in node:
        mark = enter(child, mark)
    return mark


def runs(node: etree._Element, mark: Mark | None,
         boxes: list[tuple[etree._Element, Mark | None]]) -> Iterator[tuple[str, Mark | None]]:
    for child in content(node):
        tag = child.tag
        if tag == qn("w:txbxContent"):
            boxes.append((child, mark))  # separate paragraphs, not part of this sentence
        elif tag == qn("w:t"):
            yield child.text or "", mark
        elif tag == qn("w:delText"):
            yield child.text or "", mark if mark and mark.kind in REMOVED else Mark("deletion", child)
        # A tab in paragraph properties defines a tab stop, not a text character.
        elif tag in SPECIAL and node.tag == qn("w:r"):
            yield SPECIAL[tag], mark
        elif tag not in {qn("w:pPr"), qn("w:rPr")}:
            yield from runs(child, enter(child, mark), boxes)


def revision(mark: Mark, text: str, source: str, kind: str | None = None) -> Revision:
    def attribute(name: str) -> str | None:
        return (mark.element.get(qn("w:" + name)) or "")[:255] or None

    return Revision.model_validate({
        "kind": kind or mark.kind, "text": text, "source": source,
        "revision_id": attribute("id"), "author": attribute("author"), "date": attribute("date"),
    })


def read(p: etree._Element, source: str, mark: Mark | None,
         boxes: list[tuple[etree._Element, Mark | None]]) -> Paragraph:
    result = Paragraph(p, "", [source])
    last: Mark | None = None
    for text, current in runs(p, mark, boxes):
        if current is None or current.kind not in REMOVED:
            result.text += text
        if current is not None:
            if last is not None and last.element is current.element:
                result.revisions[-1].text += text
            else:
                result.revisions.append(revision(current, text, source))
        last = current
    return result


def paragraphs(node: etree._Element, prefix: str = "",
               mark: Mark | None = None) -> Iterator[Paragraph]:
    """Yield proposed-final paragraphs in order, walking each physical cell once."""
    labels = {qn("w:p"): "P", qn("w:tbl"): "T", qn("w:tr"): "R", qn("w:tc"): "C"}
    counts: dict[str, int] = {}
    pending: Paragraph | None = None
    for child in content(node):
        label = labels.get(child.tag, "B")
        counts[label] = counts.get(label, 0) + 1
        ref = f"{prefix}{label}{counts[label]}"
        if label != "P":
            if not len(child):
                continue
            if pending:
                yield pending
                pending = None
            inner = enter(child, mark)
            inner = property_mark(child, {"R": "trPr", "C": "tcPr"}[label], inner) \
                if label in "RC" else inner
            yield from paragraphs(child, ref + ".", inner)
            continue
        boxes: list[tuple[etree._Element, Mark | None]] = []
        current = read(child, ref, mark, boxes)
        if pending:
            pending.element = child
            pending.text += current.text
            pending.sources.append(ref)
            pending.revisions += current.revisions
            current = pending
            pending = None
        end = property_mark(child, "pPr/rPr", None)
        if end and current.text.strip():
            joined = end.kind in REMOVED
            current.revisions.append(revision(
                end, "", ref, "paragraph_joined" if joined else "paragraph_inserted"))
            if joined:
                pending = current  # a deleted paragraph mark joins the next paragraph
        if not pending:
            # A fully removed paragraph leaves no blank line in the proposed text.
            if current.text.strip() or not end or end.kind not in REMOVED \
                    or any(r.text.strip() for r in current.revisions):
                yield current
        for i, (box, box_mark) in enumerate(boxes, 1):
            yield from paragraphs(box, f"{ref}.X{i}.", box_mark)
    if pending:
        yield pending
