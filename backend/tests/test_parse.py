from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from docx import Document
from docx.document import Document as WordDocument
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

PATH = "/api/v1/contracts/parse"
client = TestClient(create_app(Settings(max_upload_mb=1)))


def save(doc: WordDocument) -> bytes:
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def upload(data: bytes, name: str = "vendor.docx"):
    return client.post(PATH, files={"file": (name, data, "application/octet-stream")})


def sample() -> bytes:
    doc = Document()
    doc.add_heading("Terms", 1)
    doc.add_paragraph("1. Payment\nwithin 30 days.")
    doc.add_paragraph("  Including taxes.  ")
    doc.add_paragraph("1.1 No offsets")
    doc.add_paragraph("(a) Exception")
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).merge(table.cell(0, 1)).text = "Schedule"
    table.cell(1, 0).text = "USD"
    table.cell(1, 1).text = "500"
    doc.add_paragraph("Signed by Vendor")
    return save(doc)


def test_text_order_and_stable_references() -> None:
    data = sample()
    response = upload(data)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    parsed = response.json()
    assert parsed["metadata"] == {"filename": "vendor.docx", "size_bytes": len(data), "clause_count": 8}
    clauses = parsed["clauses"]
    assert clauses == upload(data).json()["clauses"]
    assert len({c["id"] for c in clauses}) == 8
    assert [c["text"] for c in clauses] == [
        "Terms", "1. Payment\nwithin 30 days.\n  Including taxes.  ",
        "1.1 No offsets", "(a) Exception", "Schedule", "USD", "500", "Signed by Vendor",
    ]
    assert clauses[1]["sources"] == ["P2", "P3"]
    assert clauses[2]["level"] == clauses[3]["level"] == 1
    assert clauses[5]["sources"] == ["T1.R2.C1.P1"]
    assert clauses[-1]["kind"] == "unclassified"
    assert "ambiguous_boundaries" in {w["code"] for w in parsed["warnings"]}


def test_missing_headings_and_list_style() -> None:
    doc = Document()
    doc.add_paragraph("Preamble")
    doc.add_paragraph("Notice", style="List Number")
    doc.add_paragraph("By registered mail.")
    result = upload(save(doc)).json()
    assert [c["kind"] for c in result["clauses"]] == ["unclassified", "numbered"]
    assert result["clauses"][1]["text"] == "Notice\nBy registered mail."
    assert {w["code"] for w in result["warnings"]} >= {"automatic_numbering", "no_headings"}


@pytest.mark.parametrize("data,name,status", [
    (b"", "a.docx", 422), (save(Document()), "a.docx", 422),
    (b"text", "a.pdf", 415), (b"text", "a.docx", 422),
    (b"PK\x03\x04bad", "bad.docx", 422),
    (b"x" * (1024**2 + 1), "large.docx", 413),
    (b"x" * 1200000, "large.docx", 413),
])
def test_rejections(data: bytes, name: str, status: int) -> None:
    assert upload(data, name).status_code == status


@pytest.mark.parametrize("path,content,code", [
    ("../escape", b"x", "unsafe_archive"),
    ("word/vbaProject.bin", b"x", "unsafe_archive"),
    ("word/document.xml", b"<broken", "invalid_docx"),
    ("word/document.xml", b"<!DOCTYPE x><x/>", "unsafe_archive"),
    ("word/document.xml", b"x" * 500000, "archive_limit"),
    ("random.txt", b"abc", "invalid_docx"),
])
def test_archive_guards(path: str, content: bytes, code: str) -> None:
    buf = BytesIO()
    with ZipFile(buf, "w", ZIP_DEFLATED) as package:
        package.writestr(path, content)
    response = upload(buf.getvalue())
    assert response.status_code == 422
    assert response.json()["error"]["code"] == code


def test_multipart_required() -> None:
    assert client.post(PATH, content=b"text").status_code == 415
    assert client.post(PATH, files={"other": ("a.docx", sample())}).status_code == 400


def test_tab_stops_are_formatting_and_link_labels_are_text() -> None:
    doc = Document()
    paragraph = doc.add_paragraph("See\t")
    paragraph.paragraph_format.tab_stops.add_tab_stop(Inches(1))
    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), paragraph.part.relate_to(
        "https://example.invalid/never-fetch",
        "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
        is_external=True,
    ))
    run = OxmlElement("w:r")
    text = OxmlElement("w:t")
    text.text = "Annex A"
    run.append(text)
    link.append(run)
    paragraph._p.append(link)
    assert upload(save(doc)).json()["clauses"][0]["text"] == "See\tAnnex A"


def test_no_disk_rollover(monkeypatch: pytest.MonkeyPatch) -> None:
    import tempfile

    def fail_rollover(*args: object, **kwargs: object) -> None:
        pytest.fail("Upload attempted to roll over to disk")

    monkeypatch.setattr(tempfile.SpooledTemporaryFile, "rollover", fail_rollover)
    buf = BytesIO(sample())
    with ZipFile(buf, "a") as package:
        package.writestr("word/media/image.png", bytes(1100000))
    large_client = TestClient(create_app(Settings(max_upload_mb=2)))
    response = large_client.post(PATH, files={"file": ("large.docx", buf.getvalue())})
    assert response.status_code == 200
    assert response.json()["metadata"]["size_bytes"] == len(buf.getvalue())


def test_manual_nested_numbers_and_blank_boundary() -> None:
    doc = Document()
    for line in ["1. Scope", "1.2.3(a) Terms", "", "Unsigned text"]:
        doc.add_paragraph(line)
    clauses = upload(save(doc)).json()["clauses"]
    assert [c["level"] for c in clauses] == [0, 3, 0]
    assert clauses[-1]["text"] == "Unsigned text"

