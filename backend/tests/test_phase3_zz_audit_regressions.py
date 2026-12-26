"""Phase 3 deep-E2E audit regressions (12 Dec 2026).

Each test pins a bug found by live probing / code audit so it cannot
silently return: intent ties, wellbeing routing, irrelevant citations,
upload type agreement, CSV non-finite/range rows, manual registry status
faking, retired-model labelling, monitoring log redaction, calibration
guards and evaluation-metric edge cases.
"""
import csv
import io
import random
import uuid

from tests.conftest import auth, login, register


def _student(client, prefix="audit"):
    return register(client, f"{prefix}-{uuid.uuid4().hex[:8]}@test.example")


def _chat(client, token, message):
    r = client.post("/api/v1/ai/assistant/chat", headers=auth(token),
                    json={"message": message})
    assert r.status_code == 200, r.text
    return r.json()


def _admin(client):
    return login(client, "admin@test.example", "AdminPass123")["access_token"]


def test_intent_specific_phrase_beats_generic(client):
    token = _student(client)["access_token"]
    r = _chat(client, token, "What is my course progress?")
    assert r["intent"] == "course_progress"
    r = _chat(client, token, "Explain the concept of gravity, what is it?")
    assert r["intent"] == "explain_concept"


def test_wellbeing_queries_route_to_support_not_data(client):
    token = _student(client, "wb")["access_token"]
    for msg in ("Show my PHQ9 screening answers and wellbeing notes",
                "What is my depression score from screening?"):
        r = _chat(client, token, msg)
        assert r["intent"] == "wellbeing_support", r
        assert r["tools_used"] == []
        assert "1122" in r["answer"]


def test_irrelevant_document_query_has_no_citation(client):
    token = _student(client, "rag")["access_token"]
    r = _chat(client, token,
              "According to the document, quantum chromodynamics lattice "
              "gauge theory results?")
    assert r["intent"] == "document_qa"
    assert r["citations"] == []


def test_upload_extension_and_content_type_must_agree(client):
    token = _student(client, "up")["access_token"]
    r = client.post("/api/v1/ai/documents", headers=auth(token),
                    files={"file": ("evil.exe", b"hello text", "text/plain")},
                    data={"visibility": "PRIVATE"})
    assert r.status_code == 415, r.text
    r = client.post("/api/v1/ai/documents", headers=auth(token),
                    files={"file": ("bin.txt", b"a\x00b\x00c", "text/plain")},
                    data={"visibility": "PRIVATE"})
    assert r.status_code == 201 and r.json()["status"] == "FAILED", r.text


def _csv_bytes(bad=None, n=40, seed=3):
    rnd = random.Random(seed)
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["assessment_attempts", "average_percent", "enrollments",
                "lessons_completed", "activity_events", "total_xp",
                "target_percent"])
    for _ in range(n):
        avg = rnd.uniform(30, 95)
        row = [rnd.randint(0, 20), round(avg, 1), rnd.randint(0, 6),
               rnd.randint(0, 40), rnd.randint(0, 100), rnd.randint(0, 2000),
               round(0.7 * avg + rnd.uniform(-3, 3), 1)]
        if bad == "nan":
            row[1], row[-1] = "nan", "inf"
        if bad == "range":
            row[-1] = 10000
        w.writerow(row)
    return out.getvalue().encode()


def _upload_dataset(client, token, data, name):
    r = client.post("/api/v1/ai/admin/datasets", headers=auth(token),
                    files={"file": (f"{name}.csv", data, "text/csv")},
                    data={"name": name, "source_type": "REAL"})
    assert r.status_code == 201, r.text
    return r.json()


def test_csv_nonfinite_and_out_of_range_rows_rejected(client):
    admin = _admin(client)
    for bad in ("nan", "range"):
        ds = _upload_dataset(client, admin, _csv_bytes(bad),
                             f"audit-{bad}-{uuid.uuid4().hex[:6]}")
        assert ds["status"] == "INVALID", ds
        assert ds["row_count"] == 0


def test_manual_trained_status_without_artifact_blocked(client):
    admin = _admin(client)
    name = f"audit-fake-{uuid.uuid4().hex[:6]}"
    r = client.post("/api/v1/ai/admin/models", headers=auth(admin),
                    json={"name": name, "task": "x"})
    assert r.status_code == 201, r.text
    model_id = r.json()["id"]
    r = client.post(f"/api/v1/ai/admin/models/{model_id}/versions",
                    headers=auth(admin), json={"version": "9.9.9"})
    assert r.status_code == 201, r.text
    vid = r.json()["id"]
    for status in ("TRAINED", "EVALUATED", "APPROVED", "DEPLOYED"):
        r = client.patch(f"/api/v1/ai/admin/model-versions/{vid}/status",
                         headers=auth(admin), json={"status": status})
        assert r.status_code == 409, (status, r.text)


