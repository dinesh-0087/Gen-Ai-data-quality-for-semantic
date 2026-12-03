from __future__ import annotations

import os
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

_TMP_DIR = Path(tempfile.mkdtemp(prefix="dq_phase5_test_"))
os.environ["DATA_DIR"] = str(_TMP_DIR / "data")
os.environ["SQLITE_DB_PATH"] = str(_TMP_DIR / "data" / "test5.db")
os.environ["STORAGE_DIR"] = str(_TMP_DIR / "storage")
os.environ["TEMP_DIR"] = str(_TMP_DIR / "tmp")

from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402

init_db()
client = TestClient(app)


def test_phase5_analytics_and_multiformat_reports():
    token = client.post(
        "/api/auth/login", json={"email": "analyst@semanticdq.local", "password": "Analyst@1234"}
    ).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Upload document + semantic graph + structured dataset
    doc_bytes = b"Semantic Web Quality Report.\nSemantic Web Quality Report.\nMissing   spaces  here.\n"
    ttl_bytes = (
        b"@prefix ex: <http://example.org/> .\n"
        b"@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
        b"ex:Item1 a ex:Resource ; ex:relatedTo ex:Item2 .\n"
        b"ex:Item2 a ex:Resource ; rdfs:label \"Item Two\" .\n"
    )
    up = client.post(
        "/api/datasets/upload",
        headers=headers,
        files=[
            ("files", ("notes.txt", doc_bytes, "text/plain")),
            ("files", ("semantic.ttl", ttl_bytes, "text/turtle")),
        ],
    )
    assert up.status_code == 201
    doc_id = up.json()["uploaded"][0]["dataset"]["id"]
    ttl_id = up.json()["uploaded"][1]["dataset"]["id"]

    # Build KG + run repairs
    assert client.post(f"/api/knowledge-graph/{ttl_id}/build", headers=headers).status_code == 200
    assert client.post(f"/api/repairs/{doc_id}/run", headers=headers).status_code == 200
    assert client.post(f"/api/repairs/{ttl_id}/run", headers=headers).status_code == 200

    # Generate PDF, CSV, XLSX, JSON, and RDF_TTL reports
    for fmt in ("PDF", "CSV", "XLSX", "JSON", "RDF_TTL"):
        rep = client.post(f"/api/reports/{ttl_id}/generate", headers=headers, json={"format": fmt})
        assert rep.status_code == 201, f"Failed {fmt}: {rep.text}"
        rep_id = rep.json()["report"]["id"]
        signed = client.get(f"/api/reports/{rep_id}/signed-url", headers=headers).json()
        dl = client.get(signed["download_url"])
        assert dl.status_code == 200
        assert len(dl.content) > 0
        if fmt == "PDF":
            assert dl.content.startswith(b"%PDF-")

    # Analytics summary uses real DB records
    an = client.get("/api/analytics/summary", headers=headers)
    assert an.status_code == 200
    kpis = an.json()["kpis"]
    assert kpis["total_uploaded_files"] >= 2
    assert kpis["total_datasets_analysed"] >= 2
    assert kpis["total_triples"] >= 4
    assert len(an.json()["charts"]["before_and_after"]) >= 2
    compared_ids = {item["dataset_id"] for item in an.json()["charts"]["dataset_comparison"]}
    assert doc_id in compared_ids and ttl_id in compared_ids
