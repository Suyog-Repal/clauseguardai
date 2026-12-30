"""Write approved wording into a copy of the original DOCX, or explain why not.

Only the words that change are touched, inside their existing runs, so formatting
stays as it was. Every other part of the package is copied unchanged.
"""
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from io import BytesIO
from zipfile import ZipFile, ZipInfo

from docx.oxml.ns import qn
from lxml import etree

from app.guardrails.docx import MAIN, read_package
from app.guardrails.evidence import QUOTES
from app.guardrails.recommendations import Span, locate
from app.schemas.contract import Clause, ParseResult
from app.schemas.export import ExportError, Withheld
from app.services.decisions import Approved
from app.services.word_text import SPECIAL, Paragraph, content, paragraphs

# Objects that would lose their place if the words around them were replaced.
ANCHORED = {qn("w:" + n) for n in ("footnoteReference", "endnoteReference", "drawing", "pict", "object",
                                   "sym", "fldChar", "instrText", "ptab", "tab", "br", "cr")}
Op = tuple[int, int, str]


class Unsafe(Exception):
    """A change that cannot be placed safely. The message is shown to the reviewer."""


@dataclass
class Result:
    data: bytes | None
    applied: list[str] = field(default_factory=list)
    withheld: list[Withheld] = field(default_factory=list)

    def reason(self, finding_id: str) -> str | None:
        return next((w.reason for w in self.withheld if w.finding_id == finding_id), None)


def tokens(text: str) -> list[str]:
    return re.findall(r"\s+|\w+|[^\w\s]", text)


def _same(token: str) -> str:
    """Spacing and typography are not changes, so the original's are kept."""
    return " " if token.isspace() else token.translate(QUOTES)


def changes(before: str, after: str) -> list[Op]:
    """Smallest word-level edits, as offsets into the original text."""
    a, b = tokens(before), tokens(after)
    offsets = [0]
    for token in a:
        offsets.append(offsets[-1] + len(token))
    matcher = SequenceMatcher(None, [_same(t) for t in a], [_same(t) for t in b], autojunk=False)
    return [(offsets[i], offsets[j], "".join(b[k:m]))
            for tag, i, j, k, m in matcher.get_opcodes() if tag != "equal"]


def characters(node: etree._Element) -> Iterator[tuple[str, etree._Element]]:
    """Each visible character with the element that holds it. Mirrors word_text.runs."""
    for child in content(node):
        if child.tag == qn("w:t"):
            yield from ((c, child) for c in child.text or "")
        elif child.tag in SPECIAL and node.tag == qn("w:r"):
            yield SPECIAL[child.tag], child
        elif child.tag not in {qn("w:pPr"), qn("w:rPr"), qn("w:txbxContent"), qn("w:delText")}:
            yield from characters(child)


def in_fields(body: etree._Element) -> set[etree._Element]:
    """Text that Word generates and would overwrite, such as cross-references."""
    depth, found = 0, set()
    for node in body.iter(qn("w:fldChar"), qn("w:t")):
        if node.tag == qn("w:t"):
            if depth:
                found.add(node)
        else:
            depth += {"begin": 1, "end": -1}.get(node.get(qn("w:fldCharType"), ""), 0)
    return found


