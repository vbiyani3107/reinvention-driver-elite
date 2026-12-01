from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest

from app.agents_fallback.meeting_text import (
    MAX_CHARS,
    MAX_LINES,
    MeetingTextError,
    docx_text,
    number_lines,
    read_summary_file,
)
from scripts.make_sample_meetings import make_docx_bytes

MEETINGS = Path(__file__).resolve().parents[2] / "sample-data" / "meetings"
HERO_MD = MEETINGS / "hero-nashville-healthcare-recap.md"
HERO_DOCX = MEETINGS / "hero-nashville-healthcare-recap.docx"

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _zip(files: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


def _document(body: str) -> str:
    return f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="{W}"><w:body>{body}</w:body></w:document>'


def test_reads_txt_and_md_as_utf8():
    content = "\ufeffPrice: €40 per user\nsecond line\n".encode("utf-8")
    for name in ("notes.txt", "recap.md", "RECAP.MD"):
        text = read_summary_file(name, content)
        assert text.startswith("Price: €40")
        assert number_lines(text) == ["Price: €40 per user", "second line"]


def test_refuses_text_that_is_not_utf8():
    with pytest.raises(MeetingTextError, match="UTF-8"):
        read_summary_file("notes.txt", "Preis: 40 €".encode("cp1252"))


def test_refuses_files_over_one_megabyte():
    with pytest.raises(MeetingTextError, match="larger than 1 MB"):
        read_summary_file("notes.txt", b"a" * 1_000_001)


def test_docx_round_trip_keeps_line_numbers():
    md = HERO_MD.read_text(encoding="utf-8")
    lines = number_lines(docx_text(make_docx_bytes(md)))
    assert lines == number_lines(md)
    assert lines[8].startswith("- Agreed scope: 200")
    assert lines[5] == "Account: Nashville Healthcare"


def test_docx_text_keeps_tabs_breaks_and_paragraph_order():
    body = (
        "<w:p><w:r><w:t>Date:</w:t><w:tab/><w:t>24 November 2026</w:t></w:r></w:p>"
        "<w:p/>"
        "<w:p><w:r><w:t xml:space=\"preserve\">first </w:t></w:r><w:r><w:t>part</w:t><w:br/><w:t>second</w:t></w:r></w:p>"
        "<w:tbl><w:tr><w:tc><w:p><w:r><w:t>in a table</w:t></w:r></w:p></w:tc></w:tr></w:tbl>"
    )
    content = _zip({"word/document.xml": _document(body)})
    assert docx_text(content) == "Date:\t24 November 2026\n\nfirst part\nsecond\nin a table"


def test_committed_hero_docx_matches_the_md():
    md_lines = number_lines(HERO_MD.read_text(encoding="utf-8"))
    docx_lines = number_lines(read_summary_file(HERO_DOCX.name, HERO_DOCX.read_bytes()))
    assert docx_lines == md_lines


def test_refuses_other_file_types():
    for name in ("recap.pdf", "offer.xlsx", "recap.doc", "noextension"):
        with pytest.raises(MeetingTextError, match=r"Upload a \.txt, \.md or \.docx file\."):
            read_summary_file(name, b"hello")


def test_refuses_bad_docx():
    unreadable = "The file is not a readable Word document."
    with pytest.raises(MeetingTextError, match=unreadable):
        read_summary_file("recap.docx", b"not a zip at all")
    with pytest.raises(MeetingTextError, match=unreadable):
        read_summary_file("recap.docx", _zip({"word/other.xml": "<x/>"}))
    with pytest.raises(MeetingTextError, match=unreadable):
        read_summary_file("recap.docx", _zip({"word/document.xml": "<w:document><w:body>"}))

    doctype = (
        '<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol">]>'
        f'<w:document xmlns:w="{W}"><w:body><w:p><w:r><w:t>&lol;</w:t></w:r></w:p></w:body></w:document>'
    )
    with pytest.raises(MeetingTextError, match=unreadable):
        read_summary_file("recap.docx", _zip({"word/document.xml": doctype}))

    huge = _document("<w:p><w:r><w:t>x</w:t></w:r></w:p>") + " " * 5_000_001
    packed = _zip({"word/document.xml": huge})
    assert len(packed) < 1_000_000
    with pytest.raises(MeetingTextError, match="too large"):
        read_summary_file("recap.docx", packed)


def test_refuses_empty_and_too_long_text():
    for empty in ("", "   ", "\n\n \t\n"):
        with pytest.raises(MeetingTextError, match="The summary is empty."):
            number_lines(empty)
    too_long = r"The summary is too long \(over 300 lines or 20,000 characters\)\."
    with pytest.raises(MeetingTextError, match=too_long):
        number_lines("x\n" * (MAX_LINES + 1))
    with pytest.raises(MeetingTextError, match=too_long):
        number_lines("x" * (MAX_CHARS + 1))
    assert len(number_lines("x\n" * MAX_LINES)) == MAX_LINES


def test_blank_lines_keep_their_numbers():
    assert number_lines("first\r\n\r\n  \nfourth  \n") == ["first", "", "", "fourth"]
    hero = number_lines(HERO_MD.read_text(encoding="utf-8"))
    assert hero[6] == ""
    assert hero[7] == "Key points"
    assert hero[9].startswith("- Lars offered a 10% discount")


def test_every_sample_file_reads_and_is_marked_in_the_readme():
    readme = (MEETINGS / "README.md").read_text(encoding="utf-8")
    assert "Synthetic" in readme and "fictional" in readme
    samples = sorted(p for p in MEETINGS.iterdir() if p.suffix in (".md", ".txt", ".docx") and p.name != "README.md")
    assert len(samples) == 12
    for path in samples:
        lines = number_lines(read_summary_file(path.name, path.read_bytes()))
        assert lines[0].strip(), path.name
        assert path.name in readme, path.name
