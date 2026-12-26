"""Phase 03 student journey: onboarding, adaptive IRT assessment, results,
learning goals/preferences, authorization, and migration upgrade.

Simulated-student patterns drive the real API; correct answers are read
from the test database only (never via the API, which must not leak them).
"""
import os
import sqlite3
import subprocess
import sys
import tempfile
import uuid

from sqlalchemy import select

from app.db.models_phase03 import SkillQuestion
from app.db.session import SessionLocal
from app.modules.phase03 import engine
from tests.conftest import auth, login, register

_counter = [0]


def _student(client, name="Journey Student"):
    _counter[0] += 1
    email = f"p03-{_counter[0]}-{uuid.uuid4().hex[:8]}@test.example"
    data = register(client, email, role="STUDENT", name=name)
    return data["access_token"]


def _correct_index(question_id):
    with SessionLocal() as db:
        q = db.get(SkillQuestion, question_id)
        return q.correct_option_index, len(__import__("json").loads(q.options_json))


def _answer(client, token, attempt, want_correct):
    q = attempt["current_question"]
    correct, n_options = _correct_index(q["id"])
    selected = correct if want_correct else (correct + 1) % n_options
    r = client.post("/api/v1/phase03/assessment/answer", headers=auth(token),
                    json={"question_id": q["id"],
                          "selected_option_index": selected})
    assert r.status_code == 200, r.text
    return r.json()


def _run_pattern(client, token, pattern):
    """pattern: fn(sequence_number_1based) -> bool correct."""
    r = client.post("/api/v1/phase03/assessment/start", headers=auth(token))
    assert r.status_code == 200, r.text
    attempt = r.json()
    difficulties, categories, seen_ids, thetas = [], [], [], []
    while attempt["current_question"] is not None:
        q = attempt["current_question"]
        assert q["id"] not in seen_ids, "question repeated within attempt"
        seen_ids.append(q["id"])
        difficulties.append(q["difficulty"])
        categories.append(q["category"])
        attempt = _answer(client, token, attempt, pattern(len(seen_ids)))
        thetas.append(attempt["theta"])
        assert len(seen_ids) <= engine.MAX_ITEMS
    assert attempt["ready_to_submit"] is True
    r = client.post("/api/v1/phase03/assessment/submit", headers=auth(token))
    assert r.status_code == 200, r.text
    return {"attempt": attempt, "result": r.json(),
            "difficulties": difficulties, "categories": categories,
            "thetas": thetas}


