from io import BytesIO
from stat import S_ISLNK
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile
from zlib import error as DeflateError

from docx.oxml import parse_xml
from docx.oxml.ns import qn
from lxml import etree

from app.schemas.contract import ParseError

MB = 1024**2
MAIN = "word/document.xml"
STYLES = "word/styles.xml"
TYPES = "[Content_Types].xml"
RELS = "_rels/.rels"
DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"


def safe_xml(data: bytes) -> etree._Element:
    parser = etree.XMLParser(load_dtd=False, resolve_entities=False, no_network=True,
                             huge_tree=False, remove_comments=True, remove_pis=True)
    root = etree.fromstring(data, parser)
    if root.getroottree().docinfo.doctype:
        raise ParseError("unsafe_archive")
    if sum(1 for _ in root.iter()) > 150_000:
        raise ParseError("archive_limit")
    return root


def read_package(data: bytes) -> tuple[etree._Element, etree._Element | None, bool]:
    if not data.startswith(b"PK\x03\x04"):
        raise ParseError("invalid_docx")
    parts: dict[str, etree._Element] = {}
    names: set[str] = set()
    total = 0
    extra = False
    try:
        with ZipFile(BytesIO(data)) as package:
            if len(package.infolist()) > 512:
                raise ParseError("archive_limit")
            for entry in package.infolist():
                name = entry.filename
                key = name.lower()
                total += entry.file_size
                if (total > 40 * MB or entry.file_size > 12 * MB
                        or entry.file_size > 200 * max(1, entry.compress_size)):
                    raise ParseError("archive_limit")
                if (key in names or name != entry.orig_filename or ":" in name
                        or "\\" in name or set(name.rstrip("/").split("/")) & {"", ".", ".."}
                        or S_ISLNK(entry.external_attr >> 16) or entry.flag_bits & 1
                        or entry.compress_type not in (ZIP_STORED, ZIP_DEFLATED)
                        or key.endswith((".bin", ".exe", ".dll", ".js", ".vbs", ".com"))
                        or "activex/" in key or "embeddings/" in key):
                    raise ParseError("unsafe_archive")
                names.add(key)
                # Read each bounded member for CRC verification. Never unpack to disk
                # or resolve arbitrary OPC relationships (including external links).
                payload = package.read(entry)
                if len(payload) != entry.file_size:
                    raise ParseError("invalid_docx")
                if name in {MAIN, STYLES, TYPES, RELS}:
                    parts[name] = safe_xml(payload)
                if key.startswith(("word/header", "word/footer", "word/footnotes",
                                   "word/endnotes", "word/comments", "word/media/")):
                    extra = True
        if not {MAIN, TYPES, RELS} <= parts.keys():
            raise ParseError("invalid_docx")
        if any("macroenabled" in el.get("ContentType", "").lower()
               or "vbaproject" in el.get("ContentType", "").lower() for el in parts[TYPES]):
            raise ParseError("unsafe_archive")
        if not any(el.get("PartName") == "/" + MAIN and el.get("ContentType") == DOCX_TYPE
                   for el in parts[TYPES]):
            raise ParseError("invalid_docx")
        if not any(el.get("Type", "").endswith("/officeDocument")
                   and el.get("Target") in (MAIN, "/" + MAIN)
                   and el.get("TargetMode", "Internal") == "Internal" for el in parts[RELS]):
            raise ParseError("invalid_docx")
        document = parts[MAIN]
        if document.tag != qn("w:document") or document.find(qn("w:body")) is None:
            raise ParseError("invalid_docx")
        # Only hand sanitized main XML to python-docx's typed WordprocessingML API.
        return parse_xml(etree.tostring(document)).body, parts.get(STYLES), extra
    except (BadZipFile, DeflateError, etree.XMLSyntaxError, ValueError, EOFError,
            NotImplementedError, OverflowError, RuntimeError) as exc:
        raise ParseError("invalid_docx") from exc

