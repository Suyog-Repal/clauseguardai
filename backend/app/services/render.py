"""Draw report blocks as PDF or DOCX. All text is untrusted and is never read as markup."""
import re
from functools import cache
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor
from docx.text.paragraph import Paragraph as WordParagraph
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.services.report import NOTICE, Block, Run

INK, SOFT, LINE, PLUM, TINT, RISK, RISK_TINT, GROUND = (
    "#281f25", "#655a60", "#dcd2cc", "#6d3a5d", "#f2e7ee", "#a02b28", "#f9e8e4", "#f1ece8")
FONTS = Path(__file__).parent.parent / "fonts"
SANS, BOLD, SERIF = "InstrumentSans-Regular", "InstrumentSans-SemiBold", "SourceSerif4-Regular"
MISSING = "\u00bf"  # inverted question mark, present in every font
PLAIN = {"\u2011": "-", "\u00a0": " ", "\u00ad": ""}


def clean(text: str) -> str:
    """Drop characters that XML forbids. Keep line breaks."""
    return re.sub(r"[^\t\n\u0020-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]", "", text)


@cache
def glyphs() -> dict[str, set[int]]:
    found = {}
    for name in (SANS, BOLD, SERIF):
        font = TTFont(name, str(FONTS / f"{name}.ttf"))
        pdfmetrics.registerFont(font)
        found[name] = set(font.face.charToGlyph)
    return found


class Pdf:
    def __init__(self) -> None:
        self.glyphs = glyphs()
        self.missing = False
        base = ParagraphStyle("text", fontName=SANS, fontSize=9.5, leading=14, textColor=HexColor(INK), spaceAfter=5)
        self.styles = {
            "text": base,
            "title": ParagraphStyle("title", base, fontName=BOLD, fontSize=24, leading=29, spaceAfter=6),
            "heading": ParagraphStyle("heading", base, fontName=BOLD, fontSize=15, leading=20, spaceBefore=16, spaceAfter=6, keepWithNext=1),
            "finding": ParagraphStyle("finding", base, fontName=BOLD, fontSize=12, leading=16, spaceBefore=16, spaceAfter=2, textColor=HexColor(PLUM), keepWithNext=1),
            "label": ParagraphStyle("label", base, fontName=BOLD, spaceBefore=6, spaceAfter=2, keepWithNext=1),
            "contract": ParagraphStyle("contract", base, fontName=SERIF, fontSize=10.5, leading=15.5, leftIndent=10, spaceAfter=6),
            "alert": ParagraphStyle("alert", base, textColor=HexColor(RISK), backColor=HexColor(RISK_TINT), borderPadding=8, spaceBefore=10, spaceAfter=14),
            "bullets": ParagraphStyle("bullets", base, leftIndent=12, bulletIndent=2, spaceAfter=3),
            "cell": ParagraphStyle("cell", base, spaceAfter=0),
        }

    def text(self, value: str, font: str) -> str:
        shown = []
        for char in clean(value):
            if char == "\n":
                shown.append("<br/>")
            elif char in "\t " or ord(char) in self.glyphs[font]:
                shown.append(escape(char))
            elif char in PLAIN:
                shown.append(PLAIN[char])
            elif ord(char) in self.glyphs[SERIF]:  # wider coverage: rupee sign, Greek, Cyrillic
                shown.append(f'<font name="{SERIF}">{escape(char)}</font>')
            else:
                shown.append(MISSING)
                self.missing = True
        return "".join(shown)

    def markup(self, runs: list[Run], font: str) -> str:
        parts = []
        for value, style in runs:
            shown = self.text(value, BOLD if style == "strong" else font)
            parts.append({
                "plain": shown, "strong": f'<font name="{BOLD}">{shown}</font>',
                "muted": f'<font color="{SOFT}">{shown}</font>',
                "del": f'<font color="{RISK}"><strike>{shown}</strike></font>',
                "ins": f'<font color="{PLUM}"><u>{shown}</u></font>'}[style])
        return "".join(parts)

    def table(self, block: Block, width: float) -> Table:
        columns = len(block.rows[0])
        widths = [width / columns] * columns if columns > 2 else [width * 0.24, width * 0.76] if not block.header else [width / 2] * 2
        rows = [[Paragraph(self.markup([(v, "strong" if (block.header and i == 0) or (not block.header and j == 0) else "plain")], SANS),
                           self.styles["cell"]) for j, v in enumerate(row)] for i, row in enumerate(block.rows)]
        table = Table(rows, colWidths=widths, repeatRows=int(block.header), spaceBefore=2, spaceAfter=8)
        table.setStyle(TableStyle([
            ("LINEBELOW", (0, 0), (-1, -1), 0.5, HexColor(LINE)), ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            *([("BACKGROUND", (0, 0), (-1, 0), HexColor(GROUND))] if block.header else [])]))
        return table


