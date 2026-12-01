"""Generate the hero meeting recap as a Word file from its Markdown twin (same lines, same numbers)."""
from __future__ import annotations

import zipfile
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

MEETINGS = Path(__file__).resolve().parents[2] / "sample-data" / "meetings"
HERO = "hero-nashville-healthcare-recap"

# Fixed timestamp so regenerating the file gives the same bytes.
_STAMP = (2026, 11, 24, 0, 0, 0)

_CONTENT_TYPES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/word/document.xml" '
    'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
    "</Types>"
)
_RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" '
    'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
    'Target="word/document.xml"/>'
    "</Relationships>"
)


def _paragraph(line: str) -> str:
    runs = []
    for i, part in enumerate(line.split("\t")):
        if i:
            runs.append("<w:tab/>")
        if part:
            runs.append(f'<w:t xml:space="preserve">{escape(part)}</w:t>')
    return f"<w:p><w:r>{''.join(runs)}</w:r></w:p>" if runs else "<w:p/>"


def make_docx_bytes(text: str) -> bytes:
    body = "".join(_paragraph(line) for line in text.splitlines())
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body}</w:body></w:document>"
    )
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in (("[Content_Types].xml", _CONTENT_TYPES), ("_rels/.rels", _RELS),
                           ("word/document.xml", document)):
            z.writestr(zipfile.ZipInfo(name, date_time=_STAMP), data.encode("utf-8"), zipfile.ZIP_DEFLATED)
    return buf.getvalue()


def main() -> None:
    text = (MEETINGS / f"{HERO}.md").read_text(encoding="utf-8")
    out = MEETINGS / f"{HERO}.docx"
    out.write_bytes(make_docx_bytes(text))
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
