from __future__ import annotations

import json
import re
import subprocess
import wave
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pandas as pd
from PIL import Image
from pypdf import PdfReader
from rdflib import Graph, Literal, OWL, RDF, RDFS, URIRef

from ..config import settings

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
DATE_HINT_RE = re.compile(r"^\d{4}-\d{2}-\d{2}")


def _load_structured_dataframe(file_path: Path, fmt: str) -> pd.DataFrame:
    if fmt == "csv":
        return pd.read_csv(file_path)
    if fmt == "xlsx":
        return pd.read_excel(file_path, engine="openpyxl")
    if fmt == "xls":
        return pd.read_excel(file_path, engine="xlrd")
    if fmt in ("json", "jsonld"):
        raw = json.loads(file_path.read_text(encoding="utf-8"))
        if isinstance(raw, list):
            return pd.json_normalize(raw)
        if isinstance(raw, dict):
            if "@graph" in raw and isinstance(raw["@graph"], list):
                return pd.json_normalize(raw["@graph"])
            for k, v in raw.items():
                if isinstance(v, list) and v and isinstance(v[0], dict):
                    return pd.json_normalize(v)
            return pd.json_normalize([raw])
    raise ValueError(f"Unsupported structured format: {fmt}")


def is_real_numeric_series(series: pd.Series) -> bool:
    """Return True only for genuine numeric dtypes, excluding bool / nullable boolean."""
    if pd.api.types.is_bool_dtype(series):
        return False
    if not pd.api.types.is_numeric_dtype(series):
        return False
    sample = series.dropna().head(20)
    if not sample.empty and any(isinstance(v, (bool, np.bool_)) for v in sample):
        return False
    return True


def safe_float_series(series: pd.Series) -> pd.Series:
    """Coerce numeric non-boolean series to finite float64 values for safe quantile/IQR ops."""
    if not is_real_numeric_series(series):
        return pd.Series([], dtype="float64")
    nums = pd.to_numeric(series, errors="coerce").replace([np.inf, -np.inf], np.nan).dropna()
    return nums.astype("float64")


def _profile_structured(file_path: Path, fmt: str) -> dict[str, Any]:
    df = _load_structured_dataframe(file_path, fmt)
    total_records = int(len(df))
    total_columns = int(len(df.columns))
    if total_records > 0:
        try:
            duplicate_rows = int(df.duplicated().sum())
        except TypeError:
            duplicate_rows = int(df.astype(str).duplicated().sum())
    else:
        duplicate_rows = 0

    schema_info: list[dict[str, Any]] = []
    total_missing = 0
    total_outliers = 0
    total_invalid_formats = 0
    distributions: dict[str, Any] = {}

    for col in df.columns:
        series = df[col]
        missing_count = int(series.isna().sum() + (series.dropna().astype(str).str.strip() == "").sum())
        non_null = series.dropna()
        try:
            unique_count = int(non_null.nunique())
        except TypeError:
            unique_count = int(non_null.astype(str).nunique())
        total_missing += missing_count

        # Outlier detection via IQR strictly on non-boolean finite float64 numeric columns
        outlier_count = 0
        num_vals = safe_float_series(non_null)
        if len(num_vals) >= 4:
            q1 = float(num_vals.quantile(0.25))
            q3 = float(num_vals.quantile(0.75))
            iqr = q3 - q1
            if iqr > 0:
                lower, upper = q1 - 1.5 * iqr, q3 + 1.5 * iqr
                outlier_count = int(((num_vals < lower) | (num_vals > upper)).sum())
        total_outliers += outlier_count

        # Invalid format heuristics based on column name
        col_lower = str(col).lower()
        invalid_fmt = 0
        if "email" in col_lower:
            invalid_fmt = int(sum(1 for v in non_null.astype(str) if v.strip() and not EMAIL_RE.match(v.strip())))
        elif "date" in col_lower or "time" in col_lower:
            parsed_dates = pd.to_datetime(non_null, errors="coerce")
            invalid_fmt = int(parsed_dates.isna().sum())
        total_invalid_formats += invalid_fmt

        top_values = (
            non_null.astype(str).value_counts().head(5).to_dict() if len(non_null) > 0 else {}
        )
        distributions[str(col)] = top_values

        col_entry: dict[str, Any] = {
            "column": str(col),
            "dtype": str(series.dtype),
            "missing_count": missing_count,
            "missing_pct": round((missing_count / total_records) * 100, 2) if total_records else 0.0,
            "unique_count": unique_count,
            "outlier_count": outlier_count,
            "invalid_format_count": invalid_fmt,
            "top_values": top_values,
        }
        if len(num_vals) > 0:
            vmin, vmax, vmean = float(num_vals.min()), float(num_vals.max()), float(num_vals.mean())
            if all(np.isfinite(x) for x in (vmin, vmax, vmean)):
                col_entry.update({
                    "min": vmin,
                    "max": vmax,
                    "mean": round(vmean, 4),
                })
        schema_info.append(col_entry)

    return {
        "profile_summary": {
            "total_records": total_records,
            "total_columns": total_columns,
            "column_names": [str(c) for c in df.columns],
            "missing_values_total": total_missing,
            "duplicate_rows": duplicate_rows,
            "outliers_total": total_outliers,
            "invalid_formats_total": total_invalid_formats,
        },
        "schema_info": schema_info,
        "statistics": {
            "completeness_ratio": round(
                1.0 - (total_missing / max(total_records * max(total_columns, 1), 1)), 4
            ),
            "value_distributions": distributions,
        },
        "extracted_text": None,
        "media_specs": {},
        "semantic_stats": {},
    }


