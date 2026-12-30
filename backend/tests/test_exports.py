"""Reviewer decisions, reports and the revised contract. No live model."""
import json
import re
from base64 import b64decode
from io import BytesIO
from zipfile import ZipFile

import httpx
import pytest
from docx import Document
from fastapi.testclient import TestClient
from test_reliability import CHANGED, build, p, r
from test_review import PAY, Provider, config, days, doc, draft, fix_payment, post, read_payment

from app.main import create_app
from app.services.extraction import extract
from app.services.revise import changes

PATH = "/api/v1/contracts/export"
WHEN = "2026-12-30T10:00:00Z"
PB = "PB-006:cl-P1"


def review(data: bytes, write=fix_payment, read=read_payment) -> dict:
    response = post(data, Provider(read, write))
    assert response.status_code == 200, response.text
    return response.json()


def send(data: bytes, report: dict, *entries: dict, format: str = "revised_docx", client: TestClient | None = None,
         **extra: object) -> httpx.Response:
    client = client or TestClient(create_app(config(groq_api_key=None)))
    body = {"format": format, "report": report, "entries": list(entries), **extra}
    return client.post(PATH, files={"file": ("vendor.docx", data)}, data={"request": json.dumps(body)})


def decide(action: str | None, finding: str = PB, **extra: object) -> dict:
    return {"finding_id": finding, "action": action, "decided_at": WHEN, **extra}


def content(response: httpx.Response) -> bytes:
    assert response.status_code == 200, response.text
    return b64decode(response.json()["content"])


def texts(data: bytes) -> list[str]:
    return [c.text for c in extract(data, "x.docx").clauses]


def words(data: bytes) -> str:
    document = Document(BytesIO(data))
    return "\n".join([*(x.text for x in document.paragraphs), *(c.text for t in document.tables for row in t.rows for c in row.cells)])


# Revised contract

def test_only_approved_words_change_and_formatting_survives() -> None:
    bold = '<w:r><w:rPr><w:b/><w:color w:val="FF0000"/></w:rPr><w:t>15</w:t></w:r>'
    data = build(p(r("1. Invoices are payable within ") + bold + r(" days.")), p(r("2. Other terms.")))
    response = send(data, review(data), decide("accept"))
    revised = content(response)
    assert response.json()["applied"] == [PB] and response.json()["withheld"] == []
    assert response.json()["filename"] == "vendor - revised.docx"
    assert texts(revised) == ["1. Invoices are payable within 30 days.", "2. Other terms."]
    with ZipFile(BytesIO(data)) as old, ZipFile(BytesIO(revised)) as new:
        assert old.namelist() == new.namelist()
        for name in old.namelist():
            before, after = old.read(name), new.read(name)
            if name == "word/document.xml":
                strip = lambda x: re.sub(rb' xml:space="preserve"|<\?xml.*?\?>\s*', b"", x)  # noqa: E731
                assert strip(before).replace(b">15<", b">30<") == strip(after)
            else:
                assert before == after


@pytest.mark.parametrize("entries", [[], [decide(None)], [decide("reject")], [decide("defer", note="Ask legal")]])
def test_nothing_is_applied_without_explicit_approval(entries: list[dict]) -> None:
    data = doc(PAY)
    result = send(data, review(data), *entries).json()
    assert (result["content"], result["applied"], result["withheld"]) == (None, [], [])


def test_reviewer_wording_is_used_exactly() -> None:
    data = doc(PAY)
    revised = content(send(data, review(data), decide("edit", text="within 45 days of a valid invoice")))
    assert texts(revised) == ["1. Invoices are payable within 45 days of a valid invoice."]


def test_withheld_wording_cannot_be_accepted_but_can_be_rewritten() -> None:
    data = doc(PAY)
    report = review(data, lambda f: [draft(f["finding_id"], "within 15 days", "within 90 days")])
    assert report["recommendations"][0]["disposition"] == "withheld"
    refused = send(data, report, decide("accept"))
    assert (refused.status_code, refused.json()["error"]["code"]) == (422, "decision_not_allowed")
    assert texts(content(send(data, report, decide("edit", text="within 30 days")))) == ["1. Invoices are payable within 30 days."]


