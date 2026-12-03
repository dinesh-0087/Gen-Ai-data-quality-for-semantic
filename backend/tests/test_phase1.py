from __future__ import annotations

import io
import os
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

# Isolate test DB & storage in temporary directory
_TMP_DIR = Path(tempfile.mkdtemp(prefix="dq_phase1_test_"))
os.environ["DATA_DIR"] = str(_TMP_DIR / "data")
os.environ["SQLITE_DB_PATH"] = str(_TMP_DIR / "data" / "test.db")
os.environ["STORAGE_DIR"] = str(_TMP_DIR / "storage")
os.environ["TEMP_DIR"] = str(_TMP_DIR / "tmp")

from app.main import app  # noqa: E402
from app.db import init_db  # noqa: E402

init_db()
client = TestClient(app)


def _login(email: str, password: str) -> str:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["token"]


def test_phase1_auth_upload_validation_profiling_and_isolation():
    admin_token = _login("admin@semanticdq.local", "Admin@1234")
    analyst_token = _login("analyst@semanticdq.local", "Analyst@1234")

    # 1. Reject spoofed CSV/EXE disguised as PNG
    spoof_res = client.post(
        "/api/datasets/upload",
        headers={"Authorization": f"Bearer {analyst_token}"},
        files={"files": ("fake.png", b"MZ\x90\x00not_a_png", "image/png")},
    )
    assert spoof_res.status_code == 400

    # 2. Upload valid CSV + valid Turtle RDF + valid PNG
    csv_bytes = b"id,name,email,score\n1,Alice,alice@example.org,95\n2,Bob,bad-email,\n2,Bob,bad-email,\n"
    ttl_bytes = (
        b"@prefix ex: <http://example.org/> .\n"
        b"@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .\n"
        b"ex:Alice a ex:Person ; ex:name \"Alice\" ; ex:knows ex:Bob .\n"
    )
    img_buf = io.BytesIO()
    Image.new("RGB", (64, 48), color=(120, 140, 180)).save(img_buf, format="PNG")
    png_bytes = img_buf.getvalue()

    up_res = client.post(
        "/api/datasets/upload",
        headers={"Authorization": f"Bearer {analyst_token}"},
        files=[
            ("files", ("sample.csv", csv_bytes, "text/csv")),
            ("files", ("graph.ttl", ttl_bytes, "text/turtle")),
            ("files", ("photo.png", png_bytes, "image/png")),
        ],
    )
    assert up_res.status_code == 201, up_res.text
    uploaded = up_res.json()["uploaded"]
    assert len(uploaded) == 3

    csv_ds = uploaded[0]["dataset"]
    assert csv_ds["file_category"] == "STRUCTURED"
    assert uploaded[0]["profile"]["profile_summary"]["total_records"] == 3
    assert uploaded[0]["profile"]["profile_summary"]["duplicate_rows"] == 1
    assert uploaded[0]["profile"]["profile_summary"]["missing_values_total"] == 2

    ttl_ds = uploaded[1]["dataset"]
    assert ttl_ds["file_category"] == "SEMANTIC"
    assert uploaded[1]["profile"]["semantic_stats"]["total_triples"] == 3

    png_ds = uploaded[2]["dataset"]
    assert png_ds["file_category"] == "IMAGE"
    assert uploaded[2]["profile"]["media_specs"]["width"] == 64

    # 3. Explicit CSV -> RDF semantic mapping
    map_res = client.post(
        f"/api/datasets/{csv_ds['id']}/convert-semantic",
        headers={"Authorization": f"Bearer {analyst_token}"},
        json={"entity_class": "Student", "subject_column": "id"},
    )
    assert map_res.status_code == 201, map_res.text
    assert map_res.json()["semantic_dataset"]["file_category"] == "SEMANTIC"
    assert map_res.json()["summary"]["triples_generated"] > 0

    # 4. User isolation: Register another user and verify they cannot read analyst's dataset
    reg = client.post(
        "/api/auth/register",
        json={"email": "other@semanticdq.local", "password": "Password@123", "full_name": "Other User"},
    )
    assert reg.status_code == 201
    other_token = reg.json()["token"]
    forbidden = client.get(
        f"/api/datasets/{csv_ds['id']}",
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert forbidden.status_code == 403

    # 5. Signed download works with token, fails without
    signed = client.get(
        f"/api/datasets/{csv_ds['id']}/signed-url",
        headers={"Authorization": f"Bearer {analyst_token}"},
    ).json()
    dl_ok = client.get(signed["download_url"])
    assert dl_ok.status_code == 200
    assert dl_ok.content == csv_bytes

    dl_bad = client.get(f"/api/datasets/{csv_ds['id']}/download?token=invalid.token")
    assert dl_bad.status_code == 403

    # Admin can inspect all datasets
    admin_list = client.get("/api/datasets", headers={"Authorization": f"Bearer {admin_token}"})
    assert admin_list.status_code == 200
    assert len(admin_list.json()["datasets"]) >= 4


def test_open_access_guest_session_no_login_required():
    g1 = client.post("/api/auth/guest")
    assert g1.status_code == 201, g1.text
    t1 = g1.json()["token"]
    assert g1.json()["user"]["role"] == "ANALYST"

    g2 = client.post("/api/auth/guest")
    assert g2.status_code == 201
    t2 = g2.json()["token"]

    up = client.post(
        "/api/datasets/upload",
        headers={"Authorization": f"Bearer {t1}"},
        files={"files": ("public.csv", b"a,b\n1,2\n", "text/csv")},
    )
    assert up.status_code == 201
    ds_id = up.json()["uploaded"][0]["dataset"]["id"]

    # Isolated per public visitor
    assert client.get(f"/api/datasets/{ds_id}", headers={"Authorization": f"Bearer {t2}"}).status_code == 403