def _profile_semantic(file_path: Path, fmt: str) -> dict[str, Any]:
    rdf_fmt = {"rdf": "xml", "owl": "xml", "ttl": "turtle", "nt": "nt", "jsonld": "json-ld"}[fmt]
    g = Graph()
    g.parse(str(file_path), format=rdf_fmt)

    subjects = set(g.subjects())
    predicates = set(g.predicates())
    objects = set(g.objects())
    literals = [o for o in objects if isinstance(o, Literal)]
    entity_types = sorted({str(o) for _, _, o in g.triples((None, RDF.type, None))})
    object_props = sorted({str(p) for s, p, o in g if isinstance(o, URIRef) and p != RDF.type})
    datatype_props = sorted({str(p) for s, p, o in g if isinstance(o, Literal)})
    ontology_refs = sorted(
        {
            str(o)
            for _, p, o in g
            if p in (OWL.imports, RDFS.isDefinedBy, RDFS.subClassOf) and isinstance(o, URIRef)
        }
    )
    namespaces = [{"prefix": str(p), "uri": str(ns)} for p, ns in g.namespaces()]

    semantic_stats = {
        "total_triples": len(g),
        "unique_subjects": len(subjects),
        "unique_predicates": len(predicates),
        "unique_objects": len(objects),
        "entity_types": entity_types,
        "relationship_types": [str(p) for p in sorted(predicates, key=str)],
        "literal_count": len(literals),
        "datatype_properties": datatype_props,
        "object_properties": object_props,
        "ontology_references": ontology_refs,
        "namespaces": namespaces,
    }
    return {
        "profile_summary": {
            "total_triples": len(g),
            "unique_subjects": len(subjects),
            "unique_predicates": len(predicates),
            "unique_objects": len(objects),
            "entity_type_count": len(entity_types),
        },
        "schema_info": [
            {"property": p, "kind": "ObjectProperty"} for p in object_props
        ] + [
            {"property": p, "kind": "DatatypeProperty"} for p in datatype_props
        ],
        "statistics": semantic_stats,
        "extracted_text": None,
        "media_specs": {},
        "semantic_stats": semantic_stats,
    }