# --------------------------------------------------------------- onboarding --
def test_onboarding_draft_complete_and_profile_sync(client):
    token = _student(client)
    r = client.get("/api/v1/phase03/onboarding", headers=auth(token))
    assert r.status_code == 200 and r.json()["percent"] == 0

    r = client.put("/api/v1/phase03/onboarding", headers=auth(token), json={
        "academic_level": "BS", "institution": "University of South Asia",
        "degree_program": "Computer Science", "current_semester": "7th Semester",
        "previous_background": "FSc (Pre-Engineering)", "current_step": 2})
    assert r.status_code == 200, r.text
    assert r.json()["percent"] >= 60

    # Incomplete completion is rejected with the missing pieces named.
    r = client.post("/api/v1/phase03/onboarding/complete", headers=auth(token))
    assert r.status_code == 422 and "technical" in r.json()["detail"]

    r = client.put("/api/v1/phase03/onboarding", headers=auth(token), json={
        "technical_skills": {"Programming Languages": "Intermediate",
                             "Algorithms": "Beginner"},
        "programming_languages": ["Python", "JavaScript"],
        "learning_interests": ["Artificial Intelligence", "Web Development"],
        "current_step": 4})
    # Unknown skill name is rejected by validation.
    assert r.status_code == 422

    r = client.put("/api/v1/phase03/onboarding", headers=auth(token), json={
        "technical_skills": {"Programming Languages": "Intermediate",
                             "Data Structures and Algorithms": "Beginner"},
        "programming_languages": ["Python", "JavaScript"],
        "learning_interests": ["Artificial Intelligence", "Web Development"],
        "current_step": 4})
    assert r.status_code == 200, r.text

    r = client.post("/api/v1/phase03/onboarding/complete", headers=auth(token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "COMPLETED" and body["percent"] == 100
    assert body["completed_at"]

    # Draft persists and Phase 2 profile stays in sync (single source).
    again = client.get("/api/v1/phase03/onboarding", headers=auth(token)).json()
    assert again["institution"] == "University of South Asia"
    profile = client.get("/api/v1/phase02/profile", headers=auth(token)).json()
    assert profile["academic_level"] == "BS"
    assert profile["institution"] == "University of South Asia"

    journey = client.get("/api/v1/phase03/journey", headers=auth(token)).json()
    assert journey["onboarding"]["percent"] == 100
    assert any(a["title"] == "Onboarding completed"
               for a in journey["recent_activity"])


def test_onboarding_validation(client):
    token = _student(client)
    r = client.put("/api/v1/phase03/onboarding", headers=auth(token),
                   json={"academic_level": "KINDERGARTEN"})
    assert r.status_code == 422
    r = client.put("/api/v1/phase03/onboarding", headers=auth(token),
                   json={"learning_interests": ["Astrology"]})
    assert r.status_code == 422


# -------------------------------------------------------------- preferences --
def test_preferences_full_flow_and_validation(client):
    token = _student(client)
    r = client.post("/api/v1/phase03/preferences/complete", headers=auth(token))
    assert r.status_code == 422

    r = client.put("/api/v1/phase03/preferences", headers=auth(token), json={
        "goals": ["Become an AI Engineer"], "custom_goal": "Publish a paper",
        "budget": "MEDIUM", "learning_mode": "ONLINE",
        "available_days": ["Monday", "Wednesday", "Friday"],
        "preferred_start": "18:00", "preferred_end": "20:00",
        "daily_minutes": 120, "weekly_hours": 6,
        "research_mode": True, "research_domains": ["Machine Learning"],
        "current_step": 6})
    assert r.status_code == 200, r.text

    r = client.put("/api/v1/phase03/preferences", headers=auth(token),
                   json={"preferred_start": "21:00", "preferred_end": "20:00"})
    assert r.status_code == 422  # end before start

    r = client.post("/api/v1/phase03/preferences/complete", headers=auth(token))
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "COMPLETED" and r.json()["percent"] == 100

    journey = client.get("/api/v1/phase03/journey", headers=auth(token)).json()
    assert journey["preferences"]["goals"] == ["Become an AI Engineer"]
    assert journey["preferences"]["learning_mode"] == "ONLINE"
    assert journey["preferences"]["weekly_hours"] == 6


# ------------------------------------------------------------------- engine --
def test_engine_estimation_monotonic_and_se_shrinks():
    easy = (True, -1.0, 1.2)
    theta1, se1 = engine.estimate_theta([easy])
    theta5, se5 = engine.estimate_theta([easy] * 5)
    theta_wrong, _ = engine.estimate_theta([(False, -1.0, 1.2)] * 5)
    assert theta5 > theta1 > 0 > theta_wrong
    assert se5 < se1 < 1.0
    # Harder correct answers imply higher ability than easy correct answers.
    hard_theta, _ = engine.estimate_theta([(True, 1.2, 1.2)] * 5)
    assert hard_theta > theta5
    assert engine.skill_level(-1.5) == "Beginner"
    assert engine.skill_level(-0.5) == "Elementary"
    assert engine.skill_level(0.3) == "Intermediate"
    assert engine.skill_level(1.4) == "Advanced"
    assert engine.prior_from_technical(None) == 0.0
    assert engine.prior_from_technical({"x": "Advanced"}) > 0
    assert engine.prior_from_technical({"x": "None"}) < 0
    assert engine.classify_category(85) == "STRONG"
    assert engine.classify_category(55) == "INTERMEDIATE"
    assert engine.classify_category(20) == "WEAK"


def test_bank_info_and_no_answer_leak(client):
    token = _student(client)
    r = client.get("/api/v1/phase03/assessment/bank-info", headers=auth(token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total"] >= 90
    assert len(body["categories"]) == 10
    for counts in body["categories"].values():
        assert counts.get("EASY", 0) >= 3
        assert counts.get("MEDIUM", 0) >= 3
        assert counts.get("HARD", 0) >= 3

    r = client.post("/api/v1/phase03/assessment/start", headers=auth(token))
    assert r.status_code == 200, r.text
    payload = r.text
    assert "correct_option_index" not in payload
    assert "explanation" not in payload
    q = r.json()["current_question"]
    assert set(q) == {"id", "category", "difficulty", "prompt", "options"}
    assert len(q["options"]) == 4


# -------------------------------------------------------- simulated patterns --
def test_adaptive_all_correct_rises_to_advanced(client):
    token = _student(client)
    out = _run_pattern(client, token, lambda seq: True)
    result, attempt = out["result"], out["attempt"]
    assert result["score_percent"] == 100.0
    assert result["skill_level"] == "Advanced"
    assert attempt["theta"] > 0.8
    assert engine.MIN_ITEMS <= attempt["answered"] <= engine.MAX_ITEMS
    # Difficulty adapts upward: later questions are harder than early ones.
    assert "HARD" in out["difficulties"][-5:]
    assert out["thetas"][-1] > out["thetas"][0]
    # Category coverage: all 10 categories appear.
    assert set(out["categories"]) == set(engine.CATEGORIES)
    assert result["strong"], "all-correct must produce strong areas"
    assert result["weak"] == []


def test_adaptive_all_wrong_falls_to_beginner(client):
    token = _student(client)
    out = _run_pattern(client, token, lambda seq: False)
    result, attempt = out["result"], out["attempt"]
    assert result["score_percent"] == 0.0
    assert result["skill_level"] == "Beginner"
    assert attempt["theta"] < -1.0
    assert "EASY" in out["difficulties"][-5:]
    assert out["thetas"][-1] < out["thetas"][0]
    assert set(out["categories"]) == set(engine.CATEGORIES)
    assert result["weak"], "all-wrong must produce weak areas"
    assert result["strong"] == []


def test_adaptive_alternating_lands_intermediate(client):
    token = _student(client)
    out = _run_pattern(client, token, lambda seq: seq % 2 == 1)
    result = out["result"]
    assert 30 <= result["score_percent"] <= 70
    assert result["skill_level"] in ("Elementary", "Intermediate")
    assert engine.MIN_ITEMS <= out["attempt"]["answered"] <= engine.MAX_ITEMS
    assert set(out["categories"]) == set(engine.CATEGORIES)
    # Category results cover every category with classifications.
    assert len(result["categories"]) == 10
    assert all(c["classification"] in ("STRONG", "INTERMEDIATE", "WEAK")
               for c in result["categories"])


# ------------------------------------------------------------ attempt rules --
def test_resume_duplicate_submit_and_guards(client):
    token = _student(client)
    attempt = client.post("/api/v1/phase03/assessment/start",
                          headers=auth(token)).json()
    attempt_id = attempt["id"]

    # Early submit is blocked.
    r = client.post("/api/v1/phase03/assessment/submit", headers=auth(token))
    assert r.status_code == 409

    # Answering a non-current question is blocked (no changing history).
    r = client.post("/api/v1/phase03/assessment/answer", headers=auth(token),
                    json={"question_id": str(uuid.uuid4()),
                          "selected_option_index": 0})
    assert r.status_code == 409

    # Answer two, then "interrupt": start again resumes the same attempt.
    attempt = _answer(client, token, attempt, True)
    attempt = _answer(client, token, attempt, False)
    resumed = client.post("/api/v1/phase03/assessment/start",
                          headers=auth(token)).json()
    assert resumed["id"] == attempt_id and resumed["answered"] == 2
    assert len(resumed["answered_items"]) == 2
    assert "correct_option_index" not in str(resumed)

    # Finish, submit, submit again: idempotent, same result.
    while resumed["current_question"] is not None:
        resumed = _answer(client, token, resumed, True)
    first = client.post("/api/v1/phase03/assessment/submit", headers=auth(token))
    assert first.status_code == 200, first.text
    second = client.post("/api/v1/phase03/assessment/submit", headers=auth(token))
    assert second.status_code == 200
    assert second.json()["attempt_id"] == first.json()["attempt_id"]
    assert second.json()["score_percent"] == first.json()["score_percent"]

    # Completed review exposes explanations to the owner only.
    review = client.get(f"/api/v1/phase03/assessment/attempts/{attempt_id}",
                        headers=auth(token)).json()
    assert review["review"] and review["review"][0]["explanation"]

    # Retake creates a new attempt; history keeps both.
    retake = client.post("/api/v1/phase03/assessment/start",
                         headers=auth(token)).json()
    assert retake["id"] != attempt_id
    history = client.get("/api/v1/phase03/assessment/attempts",
                         headers=auth(token)).json()["items"]
    assert len(history) >= 2


def test_cross_student_and_other_role_blocked(client):
    token_a = _student(client)
    out = _run_pattern(client, token_a, lambda seq: True)
    attempt_id = out["result"]["attempt_id"]

    token_b = _student(client)
    r = client.get(f"/api/v1/phase03/assessment/attempts/{attempt_id}",
                   headers=auth(token_b))
    assert r.status_code == 404
    # B has no results of their own.
    assert client.get("/api/v1/phase03/assessment/results",
                      headers=auth(token_b)).json()["result"] is None

    teacher = login(client, "demo.teacher1@skillbridge.example",
                    "DemoPass123")["access_token"]
    for path in ("/api/v1/phase03/onboarding", "/api/v1/phase03/journey",
                 "/api/v1/phase03/assessment/results"):
        assert client.get(path, headers=auth(teacher)).status_code == 403
    assert client.post("/api/v1/phase03/assessment/start",
                       headers=auth(teacher)).status_code == 403
    assert client.get("/api/v1/phase03/journey").status_code in (401, 403)


def test_journey_dashboard_aggregate(client):
    token = _student(client)
    journey = client.get("/api/v1/phase03/journey", headers=auth(token)).json()
    assert journey["assessment"]["status"] == "NOT_STARTED"
    assert journey["assessment"]["latest"] is None
    _run_pattern(client, token, lambda seq: seq % 3 != 0)
    journey = client.get("/api/v1/phase03/journey", headers=auth(token)).json()
    assert journey["assessment"]["status"] == "COMPLETED"
    assert journey["assessment"]["latest"]["score_percent"] is not None
    assert journey["assessment"]["latest"]["skill_level"]


# ---------------------------------------------------------------- migration --
def test_migration_upgrade_from_phase02_with_legacy_rows():
    tmp = tempfile.mkdtemp(prefix="skillbridge-p03-mig-")
    db_path = f"{tmp}/mig.db"
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{db_path}"}
    backend = os.path.join(os.path.dirname(__file__), "..")

    def alembic(*args):
        r = subprocess.run([sys.executable, "-m", "alembic", *args],
                           cwd=backend, env=env, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr + r.stdout
        return r

    alembic("upgrade", "a7b8c9d0e1f2")
    conn = sqlite3.connect(db_path)
    cols = conn.execute("PRAGMA table_info(users)").fetchall()
    values = {}
    for _, name, ctype, notnull, default, _pk in cols:
        if default is not None:
            continue
        if name == "id":
            values[name] = str(uuid.uuid4())
        elif name == "email":
            values[name] = "legacy@test.example"
        elif notnull:
            values[name] = 0 if "INT" in (ctype or "") or "BOOL" in (ctype or "") \
                else "legacy"
    conn.execute(
        f"INSERT INTO users ({','.join(values)}) "
        f"VALUES ({','.join('?' * len(values))})", list(values.values()))
    conn.commit(); conn.close()

    alembic("upgrade", "head")
    conn = sqlite3.connect(db_path)
    tables = {r[0] for r in conn.execute(
        "select name from sqlite_master where type='table'")}
    for expected in ("student_onboarding", "student_preferences",
                     "skill_questions", "skill_attempts", "skill_responses",
                     "skill_category_results"):
        assert expected in tables
    assert conn.execute("select count(*) from users").fetchone()[0] == 1
    conn.close()

    alembic("downgrade", "a7b8c9d0e1f2")
    alembic("upgrade", "head")
