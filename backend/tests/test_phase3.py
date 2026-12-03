from __future__ import annotations

import os
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

_TMP_DIR = Path(tempfile.mkdtemp(prefix="dq_phase3_test_"))
os.environ["DATA_DIR"] = str(_TMP_DIR / "data")
os.environ["SQLITE_DB_PATH"] = str(_TMP_DIR / "data" / "test3.db")
os.environ["STORAGE_DIR"] = str(_TMP_DIR / "storage")
os.environ["TEMP_DIR"] = str(_TMP_DIR / "tmp")
os.environ["OLLAMA_BASE_URL"] = "http://127.0.0.1:19999"  # guaranteed unreachable for honest unavailable test

from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402

init_db()
client = TestClient(app)


def test_phase3_ai_honest_unavailable_and_automatic_repairs():
    token = client.post(
        "/api/auth/login", json={"email": "analyst@semanticdq.local", "password": "Analyst@1234"}
    ).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Upload dirty CSV with duplicates, irregular spacing, mixed casing, valid+invalid dates, invalid email
    csv_bytes = (
        b"id,department,email,joined_date,score\n"
        b"1,  engineering ,alice@example.org,2024/05/01,90\n"
        b"1,  engineering ,alice@example.org,2024/05/01,90\n"
        b"2,Engineering,not-an-email,bad-date,85\n"
        b"3,ENGINEERING,carol@example.org,2024-06-15,92\n"
    )
    up = client.post("/api/datasets/upload", headers=headers, files={"files": ("dirty.csv", csv_bytes, "text/csv")})
    assert up.status_code == 201
    csv_id = up.json()["uploaded"][0]["dataset"]["id"]

    # 2. Honest AI unavailability reporting (no fabricated response)
    ai_res = client.post(
        f"/api/ai/{csv_id}/analyze",
        headers=headers,
        json={"task_type": "EXPLAIN_ISSUES"},
    )
    assert ai_res.status_code == 200
    run = ai_res.json()["run"]
    assert run["status"] == "UNAVAILABLE"
    assert "unavailable" in (run["error_message"] or "").lower()

    # 3. Automatic dataset repair + post-repair verification
    rep_res = client.post(f"/api/repairs/{csv_id}/run", headers=headers)
    assert rep_res.status_code == 200, rep_res.text
    rep = rep_res.json()
    rr = rep["repair_result"]
    assert rr["final_score"] >= rr["original_score"]
    assert rr["uncertain_corrections"] >= 1  # invalid email & unparseable date preserved, not fabricated
    assert rr["verification_status"] in ("PASSED", "PASSED_WITH_WARNINGS")

    # Download cleaned CSV and verify invalid email was preserved (not fabricated) and duplicate removed
    dl_meta = client.get(f"/api/repairs/results/{rr['id']}/signed-url", headers=headers).json()
    cleaned_csv = client.get(dl_meta["download_url"]).text
    assert "not-an-email" in cleaned_csv
    assert cleaned_csv.count("alice@example.org") == 1

    # 4. Deterministic Diagnostics (explicitly non-LLM) works without Ollama/HF_TOKEN
    det_res = client.post(
        f"/api/ai/{csv_id}/deterministic-diagnostics",
        headers=headers,
        json={"task_type": "EXPLAIN_ISSUES"},
    )
    assert det_res.status_code == 200, det_res.text
    det_run = det_res.json()["run"]
    assert det_run["status"] == "COMPLETED"
    assert det_run["provider"] == "deterministic-engine"
    assert det_run["response_json"]["is_llm"] is False

    # 5. Built-in Open-Source Semantic NLP Engine & Auto Cascade work without Ollama/HF_TOKEN
    client.put("/api/ai/config", headers=headers, json={"provider": "auto"})
    for task, extra in [
        ("EXPLAIN_ISSUES", {}),
        ("ANALYZE_SEMANTICS", {}),
        ("EXECUTIVE_SUMMARY", {}),
        ("QA", {"question": "Why did email validation fail?"}),
    ]:
        nlp_res = client.post(
            f"/api/ai/{csv_id}/analyze",
            headers=headers,
            json={"task_type": task, **extra},
        )
        assert nlp_res.status_code == 200, nlp_res.text
        nlp_run = nlp_res.json()["run"]
        assert nlp_run["status"] == "COMPLETED"
        assert nlp_run["provider"] == "builtin-nlp"
        assert nlp_run["model_name"] == "sklearn-tfidf+networkx-synthesizer"
        assert nlp_run["response_json"]["answer"]

    # 6. Token masking check when saving huggingface_api config
    cfg_res = client.put(
        "/api/ai/config",
        headers=headers,
        json={"provider": "huggingface_api", "hf_token": "hf_dummy_secret_value"},
    )
    assert cfg_res.status_code == 200
    assert cfg_res.json()["config"]["hf_token_configured"] is True
    assert "hf_token" not in cfg_res.json()["config"]
    # Restore default ollama provider for other tests
    client.put("/api/ai/config", headers=headers, json={"provider": "ollama"})