@pytest.mark.parametrize("entry,code", [
    (decide("edit", text="within [number] days"), "placeholder_wording"), (decide("edit", text=" "), "invalid_wording"),
    (decide("edit", text="within\n30 days"), "invalid_wording"), (decide("edit", text="a\x07b"), "invalid_wording"),
    (decide("accept", "PB-999:none"), "invalid_export"), (decide("approve"), "invalid_export")])
def test_invalid_decisions_are_refused(entry: dict, code: str) -> None:
    data = doc(PAY)
    response = send(data, review(data), entry)
    assert (response.status_code, response.json()["error"]["code"]) == (422, code)


def test_suggestion_with_placeholder_cannot_be_accepted() -> None:
    data = doc(PAY)
    report = review(data, lambda f: [draft(f["finding_id"], "within 15 days", "within 30 days of [event]")])
    assert send(data, report, decide("accept")).json()["error"]["code"] == "placeholder_wording"


def test_report_must_belong_to_the_document() -> None:
    data = doc(PAY)
    response = send(doc(PAY, "2. Added later."), review(data), decide("accept"))
    assert (response.status_code, response.json()["error"]["code"]) == (409, "export_mismatch")


def test_conflicting_edits_are_both_withheld() -> None:
    data = doc("1. Invoices are payable within 15 days unless cancelled 10 days before renewal.")
    report = review(data, read=lambda c: [
        days("payment_term", "payable within 15 days", 15), days("renewal_notice", "10 days before renewal", 10)],
        write=lambda f: [draft(f["finding_id"], "within 15 days", "within 30 days")])
    ids = [x["finding_id"] for x in report["recommendations"]]
    assert len(ids) == 2
    result = send(data, report, *(decide("edit", i, text=f"within {n} days") for i, n in zip(ids, (30, 45), strict=True))).json()
    assert result["content"] is None and len(result["withheld"]) == 2
    assert all("same words" in w["reason"] for w in result["withheld"])


LINK = '<w:hyperlink w:anchor="x"><w:r><w:t>15</w:t></w:r></w:hyperlink>'
FIELD = '<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:t>15</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r>'
NOTE = '<w:r><w:t>15</w:t></w:r><w:r><w:footnoteReference w:id="2"/></w:r><w:r><w:t xml:space="preserve"> days</w:t></w:r>'


@pytest.mark.parametrize("body,text,reason", [
    (p(r("1. Invoices are payable within ") + LINK + r(" days.")), "within 30 days", "link, field"),
    (p(r("1. Invoices are payable within ") + FIELD + r(" days.")), "within 30 days", "link, field"),
    (p(r("1. Invoices are payable within ") + NOTE + r(".")), "promptly", "note, image"),
    (f"<w:sdt><w:sdtContent>{p(r(PAY))}</w:sdtContent></w:sdt>", "within 30 days", "content control")])
def test_unsafe_places_are_withheld_with_a_reason(body: str, text: str, reason: str) -> None:
    data = build(body)
    report = review(data)
    finding = report["recommendations"][0]["finding_id"]
    result = send(data, report, decide("edit", finding, text=text)).json()
    assert result["content"] is None and reason in result["withheld"][0]["reason"]


def test_tracked_changes_block_an_edit_to_that_clause_only() -> None:
    changed = CHANGED.replace("60", "20")
    data = build(changed, p(r("2. Invoices are payable within 15 days.")))

    def read(clause: dict) -> list[dict]:
        return [days("payment_term", "Pay within 20 days", 20, clause["id"])] if "20" in clause["text"] else read_payment(clause)

    report = review(data, lambda f: [draft(f["finding_id"], f"within {n} days", "within 30 days")
                                     for n in ([20] if f["finding_id"].endswith("P1") else [15])], read)
    entries = [decide("edit", x["finding_id"], text="within 30 days") for x in report["recommendations"]]
    response = send(data, report, *entries)
    assert response.json()["applied"] == ["PB-006:cl-P2"]
    assert "tracked changes" in response.json()["withheld"][0]["reason"]
    assert texts(content(response)) == ["1. Pay within 20 days.", "2. Invoices are payable within 30 days."]
    assert extract(content(response), "x").clauses[0].revisions == extract(data, "x").clauses[0].revisions


def test_signed_documents_are_not_edited() -> None:
    data = doc(PAY)
    buffer = BytesIO(data)
    with ZipFile(buffer, "a") as package:
        package.writestr("_xmlsignatures/sig1.xml", "<x/>")
    signed = buffer.getvalue()
    result = send(signed, review(signed), decide("accept")).json()
    assert result["content"] is None and "signed" in result["withheld"][0]["reason"]


