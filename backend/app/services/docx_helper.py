from __future__ import annotations

import io
import zipfile
from xml.etree import ElementTree as ET

W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def extract_docx_content(raw_bytes: bytes) -> dict:
    """Extract paragraphs and metadata from a DOCX archive using python-docx or stdlib OOXML fallback."""
    try:
        import docx

        d = docx.Document(io.BytesIO(raw_bytes))
        paras = [p.text for p in d.paragraphs if p.text is not None]
        return {
            "paragraphs": paras,
            "table_count": len(d.tables),
            "author": d.core_properties.author or "",
            "title": d.core_properties.title or "",
        }
    except Exception:
        with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
            if "word/document.xml" not in zf.namelist():
                raise ValueError("Missing word/document.xml in DOCX archive.")
            root = ET.fromstring(zf.read("word/document.xml"))
            paras: list[str] = []
            for p_elem in root.iter(f"{W_NS}p"):
                texts = [t.text for t in p_elem.iter(f"{W_NS}t") if t.text]
                paras.append("".join(texts))
            table_count = sum(1 for _ in root.iter(f"{W_NS}tbl"))
            return {
                "paragraphs": paras,
                "table_count": table_count,
                "author": "",
                "title": "",
            }


def create_docx_bytes(paragraphs: list[str]) -> bytes:
    """Create a valid OOXML DOCX file from text paragraphs."""
    try:
        import docx

        d = docx.Document()
        for p in paragraphs:
            d.add_paragraph(p)
        buf = io.BytesIO()
        d.save(buf)
        return buf.getvalue()
    except Exception:
        from xml.sax.saxutils import escape

        body_xml = "".join(f"<w:p><w:r><w:t xml:space=\"preserve\">{escape(p)}</w:t></w:r></w:p>" for p in paragraphs)
        doc_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            f"<w:body>{body_xml}</w:body></w:document>"
        )
        content_types = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            "</Types>"
        )
        rels = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            "</Relationships>"
        )
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("[Content_Types].xml", content_types)
            zf.writestr("_rels/.rels", rels)
            zf.writestr("word/document.xml", doc_xml)
        return buf.getvalue()