def _profile_document(file_path: Path, fmt: str) -> dict[str, Any]:
    text = ""
    doc_meta: dict[str, Any] = {}
    if fmt == "pdf":
        reader = PdfReader(str(file_path))
        meta = reader.metadata or {}
        doc_meta = {
            "page_count": len(reader.pages),
            "metadata": {str(k).lstrip("/"): str(v) for k, v in meta.items() if v},
        }
        text = "\n\n".join((page.extract_text() or "") for page in reader.pages)
    elif fmt == "docx":
        from .docx_helper import extract_docx_content

        info = extract_docx_content(file_path.read_bytes())
        paras = info["paragraphs"]
        text = "\n".join(paras)
        doc_meta = {
            "paragraph_count": len(paras),
            "table_count": info["table_count"],
            "author": info["author"],
            "title": info["title"],
        }
    elif fmt == "txt":
        text = file_path.read_text(encoding="utf-8", errors="replace")
        doc_meta = {"line_count": text.count("\n") + 1}
    else:
        raw = file_path.read_bytes()
        # Basic printable extraction for legacy OLE2 .doc
        text = " ".join(re.findall(r"[A-Za-z0-9.,;:'\"()\-/\s]{6,}", raw.decode("latin-1", errors="ignore")))
        doc_meta = {"legacy_doc": True}

    words = re.findall(r"\b\w+\b", text)
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    duplicate_lines = len(lines) - len(set(lines))
    return {
        "profile_summary": {
            "character_count": len(text),
            "word_count": len(words),
            "non_empty_lines": len(lines),
            "duplicate_lines": duplicate_lines,
            **doc_meta,
        },
        "schema_info": [],
        "statistics": {"word_count": len(words), "duplicate_lines": duplicate_lines},
        "extracted_text": text[:200000],
        "media_specs": {},
        "semantic_stats": {},
    }


def _profile_image(file_path: Path, fmt: str) -> dict[str, Any]:
    with Image.open(file_path) as pil_img:
        width, height = pil_img.size
        mode = pil_img.mode
        exif = {str(k): str(v) for k, v in (pil_img.getexif() or {}).items()}
    img = cv2.imread(str(file_path))
    if img is None:
        raise ValueError("Unable to decode image with OpenCV.")
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    laplacian_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(np.mean(gray))
    contrast = float(np.std(gray))
    # High-frequency noise estimate via median-filtered residual
    median = cv2.medianBlur(gray, 3)
    noise_sigma = float(np.std(gray.astype(np.float32) - median.astype(np.float32)))

    specs = {
        "width": width,
        "height": height,
        "aspect_ratio": round(width / max(height, 1), 4),
        "color_mode": mode,
        "format": fmt.upper(),
        "sharpness_laplacian_var": round(laplacian_var, 2),
        "mean_brightness": round(brightness, 2),
        "contrast_std": round(contrast, 2),
        "estimated_noise_sigma": round(noise_sigma, 2),
        "exif_tag_count": len(exif),
    }
    return {
        "profile_summary": specs,
        "schema_info": [],
        "statistics": specs,
        "extracted_text": None,
        "media_specs": specs,
        "semantic_stats": {},
    }


