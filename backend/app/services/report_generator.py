from __future__ import annotations

import csv
import io
import json
import uuid
from typing import Any

import pandas as pd
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from ..db import db_session, row_to_dict, utc_now
from ..storage import save_private_bytes


def _gather_report_payload(dataset_id: str) -> dict[str, Any]:
    with db_session() as conn:
        ds = row_to_dict(conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone())
        if not ds:
            raise ValueError("Dataset not found.")
        meta = row_to_dict(conn.execute("SELECT * FROM dataset_metadata WHERE dataset_id = ?", (dataset_id,)).fetchone())
        assessments = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM quality_assessments WHERE dataset_id = ? ORDER BY assessed_at ASC", (dataset_id,)
            ).fetchall()
        ]
        issues = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM quality_issues WHERE dataset_id = ? ORDER BY created_at DESC", (dataset_id,)
            ).fetchall()
        ]
        repairs = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM repair_operations WHERE dataset_id = ? ORDER BY created_at ASC", (dataset_id,)
            ).fetchall()
        ]
        repair_results = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM repair_results WHERE dataset_id = ? ORDER BY created_at DESC", (dataset_id,)
            ).fetchall()
        ]
        ai_runs = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM ai_model_runs WHERE dataset_id = ? ORDER BY created_at DESC LIMIT 5", (dataset_id,)
            ).fetchall()
        ]
        kg = row_to_dict(conn.execute("SELECT quality_report, rdf_turtle FROM knowledge_graphs WHERE dataset_id = ?", (dataset_id,)).fetchone())

    before_qa = next((a for a in assessments if a["phase"] == "BEFORE_REPAIR"), assessments[0] if assessments else None)
    after_qa = next((a for a in reversed(assessments) if a["phase"] == "AFTER_REPAIR"), None)
    latest_res = repair_results[0] if repair_results else None

    orig_score = before_qa["overall_score"] if before_qa else None
    final_score = (latest_res["final_score"] if latest_res else None) or (after_qa["overall_score"] if after_qa else orig_score)
    improvement = round(float(final_score) - float(orig_score), 2) if (orig_score is not None and final_score is not None) else 0.0

    ai_recs = []
    for run in ai_runs:
        rj = json.loads(run.get("response_json") or "{}")
        if run["status"] == "COMPLETED" and rj.get("answer"):
            ai_recs.append(f"[{run['model_name']}] {rj['answer'][:500]}")
        elif run.get("error_message"):
            ai_recs.append(f"[{run['model_name']} - {run['status']}] {run['error_message']}")

    return {
        "dataset": ds,
        "profile_summary": json.loads(meta["profile_summary"]) if meta else {},
        "original_filename": ds["original_filename"],
        "file_category": ds["file_category"],
        "processing_date": utc_now(),
        "original_score": orig_score,
        "final_score": final_score,
        "quality_improvement": improvement,
        "issues_detected": issues,
        "corrections_performed": repairs,
        "ai_recommendations": ai_recs or ["No completed generative AI recommendations recorded."],
        "verification_results": json.loads(latest_res["verification_details"]) if latest_res else {},
        "verification_status": latest_res["verification_status"] if latest_res else "NOT_REPAIRED",
        "remaining_issues": [i for i in issues if after_qa and i["assessment_id"] == after_qa["id"]],
        "rdf_turtle": kg["rdf_turtle"] if kg else None,
    }


