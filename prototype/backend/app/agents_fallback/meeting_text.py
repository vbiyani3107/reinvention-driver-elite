"""Meeting summary files → text → numbered lines. Plain code; the standard library reads .docx."""
from __future__ import annotations

import io
import zipfile
import zlib
from pathlib import PurePath
from typing import List
from xml.etree import ElementTree as ET

MAX_FILE_BYTES = 1_000_000
MAX_CHARS = 20_000
MAX_LINES = 300
ALLOWED_SUFFIXES = (".txt", ".md", ".docx")

MAX_DOCUMENT_XML_BYTES = 5_000_000
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_UNREADABLE = "The file is not a readable Word document."


class MeetingTextError(ValueError):
    pass


def read_summary_file(filename: str, content: bytes) -> str:
    suffix = PurePath(filename or "").suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise MeetingTextError("Upload a .txt, .md or .docx file.")
    if len(content) > MAX_FILE_BYTES:
        raise MeetingTextError("The file is larger than 1 MB.")
    if suffix == ".docx":
        return docx_text(content)
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        raise MeetingTextError("The file is not UTF-8 text. Save it as UTF-8 and upload it again.") from e


def docx_text(content: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            info = z.getinfo("word/document.xml")
            if info.file_size > MAX_DOCUMENT_XML_BYTES:
                raise MeetingTextError("The Word document is too large to read.")
            xml = z.read(info)
    except MeetingTextError:
        raise
    except (zipfile.BadZipFile, KeyError, OSError, EOFError, RuntimeError, NotImplementedError, zlib.error) as e:
        raise MeetingTextError(_UNREADABLE) from e
    try:
        decoded = xml.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        raise MeetingTextError(_UNREADABLE) from e
    if "<!DOCTYPE" in decoded.upper():
        raise MeetingTextError(_UNREADABLE)
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as e:
        raise MeetingTextError(_UNREADABLE) from e
    paragraphs: List[str] = []
    _collect(list(root), paragraphs)
    return "\n".join(paragraphs)


def _collect(elements: List[ET.Element], out: List[str]) -> None:
    for element in elements:
        if element.tag == f"{_W}p":
            parts: List[str] = []
            nested: List[ET.Element] = []
            _paragraph(element, parts, nested)
            out.append("".join(parts))
            _collect(nested, out)
        else:
            _collect(list(element), out)


def _paragraph(element: ET.Element, parts: List[str], nested: List[ET.Element]) -> None:
    """Text of one w:p in order; a paragraph nested inside it (a text box) becomes its own line after it."""
    for child in element:
        tag = child.tag
        if tag == f"{_W}p":
            nested.append(child)
        elif tag == f"{_W}t":
            parts.append(child.text or "")
        elif tag == f"{_W}tab":
            parts.append("\t")
        elif tag in (f"{_W}br", f"{_W}cr"):
            parts.append("\n")
        else:
            _paragraph(child, parts, nested)


def number_lines(text: str) -> List[str]:
    """Index 0 is line 1. Blank lines keep their numbers."""
    text = text.lstrip("\ufeff")
    if not text.strip():
        raise MeetingTextError("The summary is empty.")
    lines = [line.rstrip() for line in text.splitlines()]
    if len(text) > MAX_CHARS or len(lines) > MAX_LINES:
        raise MeetingTextError("The summary is too long (over 300 lines or 20,000 characters).")
    return lines
