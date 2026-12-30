"""Regressions from the Phase 1 audit."""
from io import BytesIO

import pytest
from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml import parse_xml
from fastapi.testclient import TestClient

from app.config import Settings
from app.guardrails.verification import review_reasons, verification_status
from app.main import create_app
from app.schemas.contract import Clause, ParseResult
from app.services.extraction import extract
from app.services.structure import find_marker

NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
      'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
      'xmlns:v="urn:schemas-microsoft-com:vml"')
WHO = 'w:id="7" w:author="Vendor Counsel" w:date="2026-01-02T03:04:05Z"'


def r(text: str) -> str:
    return f'<w:r><w:t xml:space="preserve">{text}</w:t></w:r>'


def deleted(text: str) -> str:
    return f'<w:del {WHO}><w:r><w:delText xml:space="preserve">{text}</w:delText></w:r></w:del>'


def inserted(inner: str) -> str:
    return f"<w:ins {WHO}>{inner}</w:ins>"


def p(inner: str, end: str = "") -> str:
    props = f"<w:pPr><w:rPr><w:{end} {WHO}/></w:rPr></w:pPr>" if end else ""
    return f"<w:p>{props}{inner}</w:p>"


def build(*body: str) -> bytes:
    doc = Document()
    for xml in body:
        root = parse_xml(f"<w:body {NS}>{xml}</w:body>")
        for child in list(root):
            doc.element.body.insert(len(doc.element.body) - 1, child)
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def parse(*body: str) -> ParseResult:
    return extract(build(*body), "vendor.docx")


def lines(*text: str) -> ParseResult:
    return parse(*(p(r(t)) if t else p("") for t in text))


CHANGED = p(r("1. Pay within ") + deleted("30") + inserted(r("60")) + r(" days."))


def test_tracked_30_to_60_days_is_proposed_text_requiring_review() -> None:
    client = TestClient(create_app(Settings()))
    result = client.post("/api/v1/contracts/parse",
                         files={"file": ("vendor.docx", build(CHANGED, p(r("2. Term"))))}).json()
    clause, untouched = result["clauses"]
    assert clause["text"] == "1. Pay within 60 days."
    assert clause["text_status"] == "proposed_final"
    assert clause["requires_human_review"] is result["requires_human_review"] is True
    assert clause["revisions"] == [
        {"kind": kind, "text": text, "source": "P1", "revision_id": "7",
         "author": "Vendor Counsel", "date": "2026-01-02T03:04:05Z"}
        for kind, text in [("deletion", "30"), ("insertion", "60")]]
    assert {"code": "tracked_changes", "clause_id": "cl-P1"}.items() <= result["warnings"][0].items()
    assert untouched["text_status"] == "original"
    assert untouched["requires_human_review"] is False


def test_passing_checks_cannot_verify_a_revised_clause() -> None:
    result = parse(CHANGED, p(r("(a) Net of tax.")), p(r("2. Term")))
    assert verification_status(result, "cl-P1", checks_passed=True) == "human_review"
    assert review_reasons(result, "cl-P2") == ["revised_context"]
    assert verification_status(result, "cl-P3", checks_passed=True) == "verified"
    assert verification_status(result, "cl-P3", checks_passed=False) == "human_review"
    # The flag is derived, so a caller cannot clear it.
    data = {**result.clauses[0].model_dump(), "requires_human_review": False}
    assert Clause.model_validate(data).requires_human_review is True


def test_fully_deleted_paragraph_is_reported() -> None:
    result = parse(p(r("5. Liability")), p(r("(a) Cap applies.")),
                   p(deleted("(b) No cap for fraud."), "del"), p(r("6. Term")))
    assert [c.text for c in result.clauses] == ["5. Liability", "(a) Cap applies.", "6. Term"]
    removed = result.removed[0]
    assert (removed.source, removed.parent_id, removed.section) == ("P3", "cl-P1", ["5. Liability"])
    assert removed.revisions[0].text == "(b) No cap for fraud."
    assert "removed_text" in {w.code for w in result.warnings}
    assert result.requires_human_review
    assert verification_status(result, "cl-P2", checks_passed=True) == "human_review"
    assert verification_status(result, "cl-P4", checks_passed=True) == "verified"


def test_moves_nested_revisions_and_joined_paragraphs() -> None:
    result = parse(
        p(f"<w:moveFrom {WHO}>{r('Old place')}</w:moveFrom>"),
        p(r("1. Fees ") + f"<w:moveTo {WHO}>{r('here')}</w:moveTo>" + inserted(deleted("never"))),
        p(r("2. Vendor shall"), "del"), p(r(" indemnify.")))
    assert [c.text for c in result.clauses] == ["1. Fees here", "2. Vendor shall indemnify."]
    assert [x.kind for x in result.clauses[0].revisions] == ["move_to", "deletion"]
    assert result.clauses[1].sources == ["P3", "P4"]
    assert result.clauses[1].revisions[0].kind == "paragraph_joined"
    assert result.removed[0].revisions[0].kind == "move_from"