def pdf(blocks: list[Block], filename: str) -> bytes:
    kit = Pdf()
    buffer = BytesIO()
    page = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=54, rightMargin=54, topMargin=54, bottomMargin=56,
                             title=clean(f"Contract review report: {filename}"), author="ClauseGuard AI", lang="en")
    story = []
    for block in blocks:
        if block.kind == "table":
            story.append(kit.table(block, page.width))
        elif block.kind == "bullets":
            story += [Paragraph(kit.text(i, SANS), kit.styles["bullets"], bulletText="•") for i in block.items]
        else:
            font = {"contract": SERIF, "title": BOLD, "heading": BOLD, "finding": BOLD, "label": BOLD}.get(block.kind, SANS)
            story.append(Paragraph(kit.markup(block.runs, font), kit.styles[block.kind]))
    if kit.missing:
        story.insert(1, Paragraph(f"Some characters cannot be shown in this PDF and appear as {kit.text(MISSING, SANS)}. "
                                  "Use the Word report for the exact text.", kit.styles["alert"]))
    story.append(Spacer(1, 4))

    def footer(canvas: Canvas, _: object) -> None:
        canvas.setFont(SANS, 7.5)
        canvas.setFillColor(HexColor(SOFT))
        canvas.drawString(54, 32, "ClauseGuard AI · For human review · Not a legal approval")
        canvas.drawRightString(A4[0] - 54, 32, f"Page {canvas.getPageNumber()}")

    page.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()


def _shade(properties: object, fill: str) -> None:
    shade = OxmlElement("w:shd")
    for name, value in (("val", "clear"), ("color", "auto"), ("fill", fill.lstrip("#"))):
        shade.set(qn("w:" + name), value)
    properties.append(shade)  # type: ignore[attr-defined]


def _write(paragraph: WordParagraph, runs: list[Run], font: str | None = None) -> None:
    for value, style in runs:
        run = paragraph.add_run(clean(value))
        run.bold = True if style == "strong" else None
        if font:
            run.font.name = font
        if style in ("muted", "del", "ins"):
            run.font.color.rgb = RGBColor.from_string({"muted": SOFT, "del": RISK, "ins": PLUM}[style].lstrip("#").upper())
        run.font.strike = True if style == "del" else None
        run.font.underline = True if style == "ins" else None


def docx(blocks: list[Block], filename: str) -> bytes:
    document = Document()
    section = document.sections[0]
    section.page_width, section.page_height = Pt(A4[0]), Pt(A4[1])
    section.left_margin = section.right_margin = section.top_margin = section.bottom_margin = Pt(60)
    for name, size, color in (("Normal", 10, INK), ("Title", 24, INK), ("Heading 1", 15, INK),
                              ("Heading 2", 12.5, PLUM), ("Heading 3", 10, INK)):
        style = document.styles[name]
        style.font.name, style.font.size = "Calibri", Pt(size)
        style.font.color.rgb = RGBColor.from_string(color.lstrip("#").upper())
        fonts = style.element.get_or_add_rPr().find(qn("w:rFonts"))
        for theme in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):  # these override the name
            fonts.attrib.pop(qn("w:" + theme), None)
        if (border := style.element.find(".//" + qn("w:pBdr"))) is not None:
            border.getparent().remove(border)
    for block in blocks:
        if block.kind == "table":
            table = document.add_table(rows=0, cols=len(block.rows[0]))
            table.style, table.alignment = "Table Grid", WD_TABLE_ALIGNMENT.LEFT
            for i, row in enumerate(block.rows):
                for j, (cell, value) in enumerate(zip(table.add_row().cells, row, strict=True)):
                    strong = i == 0 if block.header else j == 0
                    _write(cell.paragraphs[0], [(value, "strong" if strong else "plain")])
                    if strong:
                        _shade(cell._tc.get_or_add_tcPr(), GROUND)
                    if len(row) == 2 and not block.header:
                        cell.width = Pt(110 if j == 0 else 365)
            document.add_paragraph().paragraph_format.space_after = Pt(2)
        elif block.kind == "bullets":
            for item in block.items:
                _write(document.add_paragraph(style="List Bullet"), [(item, "plain")])
        else:
            style = {"title": "Title", "heading": "Heading 1", "finding": "Heading 2", "label": "Heading 3"}.get(block.kind)
            paragraph = document.add_paragraph(style=style)
            _write(paragraph, block.runs, "Georgia" if block.kind == "contract" else None)
            if block.kind == "contract":
                paragraph.paragraph_format.left_indent = Pt(12)
            if block.kind == "alert":
                _shade(paragraph._p.get_or_add_pPr(), RISK_TINT)
    _write(section.footer.paragraphs[0], [("ClauseGuard AI · For human review · Not a legal approval", "muted")])
    properties = document.core_properties
    properties.author, properties.title, properties.comments = "ClauseGuard AI", clean(f"Contract review report: {filename}")[:255], NOTICE[:255]
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()