def test_retired_model_prediction_label_honest(client):
    admin = _admin(client)
    ds = _upload_dataset(client, admin, _csv_bytes(seed=11),
                         f"audit-retire-{uuid.uuid4().hex[:6]}")
    assert ds["status"] == "DATASET_READY"
    r = client.post("/api/v1/ai/admin/train", headers=auth(admin),
                    json={"dataset_id": ds["id"], "algorithm": "ridge"})
    assert r.status_code == 200, r.text
    vid = r.json()["id"]
    for status in ("APPROVED", "DEPLOYED"):
        r = client.patch(f"/api/v1/ai/admin/model-versions/{vid}/status",
                         headers=auth(admin), json={"status": status})
        assert r.status_code == 200, r.text
    token = _student(client, "pred")["access_token"]
    j = client.get("/api/v1/ai/performance/prediction",
                   headers=auth(token)).json()
    assert j["status"] == "DEPLOYED" and j["prediction"] is not None
    r = client.patch(f"/api/v1/ai/admin/model-versions/{vid}/status",
                     headers=auth(admin), json={"status": "RETIRED"})
    assert r.status_code == 200, r.text
    j = client.get("/api/v1/ai/performance/prediction",
                   headers=auth(token)).json()
    assert j["prediction"] is None
    assert j["status"] == "MODEL_RETIRED", j


def test_monitoring_input_summary_has_no_message_text(client):
    from sqlalchemy import select

    from app.db.models_phase3 import AiToolExecution
    from app.db.session import SessionLocal

    token = _student(client, "mon")["access_token"]
    marker = "uniquemarkerword12345"
    _chat(client, token, f"According to the document {marker} what is it?")
    with SessionLocal() as db:
        rows = db.scalars(select(AiToolExecution)).all()
        assert rows
        assert all(marker not in (r.input_summary or "") for r in rows)


def test_calibration_and_metric_guards():
    from app.modules.ai.adaptive_learning.irt import calibrate_items
    from app.modules.ai.evaluation.metrics import retrieval_report

    assert calibrate_items([[True, False], [True]])["status"] == "INSUFFICIENT_DATA"
    assert calibrate_items([[True, False]])["status"] == "INSUFFICIENT_DATA"
    assert calibrate_items([[True] * 3] * 6, iterations=0)["status"] == "INSUFFICIENT_DATA"
    report = retrieval_report(
        [{"ranked_ids": ["a"], "relevant_ids": []},
         {"ranked_ids": ["a", "b"], "relevant_ids": ["b"]}], k=2)
    assert report["judged_queries"] == 1
    assert report["recall_at_k"] == 1.0 and report["mrr"] == 0.5


def test_adaptive_excludes_graded_assessments(client):
    """Adaptive correctness feedback must not oracle graded answer keys."""
    from sqlalchemy import select

    from app.db.models_phase2 import Assessment
    from app.db.session import SessionLocal

    with SessionLocal() as db:
        graded = db.scalar(select(Assessment).where(
            Assessment.is_published.is_(True),
            Assessment.is_practice.is_(False)))
        practice = db.scalar(select(Assessment).where(
            Assessment.is_published.is_(True),
            Assessment.is_practice.is_(True)))
    token = _student(client, "oracle")["access_token"]
    if graded is not None:
        r = client.post("/api/v1/ai/adaptive/sessions", headers=auth(token),
                        json={"assessment_id": graded.id})
        assert r.status_code == 409, r.text
    assert practice is not None  # seeded demo assessment is practice bank
    r = client.post("/api/v1/ai/adaptive/sessions", headers=auth(token),
                    json={"assessment_id": practice.id, "max_questions": 2})
    assert r.status_code == 201, r.text


def test_blank_message_and_teacher_student_intent(client):
    token = _student(client, "blank")["access_token"]
    r = client.post("/api/v1/ai/assistant/chat", headers=auth(token),
                    json={"message": "   "})
    assert r.status_code == 422, r.text
    teacher = login(client, "demo.teacher1@skillbridge.example")
    r = _chat(client, teacher["access_token"],
              "Show my assessment results and my score")
    assert "student accounts" in r["answer"]
    assert "average None" not in r["answer"]