def test_table_cells_and_split_runs_are_edited_in_place() -> None:
    cell = f"<w:tbl><w:tr><w:tc>{p(r('Invoices are payable wi') + r('thin 1') + r('5 days'))}</w:tc></w:tr></w:tbl>"
    data = build(p(r("Schedule.")), cell)
    report = review(data)
    revised = content(send(data, report, decide("accept", report["recommendations"][0]["finding_id"])))
    assert texts(revised)[1] == "Invoices are payable within 30 days"


def test_typography_is_kept_and_words_are_minimal() -> None:
    assert changes("Vendor\u2019s cap  is 15 days", "Vendor's cap is 30 days") == [(17, 19, "30")]
    assert changes("a b c", "a c") == [(2, 4, "")] and changes("a c", "a b c") == [(2, 2, "b ")]


# Reports

def test_reports_state_decisions_evidence_and_open_risks() -> None:
    data = doc(PAY, "2. Other terms.")
    report = review(data)
    entry = decide("reject", note="Vendor offers a <b>5%</b> discount & \u20b9500")
    body = words(content(send(data, report, entry, format="report_docx", reviewer="A. Reviewer")))
    for expected in ("vendor.docx", "Payment terms", "\u201cpayable within 15 days\u201d", "Rejected", "30 Dec 2026, 10:00 UTC",
                     "<b>5%</b> discount & \u20b9500", "A. Reviewer (self-entered)", "the suggestion was rejected",
                     "Verified suggestion (passed automated checks, not an approval)", "High", "Policy coverage"):
        assert expected in body, expected
    pdf = content(send(data, report, entry, format="report_pdf"))
    assert pdf.startswith(b"%PDF") and len(pdf) > 10_000


def test_pending_and_incomplete_are_never_softened() -> None:
    data = doc(PAY)
    report = review(data)
    report |= {"status": "incomplete", "incomplete_reasons": [{"code": "x", "message": "1 clause was not analyzed."}]}
    body = words(content(send(data, report, format="report_docx")))
    assert "This review is incomplete." in body and "1 clause was not analyzed." in body
    assert "Pending: no decision recorded" in body and "no decision was recorded" in body
    assert content(send(data, report, format="report_pdf"))


def test_report_flags_edits_that_were_not_checked_or_not_placed() -> None:
    data = build(p(r("1. Invoices are payable within ") + LINK + r(" days.")))
    body = words(content(send(data, review(data), decide("edit", text="within 40 days"), format="report_docx")))
    assert "wording was not checked against the policy" in body
    assert "Not included in the revised contract: The change touches a link" in body


def test_untrusted_text_cannot_break_a_report() -> None:
    odd = "1. Invoices are payable within 15 days. &lt;font color='red'&gt;&lt;/para&gt; \u65e5\u672c \u20b9 \u0416 " + "x" * 3000
    data = build(p(r(odd)))
    for kind in ("report_pdf", "report_docx"):
        assert content(send(data, review(data), decide("accept", note="<img src='file:///c:/x'/>"), format=kind))


def test_export_shares_the_document_limit_and_never_calls_the_model() -> None:
    data = doc(PAY)
    report = review(data)

    def refuse(request: httpx.Request) -> httpx.Response:
        raise AssertionError("no model call expected")

    client = TestClient(create_app(config(parse_limit_per_minute=1), httpx.MockTransport(refuse)))
    codes = [send(data, report, decide("accept"), client=client).status_code for _ in range(2)]
    assert codes == [200, 429]


def test_finding_without_a_suggestion_can_be_kept_but_not_accepted() -> None:
    data = doc(PAY)
    report = review(data) | {"recommendations": []}
    assert send(data, report, decide("accept")).json()["error"]["code"] == "decision_not_allowed"
    body = words(content(send(data, report, decide("reject"), format="report_docx")))
    assert "Reviewed: wording kept as is" in body and "violation, and the wording was kept as is" in body


def test_report_font_weights_are_distinct() -> None:
    from reportlab.pdfbase.ttfonts import TTFontFile

    from app.services.render import BOLD, FONTS, SANS
    names = [TTFontFile(str(FONTS / f"{n}.ttf")).name for n in (SANS, BOLD)]
    assert names[0] != names[1]