def generate_dataset_report(dataset_id: str, owner_id: str, report_format: str) -> dict[str, Any]:
    fmt = report_format.upper()
    payload = _gather_report_payload(dataset_id)
    stem = payload["dataset"]["safe_filename"].rsplit(".", 1)[0]

    if fmt == "PDF":
        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=letter)
        y = 760

        def write_line(text: str, bold: bool = False):
            nonlocal y
            if y < 55:
                c.showPage()
                y = 760
            c.setFont("Helvetica-Bold" if bold else "Helvetica", 10 if bold else 9)
            c.drawString(44, y, text[:95])
            y -= 14

        write_line("Generative AI-Driven Data Quality Assessment for Semantic Web Applications", bold=True)
        write_line(f"Original Filename: {payload['original_filename']}")
        write_line(f"File Category: {payload['file_category']} | Format: {payload['dataset']['file_format'].upper()}")
        write_line(f"Report Generated: {payload['processing_date']}")
        write_line(f"Quality Score (Original -> Final): {payload['original_score']} -> {payload['final_score']} (Improvement: {payload['quality_improvement']:+.2f})")
        write_line(f"Verification Status: {payload['verification_status']}")
        y -= 6

        write_line(f"Issues Detected ({len(payload['issues_detected'])})", bold=True)
        for iss in payload["issues_detected"][:25]:
            write_line(f"- [{iss['severity']}] {iss['dimension']}: {iss['issue_description']}")
        y -= 6

        write_line(f"Corrections Performed ({len(payload['corrections_performed'])})", bold=True)
        for op in payload["corrections_performed"][:25]:
            status_lbl = "APPLIED" if op["applied"] else "PRESERVED"
            write_line(f"- [{status_lbl}] {op['operation_type']} ({op['target_location']}): {op['justification']}")
        y -= 6

        write_line("AI Recommendations & Model Status", bold=True)
        for rec in payload["ai_recommendations"][:5]:
            write_line(f"- {rec}")

        c.save()
        out_bytes = buf.getvalue()
        filename = f"{stem}_quality_report.pdf"

    elif fmt == "CSV":
        buf_s = io.StringIO()
        writer = csv.writer(buf_s)
        writer.writerow(["original_filename", "file_category", "processing_date", "original_score", "final_score", "quality_improvement", "verification_status"])
        writer.writerow([
            payload["original_filename"],
            payload["file_category"],
            payload["processing_date"],
            payload["original_score"],
            payload["final_score"],
            payload["quality_improvement"],
            payload["verification_status"],
        ])
        writer.writerow([])
        writer.writerow(["section", "severity_or_type", "dimension_or_location", "description", "action_or_justification"])
        for iss in payload["issues_detected"]:
            writer.writerow(["ISSUE", iss["severity"], iss["dimension"], iss["issue_description"], iss.get("suggested_action", "")])
        for op in payload["corrections_performed"]:
            writer.writerow(["REPAIR", op["operation_type"], op["target_location"], f"{op['before_value']} -> {op['after_value']}", op["justification"]])
        out_bytes = buf_s.getvalue().encode("utf-8")
        filename = f"{stem}_quality_report.csv"

    elif fmt == "XLSX":
        buf = io.BytesIO()
        summary_df = pd.DataFrame([{
            "original_filename": payload["original_filename"],
            "file_category": payload["file_category"],
            "processing_date": payload["processing_date"],
            "original_score": payload["original_score"],
            "final_score": payload["final_score"],
            "quality_improvement": payload["quality_improvement"],
            "verification_status": payload["verification_status"],
        }])
        issues_df = pd.DataFrame(payload["issues_detected"] or [{"info": "No issues detected"}])
        repairs_df = pd.DataFrame(payload["corrections_performed"] or [{"info": "No repair operations"}])
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            summary_df.to_excel(writer, sheet_name="Summary", index=False)
            issues_df.to_excel(writer, sheet_name="Issues", index=False)
            repairs_df.to_excel(writer, sheet_name="Repairs", index=False)
        out_bytes = buf.getvalue()
        filename = f"{stem}_quality_report.xlsx"

    elif fmt == "RDF_TTL":
        ttl = payload["rdf_turtle"]
        if not ttl:
            raise ValueError("No RDF / Knowledge Graph generated for this dataset yet.")
        out_bytes = ttl.encode("utf-8")
        filename = f"{stem}_validated_graph.ttl"

    elif fmt == "JSON":
        out_bytes = json.dumps(payload, indent=2, default=str).encode("utf-8")
        filename = f"{stem}_quality_report.json"

    else:
        raise ValueError(f"Unsupported report format: {fmt}")

    report_id = str(uuid.uuid4())
    storage_path, _full, _sha = save_private_bytes("dq-reports", owner_id, f"{dataset_id}/{report_id}_{filename}", out_bytes)
    now = utc_now()
    summary_json = {
        "original_score": payload["original_score"],
        "final_score": payload["final_score"],
        "quality_improvement": payload["quality_improvement"],
        "issues_count": len(payload["issues_detected"]),
        "repairs_count": len(payload["corrections_performed"]),
    }

    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO generated_reports (
                id, dataset_id, owner_id, report_format, storage_bucket, storage_path,
                filename, file_size_bytes, summary_json, created_at
            ) VALUES (?, ?, ?, ?, 'dq-reports', ?, ?, ?, ?, ?)
            """,
            (report_id, dataset_id, owner_id, fmt, storage_path, filename, len(out_bytes), json.dumps(summary_json), now),
        )
        saved = dict(conn.execute("SELECT * FROM generated_reports WHERE id = ?", (report_id,)).fetchone())
    saved["summary_json"] = summary_json
    return saved
