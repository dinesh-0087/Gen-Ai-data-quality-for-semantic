from __future__ import annotations

import os
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

_TMP_DIR = Path(tempfile.mkdtemp(prefix="dq_phase2_test_"))
os.environ["DATA_DIR"] = str(_TMP_DIR / "data")
os.environ["SQLITE_DB_PATH"] = str(_TMP_DIR / "data" / "test2.db")
os.environ["STORAGE_DIR"] = str(_TMP_DIR / "storage")
os.environ["TEMP_DIR"] = str(_TMP_DIR / "tmp")

from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402

init_db()
client = TestClient(app)


def test_phase2_quality_assessment_shacl_and_knowledge_graph():
    token = client.post(
        "/api/auth/login", json={"email": "analyst@semanticdq.local", "password": "Analyst@1234"}
    ).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Semantic RDF with untyped resource, missing rdfs:label, dangling reference, and functional conflict
    ttl = b"""
@prefix ex: <http://example.org/> .
@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .

ex:Person a rdfs:Class .
ex:hasId a owl:FunctionalProperty .

ex:Alice a ex:Person ;
    ex:hasId "A1" ;
    ex:hasId "A2" ;
    ex:knows ex:MissingGhost .

ex:Dup1 a ex:Person ;
    rdfs:label "Same Name" .

ex:Dup2 a ex:Person ;
    rdfs:label "Same Name" .

ex:UntypedNode rdfs:label "No Type" .
"""
    up = client.post("/api/datasets/upload", headers=headers, files={"files": ("test.ttl", ttl, "text/turtle")})
    assert up.status_code == 201, up.text
    ds_id = up.json()["uploaded"][0]["dataset"]["id"]

    # Run quality assessment (includes pySHACL)
    qa_res = client.post(f"/api/quality/{ds_id}/assess", headers=headers, json={})
    assert qa_res.status_code == 200, qa_res.text
    qa_data = qa_res.json()
    assert qa_data["assessment"]["overall_score"] < 100.0
    assert qa_data["assessment"]["shacl_conforms"] == 0  # Missing rdfs:label on ex:Alice
    rule_ids = {iss["rule_id"] for iss in qa_data["issues"]}
    assert "SEM_CONFLICTING_FUNCTIONAL_VALUES" in rule_ids
    assert "SEM_BROKEN_RELATIONSHIP_DANGLING_URI" in rule_ids
    assert "SEM_DUPLICATE_ENTITY_LABELS" in rule_ids

    # Construct Knowledge Graph
    kg_res = client.post(f"/api/knowledge-graph/{ds_id}/build", headers=headers)
    assert kg_res.status_code == 200, kg_res.text
    kg_data = kg_res.json()
    assert kg_data["graph"]["triple_count"] > 0
    assert kg_data["graph"]["entity_count"] >= 4
    assert kg_data["graph"]["duplicate_entities_detected"] >= 1
    assert all(not e["is_ai_generated"] for e in kg_data["entities"])

    # Export Turtle
    ttl_dl = client.get(f"/api/knowledge-graph/{ds_id}/turtle", headers=headers)
    assert ttl_dl.status_code == 200
    assert "ex:Alice" in ttl_dl.text or "Alice" in ttl_dl.text


def test_boolean_column_profiling_assessment_and_repair():
    """Ensure NumPy 2.x boolean subtract errors never crash profiling, quality assessment, or repairs."""
    token = client.post("/api/auth/guest").json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    bool_csv = (
        b"id,active,verified,score,email\n"
        b"1,true,false,10,alice@example.org\n"
        b"2,false,true,12,bob@example.org\n"
        b"3,true,true,11,carol@example.org\n"
        b"4,false,false,1000,invalid-email\n"
        b"5,true,false,13,eve@example.org\n"
    )
    up = client.post("/api/datasets/upload", headers=headers, files={"files": ("booleans.csv", bool_csv, "text/csv")})
    assert up.status_code == 201, up.text
    item = up.json()["uploaded"][0]
    ds_id = item["dataset"]["id"]
    assert item["dataset"]["status"] == "PROFILED"
    assert item["profile"]["profile_summary"]["total_records"] == 5

    # Re-profile endpoint must succeed
    rp = client.post(f"/api/datasets/{ds_id}/profile", headers=headers)
    assert rp.status_code == 200, rp.text
    assert rp.json()["profile"]["profile_summary"]["total_columns"] == 5

    # Quality assessment must succeed cleanly without numpy boolean subtract errors
    qa = client.post(f"/api/quality/{ds_id}/assess", headers=headers, json={})
    assert qa.status_code == 200, qa.text
    assert qa.json()["assessment"]["overall_score"] >= 0

    # Repair pipeline must succeed cleanly
    rep = client.post(f"/api/repairs/{ds_id}/run", headers=headers)
    assert rep.status_code == 200, rep.text
