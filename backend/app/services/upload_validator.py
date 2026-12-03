from __future__ import annotations

import csv
import io
import json
import re
import wave
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pypdf import PdfReader
from PIL import Image
from rdflib import Graph

from ..config import settings

SUPPORTED_EXTENSIONS: dict[str, tuple[str, str]] = {
    # Documents
    "pdf": ("DOCUMENT", "application/pdf"),
    "doc": ("DOCUMENT", "application/msword"),
    "docx": ("DOCUMENT", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    "txt": ("DOCUMENT", "text/plain"),
    # Structured Data
    "csv": ("STRUCTURED", "text/csv"),
    "xls": ("STRUCTURED", "application/vnd.ms-excel"),
    "xlsx": ("STRUCTURED", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    "json": ("STRUCTURED", "application/json"),
    "jsonld": ("STRUCTURED", "application/ld+json"),
    # Semantic Data
    "rdf": ("SEMANTIC", "application/rdf+xml"),
    "ttl": ("SEMANTIC", "text/turtle"),
    "nt": ("SEMANTIC", "application/n-triples"),
    "owl": ("SEMANTIC", "application/owl+xml"),
    # Images
    "jpg": ("IMAGE", "image/jpeg"),
    "jpeg": ("IMAGE", "image/jpeg"),
    "png": ("IMAGE", "image/png"),
    "webp": ("IMAGE", "image/webp"),
    # Audio
    "mp3": ("AUDIO", "audio/mpeg"),
    "wav": ("AUDIO", "audio/wav"),
    "m4a": ("AUDIO", "audio/mp4"),
    "flac": ("AUDIO", "audio/flac"),
    # Video
    "mp4": ("VIDEO", "video/mp4"),
    "mov": ("VIDEO", "video/quicktime"),
    "avi": ("VIDEO", "video/x-msvideo"),
    "mkv": ("VIDEO", "video/x-matroska"),
}

EXECUTABLE_SIGNATURES = (
    b"MZ",        # PE / Windows EXE / DLL
    b"\x7fELF",   # Linux ELF
    b"\xfe\xed\xfa",
    b"\xca\xfe\xba\xbe",
)

DANGEROUS_XML_PATTERNS = re.compile(rb"<!ENTITY\s|<!DOCTYPE\s+[^>]*SYSTEM", re.IGNORECASE)
MACRO_NAMES = ("vbaproject.bin", "macros/", "activex/")


@dataclass
class ValidationResult:
    valid: bool
    category: str
    format: str
    mime_type: str
    error: str | None = None
    warnings: list[str] | None = None
    preview: dict[str, Any] | None = None


def _is_mostly_text(data: bytes) -> bool:
    if not data:
        return True
    sample = data[:4096]
    if b"\x00" in sample:
        return False
    try:
        sample.decode("utf-8")
        return True
    except UnicodeDecodeError:
        try:
            sample.decode("latin-1")
            non_printable = sum(1 for b in sample if b < 9 or (13 < b < 32))
            return (non_printable / max(len(sample), 1)) < 0.05
        except Exception:
            return False


def _scan_zip_macros_and_bombs(content: bytes) -> str | None:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as zf:
            total_uncompressed = 0
            for info in zf.infolist():
                low = info.filename.lower()
                if any(m in low for m in MACRO_NAMES):
                    return "File contains embedded macros/ActiveX (blocked by security policy)."
                if ".." in info.filename or info.filename.startswith("/"):
                    return "Malformed archive entry path detected."
                total_uncompressed += info.file_size
                if total_uncompressed > 250 * 1024 * 1024:
                    return "Archive expansion exceeds safe decompression limit."
    except zipfile.BadZipFile:
        return "Corrupted or spoofed ZIP-based container."
    return None


def validate_and_preview_upload(filename: str, content: bytes) -> ValidationResult:
    ext = Path(filename).suffix.lower().lstrip(".")
    if ext not in SUPPORTED_EXTENSIONS:
        return ValidationResult(
            valid=False,
            category="UNKNOWN",
            format=ext or "unknown",
            mime_type="application/octet-stream",
            error=f"Unsupported file format '.{ext}'. Allowed categories: Documents, Structured, Semantic, Images, Audio, Video.",
        )

    if not content:
        return ValidationResult(
            valid=False,
            category=SUPPORTED_EXTENSIONS[ext][0],
            format=ext,
            mime_type=SUPPORTED_EXTENSIONS[ext][1],
            error="Uploaded file is empty (0 bytes).",
        )

    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(content) > max_bytes:
        return ValidationResult(
            valid=False,
            category=SUPPORTED_EXTENSIONS[ext][0],
            format=ext,
            mime_type=SUPPORTED_EXTENSIONS[ext][1],
            error=f"File exceeds maximum allowed size of {settings.max_upload_mb} MB.",
        )

    category, mime_type = SUPPORTED_EXTENSIONS[ext]
    warnings: list[str] = []

    # Executable / script masquerading check
    for sig in EXECUTABLE_SIGNATURES:
        if content.startswith(sig):
            return ValidationResult(
                valid=False,
                category=category,
                format=ext,
                mime_type=mime_type,
                error="Executable binary signature detected; upload rejected for security.",
            )

    preview: dict[str, Any] = {"format": ext, "category": category, "size_bytes": len(content)}

    # --- DOCUMENT VALIDATION ---
    if ext == "pdf":
        if not content.lstrip().startswith(b"%PDF-"):
            return ValidationResult(False, category, ext, mime_type, "Invalid PDF header: file is not a genuine PDF.")
        try:
            reader = PdfReader(io.BytesIO(content))
            page_count = len(reader.pages)
            sample_text = "\n".join(
                (reader.pages[i].extract_text() or "")[:1200] for i in range(min(page_count, 2))
            ).strip()
            has_js = bool(re.search(rb"/JS\b|/JavaScript\b", content[:512000]))
            if has_js:
                warnings.append("PDF contains JavaScript action objects; scripts are never executed.")
            preview.update({"pages": page_count, "sample_text": sample_text[:1500]})
        except Exception as exc:
            return ValidationResult(False, category, ext, mime_type, f"Malformed PDF file: {exc}")

    elif ext == "docx":
        if not content.startswith(b"PK\x03\x04"):
            return ValidationResult(False, category, ext, mime_type, "Invalid DOCX signature (expected OOXML ZIP container).")
        err = _scan_zip_macros_and_bombs(content)
        if err:
            return ValidationResult(False, category, ext, mime_type, err)
        try:
            from .docx_helper import extract_docx_content

            info = extract_docx_content(content)
            paras = [p for p in info["paragraphs"] if p.strip()]
            preview.update({"paragraphs": len(paras), "sample_text": "\n".join(paras[:10])[:1500]})
        except Exception as exc:
            return ValidationResult(False, category, ext, mime_type, f"Invalid DOCX structure: {exc}")

    elif ext == "doc":
        # Legacy OLE2 Compound Document Binary Format magic bytes
        if not content.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
            return ValidationResult(False, category, ext, mime_type, "Invalid legacy DOC header (expected OLE2 binary signature).")
        preview.update({"note": "Legacy OLE2 DOC validated."})

    elif ext == "txt":
        if not _is_mostly_text(content):
            return ValidationResult(False, category, ext, mime_type, "File contains binary bytes and is not valid plain text.")
        text = content.decode("utf-8", errors="replace")
        preview.update({"lines": text.count("\n") + 1, "sample_text": text[:1500]})

    # --- STRUCTURED DATA VALIDATION ---
    elif ext == "csv":
        if not _is_mostly_text(content):
            return ValidationResult(False, category, ext, mime_type, "CSV file contains non-text binary bytes.")
        text = content.decode("utf-8", errors="replace")
        try:
            rows = list(csv.reader(io.StringIO(text)))
            if not rows:
                return ValidationResult(False, category, ext, mime_type, "CSV contains no rows.")
            headers = rows[0]
            preview.update({
                "columns": headers,
                "row_count_estimate": max(len(rows) - 1, 0),
                "sample_rows": rows[1:6],
                "semantic_note": "CSV is treated as tabular structured data; use Semantic Mapping to convert to RDF.",
            })
        except Exception as exc:
            return ValidationResult(False, category, ext, mime_type, f"Malformed CSV syntax: {exc}")

    elif ext == "xlsx":
        if not content.startswith(b"PK\x03\x04"):
            return ValidationResult(False, category, ext, mime_type, "Invalid XLSX signature (expected OOXML ZIP container).")
        err = _scan_zip_macros_and_bombs(content)
        if err:
            return ValidationResult(False, category, ext, mime_type, err)
        try:
            import openpyxl

            wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            sheets = list(wb.sheetnames)
            sheet_name = sheets[0]
            ws = wb[sheet_name]
            sample_rows = []
            for idx, row in enumerate(ws.iter_rows(values_only=True)):
                sample_rows.append([str(c) if c is not None else "" for c in row])
                if idx >= 5:
                    break
            wb.close()
            preview.update({"sheets": sheets, "columns": sample_rows[0] if sample_rows else [], "sample_rows": sample_rows[1:6]})
        except Exception as exc:
            return ValidationResult(False, category, ext, mime_type, f"Malformed XLSX workbook: {exc}")

    elif ext == "xls":
        if not content.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
            return ValidationResult(False, category, ext, mime_type, "Invalid XLS header (expected OLE2 binary signature).")
        preview.update({"note": "Legacy XLS workbook validated."})

    elif ext in ("json", "jsonld"):
        if not _is_mostly_text(content):
            return ValidationResult(False, category, ext, mime_type, f"Invalid {ext.upper()}: binary data detected.")
        try:
            parsed = json.loads(content.decode("utf-8"))
            if ext == "jsonld":
                # Check JSON-LD RDF parsing capability
                g = Graph()
                g.parse(data=content.decode("utf-8"), format="json-ld")
                preview.update({"triples": len(g), "has_context": "@context" in str(parsed)[:500]})
            if isinstance(parsed, list):
                preview.update({"record_count": len(parsed), "sample_records": parsed[:5]})
            elif isinstance(parsed, dict):
                preview.update({"keys": list(parsed.keys())[:25], "sample_object": {k: parsed[k] for k in list(parsed.keys())[:8]}})
        except Exception as exc:
            return ValidationResult(False, category, ext, mime_type, f"Malformed {ext.upper()} syntax: {exc}")

    # --- SEMANTIC DATA VALIDATION ---
    elif ext in ("rdf", "ttl", "nt", "owl"):
        if not _is_mostly_text(content):
            return ValidationResult(False, category, ext, mime_type, f"Semantic file .{ext} contains binary content.")
        if DANGEROUS_XML_PATTERNS.search(content[:65536]):
            return ValidationResult(False, category, ext, mime_type, "XXE / External XML Entity declaration blocked by security policy.")
        rdf_fmt = {"rdf": "xml", "owl": "xml", "ttl": "turtle", "nt": "nt"}[ext]
        try:
            g = Graph()
            g.parse(data=content.decode("utf-8"), format=rdf_fmt)
            sample_triples = [{"s": str(s), "p": str(p), "o": str(o)} for s, p, o in list(g)[:8]]
            preview.update({"triples": len(g), "sample_triples": sample_triples})
        except Exception as exc:
            return ValidationResult(False, category, ext, mime_type, f"Invalid RDF ({ext.upper()}) syntax: {exc}")

    # --- IMAGE VALIDATION ---
    elif ext in ("jpg", "jpeg", "png", "webp"):
        sig_ok = (
            (ext in ("jpg", "jpeg") and content.startswith(b"\xff\xd8\xff"))
            or (ext == "png" and content.startswith(b"\x89PNG\r\n\x1a\n"))
            or (ext == "webp" and content[:4] == b"RIFF" and content[8:12] == b"WEBP")
        )
        if not sig_ok:
            return ValidationResult(False, category, ext, mime_type, f"Invalid {ext.upper()} magic bytes; extension does not match file header.")
        try:
            with Image.open(io.BytesIO(content)) as img:
                img.verify()
            with Image.open(io.BytesIO(content)) as img:
                preview.update({"width": img.width, "height": img.height, "mode": img.mode, "image_format": img.format})
        except Exception as exc:
            return ValidationResult(False, category, ext, mime_type, f"Corrupted image file: {exc}")

    # --- AUDIO VALIDATION ---
    elif ext in ("wav", "mp3", "m4a", "flac"):
        if ext == "wav":
            if not (content[:4] == b"RIFF" and content[8:12] == b"WAVE"):
                return ValidationResult(False, category, ext, mime_type, "Invalid WAV magic bytes (expected RIFF/WAVE).")
            try:
                with wave.open(io.BytesIO(content), "rb") as wf:
                    frames = wf.getnframes()
                    rate = wf.getframerate()
                    preview.update({
                        "channels": wf.getnchannels(),
                        "sample_rate": rate,
                        "duration_seconds": round(frames / float(rate), 3) if rate else 0,
                    })
            except Exception as exc:
                return ValidationResult(False, category, ext, mime_type, f"Malformed WAV container: {exc}")
        elif ext == "mp3":
            if not (content.startswith(b"ID3") or (len(content) > 2 and content[0] == 0xFF and (content[1] & 0xE0) == 0xE0)):
                return ValidationResult(False, category, ext, mime_type, "Invalid MP3 header (expected ID3 or MPEG sync frame).")
        elif ext == "flac":
            if not content.startswith(b"fLaC"):
                return ValidationResult(False, category, ext, mime_type, "Invalid FLAC magic bytes (expected fLaC).")
        elif ext == "m4a":
            if b"ftyp" not in content[:32]:
                return ValidationResult(False, category, ext, mime_type, "Invalid M4A container (missing ISO ftyp box).")

    # --- VIDEO VALIDATION ---
    elif ext in ("mp4", "mov", "avi", "mkv"):
        if ext in ("mp4", "mov") and b"ftyp" not in content[:32]:
            return ValidationResult(False, category, ext, mime_type, f"Invalid {ext.upper()} container (missing ftyp box).")
        elif ext == "avi" and not (content[:4] == b"RIFF" and content[8:12] == b"AVI "):
            return ValidationResult(False, category, ext, mime_type, "Invalid AVI header (expected RIFF/AVI).")
        elif ext == "mkv" and not content.startswith(b"\x1a\x45\xdf\xa3"):
            return ValidationResult(False, category, ext, mime_type, "Invalid MKV header (expected EBML magic bytes).")

    return ValidationResult(
        valid=True,
        category=category,
        format=ext,
        mime_type=mime_type,
        warnings=warnings,
        preview=preview,
    )
