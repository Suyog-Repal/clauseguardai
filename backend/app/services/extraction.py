import re
from collections.abc import Iterator

from docx.oxml.ns import qn
from lxml import etree

from app.guardrails.docx import read_package
from app.schemas.contract import (
    Clause, ContractMetadata, ExtractionWarning, ParseError, ParseResult,
)

NUMBER = re.compile(
    r"^\s*(?:(?:article|section|clause)\s+)?"
    r"(?:(\d+(?:\.\d+)*)(?:[.):]|\([a-z0-9]+\))*|"
    r"\((?:[a-z]|[ivxlcdm]+|\d+)\)|(?:[a-z]|[ivxlcdm]+)[.)])(?=\s|$)", re.I,
)
SPECIAL = {qn("w:tab"): "\t", qn("w:br"): "\n", qn("w:cr"): "\n",
           qn("w:noBreakHyphen"): "\u2011", qn("w:softHyphen"): "\u00ad"}


def value(node: etree._Element, path: str) -> str:
    for token in path.split("/"):
        child = node.find(qn("w:" + token))
        if child is None:
            return ""
        node = child
    return node.get(qn("w:val"), "")


def blocks(node: etree._Element, prefix: str = "") -> Iterator[tuple[str, etree._Element]]:
    # Walk physical cells, avoiding duplicate merged-cell proxies.
    labels = {qn("w:p"): "P", qn("w:tbl"): "T", qn("w:tr"): "R", qn("w:tc"): "C"}
    counts: dict[str, int] = {}
    for child in node:
        label = labels.get(child.tag, "B")
        counts[label] = counts.get(label, 0) + 1
        ref = f"{prefix}{label}{counts[label]}"
        if label == "P":
            yield ref, child
        elif len(child):
            yield from blocks(child, ref + ".")


def wording(p: etree._Element) -> str:
    # Include wrapped runs (content controls, tracked text, hyperlink labels).
    # A tab in paragraph properties defines a tab stop, not a text character.
    pieces: list[str] = []
    for node in p.iter():
        if node.tag in {qn("w:t"), qn("w:delText")}:
            pieces.append(node.text or "")
        elif node.tag in SPECIAL and node.getparent().tag == qn("w:r"):
            pieces.append(SPECIAL[node.tag])
    return "".join(pieces)


def extract(data: bytes, filename: str) -> ParseResult:
    body, styles, extra = read_package(data)
    style_map = {} if styles is None else {
        s.get(qn("w:styleId")): s for s in styles.iter(qn("w:style"))
    }
    clauses: list[Clause] = []
    warnings: list[ExtractionWarning] = []
    auto = False
    ambiguous = False
    gap = False
    length = 0
    for source, paragraph in blocks(body):
        text = wording(paragraph)
        if not text.strip():
            gap = True
            continue
        length += len(text)
        if length > 1_000_000 or len(clauses) >= 5000:
            raise ParseError("archive_limit")
        style_id = value(paragraph, "pPr/pStyle")
        style = style_map.get(style_id)
        style_name = value(style, "name") if style is not None else style_id
        depth = value(paragraph, "pPr/numPr/ilvl")
        num = value(paragraph, "pPr/numPr/numId")
        if style is not None:
            num = num or value(style, "pPr/numPr/numId")
            depth = depth or value(style, "pPr/numPr/ilvl")
        marker = NUMBER.match(text)
        if num and num != "0" and not marker:
            auto = True
        heading = re.fullmatch(r"(?:heading|title)\s*(\d?)", style_name, re.I)
        level = 0
        previous = clauses[-1] if clauses else None
        if re.search(r"(?:^|\.)T\d+\.", source):
            kind = "table"
        elif heading:
            kind = "heading"
            level = max(0, int(heading[1] or 1) - 1)
        elif marker:
            kind = "numbered"
            level = (marker[1].count(".") + marker[0].count("(")) if marker[1] else 1
        elif num and num != "0":
            kind = "numbered"
            level = int(depth) if re.fullmatch("[0-8]", depth) else 0
        elif previous and previous.kind in ("heading", "numbered") and not gap:
            previous.text += "\n" + text
            previous.sources.append(source)
            ambiguous = True
            continue
        else:
            kind = "unclassified"
            ambiguous = True
        clauses.append(Clause(id=f"cl-{source}", sources=[source], text=text,
                              kind=kind, level=level))
        gap = False

    if not clauses:
        raise ParseError("empty_document")
    if not any(c.kind == "heading" for c in clauses):
        warnings.append(ExtractionWarning(code="no_headings",
            message="No Word heading styles found. Check the outline against the original."))
    if ambiguous:
        warnings.append(ExtractionWarning(code="ambiguous_boundaries",
            message="Unmarked paragraphs were kept separately or joined to the preceding heading or numbered clause. Check these boundaries.",
            clause_id=next(c.id for c in clauses if c.kind == "unclassified" or len(c.sources) > 1)))
    if auto:
        warnings.append(ExtractionWarning(code="automatic_numbering",
            message="Word list items are preserved. Generated list labels are not reproduced."))
    if extra or any(node.tag in {qn("w:ins"), qn("w:del"), qn("w:drawing"), qn("w:fldChar"),
                                qn("w:altChunk"), qn("w:txbxContent"), qn("w:sym")}
                    for node in body.iter()):
        warnings.append(ExtractionWarning(code="complex_content",
            message="Compare with the original. Revisions may combine old and new text. Fields, drawings, notes and headers or footers may be incomplete."))
    return ParseResult(metadata=ContractMetadata(filename=filename, size_bytes=len(data),
                       clause_count=len(clauses)), clauses=clauses, warnings=warnings)