def _ffprobe_json(file_path: Path) -> dict[str, Any]:
    if not settings.ffmpeg_path:
        return {}
    ffmpeg = Path(settings.ffmpeg_path)
    ffprobe = ffmpeg.with_name("ffprobe.exe" if ffmpeg.suffix == ".exe" else "ffprobe")
    if ffprobe.exists():
        cmd = [str(ffprobe), "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(file_path)]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        if proc.returncode == 0 and proc.stdout:
            return json.loads(proc.stdout)
    # Fallback: parse `ffmpeg -i` stderr when bundled imageio-ffmpeg has no standalone ffprobe
    proc = subprocess.run([str(ffmpeg), "-i", str(file_path)], capture_output=True, text=True, timeout=15)
    stderr = proc.stderr or ""
    dur_m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", stderr)
    duration = 0.0
    if dur_m:
        duration = int(dur_m.group(1)) * 3600 + int(dur_m.group(2)) * 60 + float(dur_m.group(3))
    sr_m = re.search(r"(\d+)\s*Hz", stderr)
    ch_m = re.search(r"\b(mono|stereo|\d+\s*channels)\b", stderr)
    codec_a = re.search(r"Audio:\s*([^,\s]+)", stderr)
    codec_v = re.search(r"Video:\s*([^,\s]+)", stderr)
    return {
        "parsed_from_ffmpeg": True,
        "duration_seconds": round(duration, 3),
        "sample_rate": int(sr_m.group(1)) if sr_m else None,
        "channels_label": ch_m.group(1) if ch_m else None,
        "audio_codec": codec_a.group(1) if codec_a else None,
        "video_codec": codec_v.group(1) if codec_v else None,
    }


def _profile_audio(file_path: Path, fmt: str) -> dict[str, Any]:
    specs: dict[str, Any] = {"format": fmt.upper()}
    if fmt == "wav":
        with wave.open(str(file_path), "rb") as wf:
            frames = wf.getnframes()
            sr = wf.getframerate()
            ch = wf.getnchannels()
            sw = wf.getsampwidth()
            raw = wf.readframes(min(frames, sr * 60))
        if sw == 2 and raw:
            samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
            peak = float(np.max(np.abs(samples))) if samples.size else 0.0
            rms = float(np.sqrt(np.mean(samples ** 2))) if samples.size else 0.0
            clipped = int(np.sum(np.abs(samples) >= 0.999))
            silence_ratio = float(np.mean(np.abs(samples) < 0.01)) if samples.size else 0.0
        else:
            peak, rms, clipped, silence_ratio = 0.0, 0.0, 0, 0.0
        specs.update({
            "duration_seconds": round(frames / float(sr), 3) if sr else 0.0,
            "sample_rate": sr,
            "channels": ch,
            "sample_width_bytes": sw,
            "peak_amplitude": round(peak, 4),
            "rms_level": round(rms, 4),
            "clipped_samples": clipped,
            "silence_ratio": round(silence_ratio, 4),
        })
    else:
        probe = _ffprobe_json(file_path)
        if "streams" in probe:
            astream = next((s for s in probe["streams"] if s.get("codec_type") == "audio"), {})
            fmt_info = probe.get("format", {})
            specs.update({
                "duration_seconds": round(float(fmt_info.get("duration", 0) or 0), 3),
                "sample_rate": int(astream.get("sample_rate", 0) or 0),
                "channels": int(astream.get("channels", 0) or 0),
                "codec": astream.get("codec_name"),
                "bit_rate": int(fmt_info.get("bit_rate", 0) or 0),
            })
        else:
            specs.update(probe)
    return {
        "profile_summary": specs,
        "schema_info": [],
        "statistics": specs,
        "extracted_text": None,
        "media_specs": specs,
        "semantic_stats": {},
    }


def _profile_video(file_path: Path, fmt: str) -> dict[str, Any]:
    cap = cv2.VideoCapture(str(file_path))
    if not cap.isOpened():
        raise ValueError("Unable to open video stream.")
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
    fourcc_int = int(cap.get(cv2.CAP_PROP_FOURCC) or 0)
    fourcc = "".join([chr((fourcc_int >> 8 * i) & 0xFF) for i in range(4)]).strip("\x00")
    ok, first_frame = cap.read()
    brightness = 0.0
    sharpness = 0.0
    if ok and first_frame is not None:
        gray = cv2.cvtColor(first_frame, cv2.COLOR_BGR2GRAY)
        brightness = float(np.mean(gray))
        sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    cap.release()

    probe = _ffprobe_json(file_path)
    has_audio = bool(probe.get("audio_codec")) or any(
        s.get("codec_type") == "audio" for s in probe.get("streams", [])
    )
    duration = round(frame_count / fps, 3) if fps > 0 and frame_count > 0 else probe.get("duration_seconds", 0.0)
    specs = {
        "format": fmt.upper(),
        "width": width,
        "height": height,
        "resolution": f"{width}x{height}",
        "fps": round(fps, 2),
        "frame_count": frame_count,
        "duration_seconds": duration,
        "codec": probe.get("video_codec") or fourcc or "unknown",
        "has_audio_stream": has_audio,
        "audio_codec": probe.get("audio_codec"),
        "sample_frame_brightness": round(brightness, 2),
        "sample_frame_sharpness": round(sharpness, 2),
    }
    return {
        "profile_summary": specs,
        "schema_info": [],
        "statistics": specs,
        "extracted_text": None,
        "media_specs": specs,
        "semantic_stats": {},
    }


def profile_dataset_file(file_path: Path, category: str, fmt: str) -> dict[str, Any]:
    if category == "STRUCTURED" and fmt != "jsonld":
        return _profile_structured(file_path, fmt)
    if category == "SEMANTIC" or fmt == "jsonld":
        return _profile_semantic(file_path, fmt)
    if category == "DOCUMENT":
        return _profile_document(file_path, fmt)
    if category == "IMAGE":
        return _profile_image(file_path, fmt)
    if category == "AUDIO":
        return _profile_audio(file_path, fmt)
    if category == "VIDEO":
        return _profile_video(file_path, fmt)
    raise ValueError(f"Unsupported category {category}")