class Editor:
    def __init__(self, body: etree._Element, contract: ParseResult):
        self.paragraphs: dict[str, Paragraph] = {}
        for item in paragraphs(body):
            for source in item.sources:
                self.paragraphs[source] = item
        self.fields = in_fields(body)
        self.clauses = {c.id: c for c in contract.clauses}
        self.cells: dict[str, tuple[list[etree._Element], list[str]]] = {}

    def place(self, change: Approved) -> tuple[Clause, Span]:
        clause = self.clauses.get(change.finding.clause_id or "")
        if clause is None:
            raise Unsafe("The finding is not linked to a clause.")
        if clause.revisions:
            raise Unsafe("The clause has unresolved tracked changes. Settle them in Word first.")
        spans = locate(change.original, clause.text)
        if len(spans) != 1:
            raise Unsafe("The original wording could not be matched to exactly one place in the clause.")
        return clause, spans[0]

    def plan(self, change: Approved) -> tuple[str, list[Op]]:
        """Return the paragraph to edit and its operations, or refuse."""
        clause, (start, end) = self.place(change)
        base = 0
        for source in clause.sources:
            paragraph = self.paragraphs.get(source)
            if paragraph is None or not clause.text.startswith(paragraph.text, base):
                raise Unsafe("The clause could not be matched to the original document.")
            if start < base + len(paragraph.text) or source == clause.sources[-1]:
                break
            base += len(paragraph.text) + 1
        if start < base or end > base + len(paragraph.text):
            raise Unsafe("The wording runs across more than one paragraph.")
        if ".X" in source:
            raise Unsafe("The wording is inside a text box.")
        if any(a.tag in (qn("w:sdt"), qn("w:customXml")) for a in paragraph.element.iterancestors()):
            raise Unsafe("The wording is inside a form or content control.")
        nodes = self._cells(source, paragraph)[0]
        ops = [(start - base + a, start - base + b, text)
               for a, b, text in changes(clause.text[start:end], change.text)]
        if not ops:
            raise Unsafe("The approved wording is the same as the original.")
        for a, b, _ in ops:
            self._check(paragraph, nodes, a, b)
        return source, ops

    def _cells(self, source: str, paragraph: Paragraph) -> tuple[list[etree._Element], list[str]]:
        if source not in self.cells:
            found = list(characters(paragraph.element))
            if "".join(c for c, _ in found) != paragraph.text:
                raise Unsafe("The paragraph has content that cannot be edited safely.")
            self.cells[source] = [n for _, n in found], [c for c, _ in found]
        return self.cells[source]

    def _check(self, paragraph: Paragraph, nodes: list[etree._Element], a: int, b: int) -> None:
        touched = nodes[a:b] or nodes[max(0, a - 1):a + 1]
        for node in touched:
            run = node.getparent()
            if node.tag != qn("w:t"):
                raise Unsafe("The change touches a tab, line break or special character.")
            if node in self.fields or run is None or run.getparent() is not paragraph.element:
                raise Unsafe("The change touches a link, field or other special content.")
        if touched[0] is not touched[-1]:
            inside = False
            for node in paragraph.element.iter():
                if node is touched[0]:
                    inside = True
                elif node is touched[-1]:
                    break
                elif inside and node.tag in ANCHORED:
                    raise Unsafe("The change would remove a note, image or field.")

    def apply(self, source: str, ops: list[Op]) -> None:
        cells = self.cells[source][1]
        for a, b, text in ops:
            if a < b:  # new words take the formatting of the first word they replace
                cells[a:b] = [text, *[""] * (b - a - 1)]
            elif a:
                cells[a - 1] += text
            else:
                cells[0] = text + cells[0]

    def write(self, changed: set[str]) -> None:
        for source in changed:
            nodes, cells = self.cells[source]
            texts: dict[etree._Element, list[str]] = {}
            for node, cell in zip(nodes, cells, strict=True):
                if node.tag == qn("w:t"):
                    texts.setdefault(node, []).append(cell)
            for node, parts in texts.items():
                if (text := "".join(parts)) != node.text:
                    node.text = text
                    node.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")


def overlapping(editor: Editor, approved: list[Approved]) -> dict[str, str]:
    """Edits that claim the same words. Neither is applied: a person must choose."""
    placed: list[tuple[str, Span, Approved]] = []
    for change in approved:
        try:
            clause, span = editor.place(change)
        except Unsafe:
            continue
        placed.append((clause.id, span, change))
    found: dict[str, str] = {}
    for i, (clause_id, (a, b), change) in enumerate(placed):
        for j, (other_id, (c, d), other) in enumerate(placed):
            if i != j and clause_id == other_id and a < d and c < b:
                found[change.finding.id] = f"It changes the same words as “{other.finding.title}”. Keep only one."
    return found


def revise(data: bytes, contract: ParseResult, approved: list[Approved]) -> Result:
    """Apply what is safe. The input must already have passed read_package."""
    result = Result(None)

    def withhold(change: Approved, reason: str) -> None:
        result.withheld.append(Withheld(finding_id=change.finding.id, title=change.finding.title, reason=reason))

    with ZipFile(BytesIO(data)) as package:
        entries: list[tuple[ZipInfo, bytes]] = [(e, package.read(e)) for e in package.infolist()]
        comment = package.comment
    if any(e.filename.lower().startswith("_xmlsignatures/") for e, _ in entries):
        for change in approved:
            withhold(change, "The document is digitally signed. Editing it would break the signature.")
        return result
    raw = next(payload for e, payload in entries if e.filename == MAIN)
    parser = etree.XMLParser(load_dtd=False, resolve_entities=False, no_network=True, huge_tree=False)
    root = etree.fromstring(raw, parser)
    body = root.find(qn("w:body"))
    editor = Editor(body, contract)
    before = [(p.sources, p.text, p.revisions) for p in paragraphs(body)]
    clashes = overlapping(editor, approved)
    changed: set[str] = set()
    for change in approved:
        try:
            if reason := clashes.get(change.finding.id):
                raise Unsafe(reason)
            source, ops = editor.plan(change)
        except Unsafe as exc:
            withhold(change, str(exc))
            continue
        editor.apply(source, ops)
        changed.add(source)
        result.applied.append(change.finding.id)
    if not changed:
        return result
    editor.write(changed)
    info = root.getroottree().docinfo
    document = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=info.standalone)
    buffer = BytesIO()
    with ZipFile(buffer, "w") as package:
        package.comment = comment
        for entry, payload in entries:
            package.writestr(entry, document if entry.filename == MAIN else payload, entry.compress_type)
    result.data = buffer.getvalue()

    # Read the finished file back. Release it only if exactly the approved words changed.
    expected = [(s, "".join(editor.cells[s[0]][1]) if s[0] in changed else t, r) for s, t, r in before]
    if [(p.sources, p.text, p.revisions) for p in paragraphs(read_package(result.data)[0])] != expected:
        raise ExportError("export_failed", 500)
    return result
