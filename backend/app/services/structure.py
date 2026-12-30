"""Deterministic clause markers, heading styles and parent relationships."""
import re
from dataclasses import dataclass

from docx.oxml.ns import qn
from lxml import etree

from app.services.word_text import value

ROMAN = r"(?=[MDCLXVI])M{0,3}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})"
SUFFIX = r"((?:[.):]|\([a-z0-9]+\)){0,8})"  # bounded depth keeps section paths small
KEYWORD = re.compile(rf"\s*(article|section|clause)\s+(?:(\d+(?:\.\d+){{0,8}})|((?-i:{ROMAN})))"
                     rf"{SUFFIX}(?=\s|$|[–—])", re.I)
DECIMAL = re.compile(rf"\s*(\d+(?:\.\d+){{0,8}}){SUFFIX}(?=\s|$)", re.I)
LETTER = re.compile(rf"\s*(?:\(([a-z]|{ROMAN}|\d+)\)|([a-z]|{ROMAN})([.)]))(?=\s|$)", re.I)
# Quantities and dates that commonly start a wrapped sentence.
QUANTITY = re.compile(
    r"%|(?:(?:business|calendar|working|consecutive)\s+)?(?:day|week|month|year|hour|minute)s?\b"
    r"|(?:percent|per\s+cent|times|x|hundred|thousand|million|billion|basis\s+points?|dollars?"
    r"|euros?|pounds?|usd|eur|gbp|inr|january|february|march|april|may|june|july|august"
    r"|september|october|november|december)\b", re.I)


@dataclass
class Marker:
    level: int
    number: tuple[int | str, ...] = ()  # decimal markers
    letter: str = ""  # lettered, roman or bracketed markers
    form: str = ""
    article: bool = False


def roman(text: str) -> int:
    digits = [dict(I=1, V=5, X=10, L=50, C=100, D=500, M=1000)[c] for c in text.upper()]
    return sum(-d if d < max(digits[i:]) else d for i, d in enumerate(digits))


def find_marker(text: str) -> Marker | None:
    match = KEYWORD.match(text) or DECIMAL.match(text)
    if match is None:
        match = LETTER.match(text)
        if match is None or QUANTITY.match(text[match.end():].lstrip()):
            return None
        return Marker(level=1, letter=match[1] or match[2],
                      form="()" if match[1] else match[3])
    keyword = match.re is KEYWORD
    digits = match[2] if keyword else match[1]
    suffix = match[4] if keyword else match[2]
    number = tuple(int(d) if len(d) < 4 else 1000 for d in digits.split(".")) \
        if digits else (roman(match[3]),)
    if digits and max(number) >= 1000:
        return None  # years and amounts
    rest = text[match.end():].strip()
    following = re.sub(r"^\([^)]*\)\s*(?=\S)", "", rest)  # "30 (thirty) days"
    if not re.search(r"[.:]|(?<!\w)\)$|^\)", suffix):
        first = next((c for c in following if c.isalnum()), "")
        if keyword:
            if first.islower():
                return None  # a reference such as "Section 5 shall survive"
        elif not suffix and len(number) < 3:
            if QUANTITY.match(following) or (len(number) == 1 and (
                    number[0] > 99 or (rest and not first.isupper()))):
                return None
    parts = tuple(re.findall(r"\((\w+)\)", suffix))
    return Marker(level=len(number) - 1 + len(parts), number=number + parts,
                  article=keyword and match[1].lower() == "article"
                  and len(text) <= 120 and not rest.endswith((".", ";")))


class Styles:
    def __init__(self, root: etree._Element | None):
        self.by_id = {} if root is None else {
            s.get(qn("w:styleId")): s for s in root.iter(qn("w:style"))}

    def chain(self, style_id: str) -> list[etree._Element]:
        """Follow basedOn, tolerating cycles and missing or very deep parents."""
        found: list[etree._Element] = []
        while len(found) < 20 and (style := self.by_id.get(style_id)) is not None:
            if style in found:
                break
            found.append(style)
            style_id = value(style, "basedOn")
        return found

    def heading_level(self, style_id: str) -> int | None:
        names = [value(s, "name") for s in self.chain(style_id)] or [style_id]
        for name in names:
            if match := re.fullmatch(r"(?:heading|title)\s*(\d?)", name, re.I):
                return max(0, int(match[1] or 1) - 1)
        return None

    def list_info(self, paragraph: etree._Element) -> tuple[str, str]:
        """Return list ID and depth; a direct ID of 0 turns inherited lists off."""
        num, depth = value(paragraph, "pPr/numPr/numId"), value(paragraph, "pPr/numPr/ilvl")
        for style in self.chain(value(paragraph, "pPr/pStyle")):
            num = num or value(style, "pPr/numPr/numId")
            depth = depth or value(style, "pPr/numPr/ilvl")
        return ("" if num == "0" else num), depth


@dataclass
class Entry:
    id: str
    label: str
    group: str  # heading, decimal, list or a letter style
    level: int = 0
    number: tuple[int | str, ...] = ()
    letter: str = ""
    titled: bool = False


class Outline:
    """Track open sections. Headings stay open until an equal or higher heading."""

    def __init__(self) -> None:
        self.stack: list[Entry] = []

    def entry(self, id: str, text: str, kind: str, level: int, marker: Marker | None) -> Entry:
        label = text.strip().split("\n", 1)[0][:120]
        if kind == "heading":
            return Entry(id, label, "heading", level, titled=True)
        if marker is None:
            return Entry(id, label, "list", level)
        if marker.number:
            titled = len(label) <= 80 and "\n" not in text.strip() \
                and re.search(r"\w", label) is not None and not label.endswith((".", ";", ":", ","))
            return Entry(id, label, "decimal", number=marker.number, titled=titled)
        return Entry(id, label, self.letter_group(marker), letter=marker.letter)

    def letter_group(self, marker: Marker) -> str:
        letter = marker.letter
        case = "upper" if letter.isupper() else "lower"
        alpha, numeral = f"{marker.form}{case}-alpha", f"{marker.form}{case}-roman"
        if letter.isdigit():
            return marker.form + "digit"
        if len(letter) > 1:
            return numeral
        if any(e.group == alpha and ord(e.letter) + 1 == ord(letter) for e in self.stack):
            return alpha  # (h) is followed by the letter (i), not the numeral
        if letter in "iI" or (letter in "vxVX" and any(e.group == numeral for e in self.stack)):
            return numeral
        return alpha

    def ancestors(self, entry: Entry) -> list[Entry]:
        stack = list(self.stack)
        if entry.group == "heading":
            while stack and not (stack[-1].group == "heading" and stack[-1].level < entry.level):
                stack.pop()
        elif entry.group == "decimal":
            while stack and stack[-1].group != "heading" and not (
                    stack[-1].number and len(stack[-1].number) < len(entry.number)
                    and entry.number[:len(stack[-1].number)] == stack[-1].number):
                stack.pop()
        else:
            for i, open_entry in enumerate(stack):
                if open_entry.group == entry.group and open_entry.level >= entry.level:
                    return stack[:i]
        return stack

    def container(self) -> list[Entry]:
        """Section for unmarked text: the nearest heading or titled number."""
        for i in range(len(self.stack), 0, -1):
            if self.stack[i - 1].titled:
                return self.stack[:i]
        return []

    def open(self, entry: Entry, ancestors: list[Entry]) -> None:
        self.stack = [*ancestors, entry]