def test_deleted_table_row() -> None:
    def row(text: str, props: str = "") -> str:
        return f"<w:tr>{props}<w:tc>{p(r(text))}</w:tc></w:tr>"

    result = parse(f"<w:tbl>{row('Keep')}{row('Drop', f'<w:trPr><w:del {WHO}/></w:trPr>')}</w:tbl>")
    assert [c.text for c in result.clauses] == ["Keep"]
    assert result.removed[0].revisions[0].text == "Drop"


@pytest.mark.parametrize("text", [
    "30 days after receipt.", "30 Days after receipt.", "5 Business Days after notice.",
    "30 (thirty) days after receipt.", "10 January 2027 is the Effective Date.",
    "2027 Price list", "1.5 percent per month.", "500 Units", "Section 5 shall survive.",
    "Section 5 (Term) survives.", "Article 6 of the GDPR applies.", "Article about law", "Civil. Law",
])
def test_sentences_are_not_markers(text: str) -> None:
    assert find_marker(text) is None


@pytest.mark.parametrize("text", [
    "1 Definitions", "1. days", "1.1 the Supplier shall pay.", "1.2.3 days", "Section 5 Term",
    "5) Term", "(iv) fraud", "iv. fraud", "ARTICLE IV Liability", "Article 4: Liability",
    "ARTICLE IX", "ARTICLE IV — LIABILITY", "5 Business Continuity",
])
def test_markers(text: str) -> None:
    assert find_marker(text) is not None


def test_wrapped_quantity_and_article_boundaries() -> None:
    result = lines("1. Invoices are due in", "30 days after receipt.", "ARTICLE IV Liability",
                   "4.1 Cap", "Fees paid.")
    assert [(c.kind, c.text) for c in result.clauses] == [
        ("numbered", "1. Invoices are due in\n30 days after receipt."),
        ("heading", "ARTICLE IV Liability"), ("numbered", "4.1 Cap\nFees paid.")]
    assert result.clauses[2].parent_id == "cl-P3"


def test_inherited_heading_style() -> None:
    doc = Document()
    base = doc.styles.add_style("Contract Heading", WD_STYLE_TYPE.PARAGRAPH)
    base.base_style = doc.styles["Heading 2"]
    child = doc.styles.add_style("Client Heading", WD_STYLE_TYPE.PARAGRAPH)
    child.base_style = base
    loop = doc.styles.add_style("Loop", WD_STYLE_TYPE.PARAGRAPH)
    loop.base_style = loop
    doc.add_paragraph("Liability", style=child)
    doc.add_paragraph("")
    doc.add_paragraph("Capped.", style=loop)
    buf = BytesIO()
    doc.save(buf)
    clauses = extract(buf.getvalue(), "a.docx").clauses
    assert [(c.kind, c.level) for c in clauses] == [("heading", 1), ("unclassified", 0)]
    assert clauses[1].section == ["Liability"]


def test_text_box_is_extracted_once_and_separately() -> None:
    box = f"<w:txbxContent>{p(r('Box text'))}</w:txbxContent>"
    alternate = (f'<w:r><mc:AlternateContent><mc:Choice Requires="wps">{box}</mc:Choice>'
                 f"<mc:Fallback><w:pict><v:textbox>{box}</v:textbox></w:pict></mc:Fallback>"
                 "</mc:AlternateContent></w:r>")
    result = parse(p(r("1. Fees") + alternate), p(r("are fixed.")))
    assert [(c.id, c.text) for c in result.clauses] == [
        ("cl-P1", "1. Fees\nare fixed."), ("cl-P1.X1.P1", "Box text")]
    assert "complex_content" in {w.code for w in result.warnings}


def test_hierarchy_and_section_context() -> None:
    result = lines("ARTICLE V Liability", "5.1 Cap", "(a) direct loss;", "(i) fees;", "(ii) costs;",
                   "(b) no cap for fraud.", "5.2 Carve-outs", "", "Unmarked text", "ARTICLE VI Term")
    parents = {c.id: c.parent_id for c in result.clauses}
    assert parents == {
        "cl-P1": None, "cl-P2": "cl-P1", "cl-P3": "cl-P2", "cl-P4": "cl-P3", "cl-P5": "cl-P3",
        "cl-P6": "cl-P2", "cl-P7": "cl-P1", "cl-P9": "cl-P7", "cl-P10": None}
    assert result.clauses[5].section == ["ARTICLE V Liability", "5.1 Cap"]


def test_letter_i_after_h_is_a_sibling() -> None:
    result = lines("1. Terms", *(f"({c}) item" for c in "abcdefghij"))
    assert {c.parent_id for c in result.clauses[1:]} == {"cl-P1"}


def test_numbering_depth_is_bounded() -> None:
    assert find_marker("1" + ".1" * 8 + " Deep") is not None
    assert find_marker("1" + ".1" * 9 + " Deeper") is None
    assert find_marker("1" + "(a)" * 9 + " Deeper") is None
