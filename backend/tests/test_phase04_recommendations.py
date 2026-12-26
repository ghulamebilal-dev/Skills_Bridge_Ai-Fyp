"""Phase 04 hybrid recommendations + learning paths.

Fixtures are created directly in the test DB (verified teachers/mentors,
assessment results) or through the real API (students, preferences,
feedback). No demo interaction signals exist; CF tests seed explicit
InteractionSignal rows for registered student users.
"""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.core.security import hash_password
from app.db.models import (ListingStatus, ResearcherProfile, Role,
                           ServiceKind, TeacherProfile, TeacherService,
                           TeachingMode, User, VerificationStatus)
from app.db.models_phase03 import (SkillAttempt, SkillCategoryResult,
                                   StudentOnboarding, StudentPreferences)
from app.db.models_phase04 import (CatalogResource, InteractionSignal,
                                   RecommendationRun)
from app.db.session import SessionLocal
from tests.conftest import auth, register

_counter = [0]


def _student(client, name="P04 Student"):
    _counter[0] += 1
    email = f"p04-{_counter[0]}-{uuid.uuid4().hex[:8]}@test.example"
    data = register(client, email, role="STUDENT", name=name)
    return data["access_token"], email


def _user_id(email):
    with SessionLocal() as db:
        return db.scalar(select(User).where(User.email == email)).id


def _set_profile(user_id, interests=None, goals=None, budget="MEDIUM",
                 mode="ONLINE", days=None, weekly=6, skills=None,
                 research=False, domains=None):
    with SessionLocal() as db:
        db.add(StudentOnboarding(
            user_id=user_id, academic_level="BS", institution="Test Uni",
            degree_program="BS Computer Science", current_semester="5",
            technical_skills=json.dumps(skills or {"Programming Languages": "Intermediate"}),
            programming_languages=json.dumps(["Python"]),
            learning_interests=json.dumps(interests or ["Artificial Intelligence"]),
            status="COMPLETED"))
        db.add(StudentPreferences(
            user_id=user_id, goals=json.dumps(goals or ["Become an AI Engineer"]),
            budget=budget, learning_mode=mode,
            available_days=json.dumps(days or ["Monday", "Wednesday"]),
            preferred_start="18:00", preferred_end="20:00",
            daily_minutes=90, weekly_hours=weekly, research_mode=research,
            research_domains=json.dumps(domains or []), status="COMPLETED"))
        db.commit()


def _assessment(user_id, categories):
    """categories: {category: percent}"""
    with SessionLocal() as db:
        attempt = SkillAttempt(
            user_id=user_id, status="COMPLETED", theta=0.4,
            standard_error=0.3, total_questions=20, correct_count=12,
            score_percent=60.0, skill_level="Intermediate",
            completed_at=datetime.now(timezone.utc))
        db.add(attempt)
        db.flush()
        for category, percent in categories.items():
            classification = ("STRONG" if percent >= 70 else
                              "WEAK" if percent < 40 else "INTERMEDIATE")
            db.add(SkillCategoryResult(
                attempt_id=attempt.id, category=category, asked=2,
                correct=round(percent / 50), percent=float(percent),
                classification=classification))
        db.commit()


def _teacher(name, headline, expertise, hourly=1500, verified=True, bio=None):
    with SessionLocal() as db:
        email = f"p04t-{uuid.uuid4().hex[:10]}@test.example"
        user = User(email=email, password_hash=hash_password("TeacherPass123"),
                    full_name=name, role=Role.TEACHER, email_verified=True)
        db.add(user)
        db.flush()
        profile = TeacherProfile(
            user_id=user.id, headline=headline, bio=bio or headline,
            qualifications="MS Computer Science", experience_years=7,
            teaching_mode=TeachingMode.ONLINE, hourly_price_pkr=hourly,
            expertise=expertise, rating_avg=4.8, rating_count=25,
            verification_status=(VerificationStatus.VERIFIED if verified
                                 else VerificationStatus.PENDING))
        db.add(profile)
        db.commit()
        return profile.id


def _mentor(name, interests, verified=True):
    with SessionLocal() as db:
        email = f"p04m-{uuid.uuid4().hex[:10]}@test.example"
        user = User(email=email, password_hash=hash_password("MentorPass123"),
                    full_name=name, role=Role.RESEARCHER, email_verified=True)
        db.add(user)
        db.flush()
        profile = ResearcherProfile(
            user_id=user.id, headline="Research mentor",
            bio="Guides research students.", institution="Test University",
            research_interests=json.dumps(interests),
            expertise=", ".join(interests), experience_years=9,
            weekly_availability=json.dumps(
                [{"weekday": 0, "start": "18:00", "end": "20:00"}]),
            verification_status=(VerificationStatus.VERIFIED if verified
                                 else VerificationStatus.PENDING))
        db.add(profile)
        db.commit()
        return profile.id


def _course(teacher_id, title, description, price=8000):
    with SessionLocal() as db:
        service = TeacherService(
            teacher_id=teacher_id, kind=ServiceKind.COURSE, title=title,
            description=description, level_code="BS", price_pkr=price,
            duration_minutes=600, mode=TeachingMode.ONLINE,
            status=ListingStatus.APPROVED)
        db.add(service)
        db.commit()
        return service.id


def _overview(client, token):
    r = client.get("/api/v1/phase04/overview", headers=auth(token))
    assert r.status_code == 200, r.text
    return r.json()


# ------------------------------------------------------------- profile --
def test_profile_build_completeness_and_refresh(client):
    token, email = _student(client)
    uid = _user_id(email)
    cold = _overview(client, token)
    assert cold["profile"]["cold_start"] is True
    assert cold["profile"]["completeness"] < 50
    assert cold["methodology"]["embedding_label"].startswith("hashing embeddings")
    assert "not a success probability" in cold["methodology"]["note"]
    version_before = cold["profile_version"]

    _set_profile(uid)
    _assessment(uid, {"Data Structures": 20, "Artificial Intelligence": 85})
    warm = _overview(client, token)
    assert warm["profile"]["completeness"] == 100
    assert warm["profile"]["weak_areas"] == ["Data Structures"]
    assert warm["profile"]["strong_areas"] == ["Artificial Intelligence"]
    assert warm["profile"]["latest_score"] == 60.0
    assert warm["profile_version"] > version_before

    # Preference change is picked up by hash-check on read (auto-refresh).
    with SessionLocal() as db:
        prefs = db.scalar(select(StudentPreferences).where(
            StudentPreferences.user_id == uid))
        prefs.budget = "FREE"
        db.commit()
    refreshed = client.get("/api/v1/phase04/profile", headers=auth(token)).json()
    assert refreshed["budget"] == "FREE"
    assert refreshed["version"] > warm["profile_version"]


def test_overview_item_shape_and_breakdown(client):
    token, email = _student(client)
    _set_profile(_user_id(email))
    data = _overview(client, token)
    assert set(data["recommendations"]) == {"teachers", "courses",
                                            "mentors", "resources"}
    item = data["recommendations"]["courses"][0]
    for field in ("kind", "item_id", "title", "subtitle", "description",
                  "initials", "match_score", "breakdown", "reasons",
                  "saved", "feedback_actions", "meta"):
        assert field in item, field
    assert 0 <= item["match_score"] <= 100
    weights = [item["breakdown"][c]["weight"] for c in
               ("content", "collaborative", "skill_gap", "goal", "budget",
                "availability")]
    assert abs(sum(weights) - 1.0) < 0.01
    assert isinstance(item["breakdown"]["feedback_adjustment"], (int, float))
    assert 1 <= len(item["reasons"]) <= 4
    for field in ("price_pkr", "hourly_price_pkr", "rating", "rating_count",
                  "experience_years", "qualifications", "expertise",
                  "subjects", "availability_summary", "availability",
                  "verified", "mode", "level", "difficulty",
                  "duration_hours", "provider", "is_sample", "subject",
                  "required_skills", "research_interests", "institution",
                  "overview", "source", "view_url"):
        assert field in item["meta"], field


# -------------------------------------------------------------- ranking --
def test_content_ranking_relevant_beats_irrelevant(client):
    token, email = _student(client)
    _set_profile(_user_id(email), interests=["Machine Learning"],
                 goals=["Become an AI Engineer"])
    ai_teacher = _teacher("AI Tutor P04", "Machine learning and AI specialist",
                          "machine learning, deep learning, artificial intelligence, python")
    cooking = _teacher("Cooking Tutor P04", "Culinary arts instructor",
                       "cooking, baking, pastry, kitchen skills")
    r = client.get("/api/v1/phase04/recommendations/teachers",
                   headers=auth(token))
    assert r.status_code == 200, r.text
    items = {i["item_id"]: i for i in r.json()["items"]}
    assert items[ai_teacher]["match_score"] > items[cooking]["match_score"]
    assert (items[ai_teacher]["breakdown"]["content"]["score"]
            > items[cooking]["breakdown"]["content"]["score"])


def test_unverified_teacher_and_mentor_excluded(client):
    token, email = _student(client)
    _set_profile(_user_id(email))
    pending_teacher = _teacher("Pending P04", "AI tutor", "machine learning",
                               verified=False)
    pending_mentor = _mentor("Pending Mentor P04", ["Artificial Intelligence"],
                             verified=False)
    teachers = client.get("/api/v1/phase04/recommendations/teachers",
                          headers=auth(token)).json()["items"]
    mentors = client.get("/api/v1/phase04/recommendations/mentors",
                         headers=auth(token)).json()["items"]
    assert pending_teacher not in {i["item_id"] for i in teachers}
    assert pending_mentor not in {i["item_id"] for i in mentors}
    detail = client.get(f"/api/v1/phase04/detail/teacher/{pending_teacher}",
                        headers=auth(token))
    assert detail.status_code == 404


def test_over_budget_downrank_and_hard_exclude(client):
    token, email = _student(client)
    _set_profile(_user_id(email), budget="LOW")  # hourly cap 2000, course 10000
    cheap = _teacher("Cheap AI P04", "Machine learning tutor",
                     "machine learning python", hourly=1500)
    pricey = _teacher("Pricey AI P04", "Machine learning tutor",
                      "machine learning python", hourly=5000)  # >cap, <3x cap
    excluded = _teacher("Excluded AI P04", "Machine learning tutor",
                        "machine learning python", hourly=9000)  # >3x cap
    items = {i["item_id"]: i for i in client.get(
        "/api/v1/phase04/recommendations/teachers",
        headers=auth(token)).json()["items"]}
    assert excluded not in items
    assert items[cheap]["match_score"] > items[pricey]["match_score"]
    assert items[cheap]["breakdown"]["budget"]["score"] == 1.0
    assert items[pricey]["breakdown"]["budget"]["score"] < 1.0


def test_collaborative_filtering_and_cold_start(client):
    # Target shares a signal on item A with 5 other students who also
    # signal item B; B must get a collaborative component > 0.
    with SessionLocal() as db:
        catalog = {r.slug: r.id for r in db.scalars(select(CatalogResource))}
    shared, boosted = catalog["python-foundations-course"], catalog["ml-fundamentals-course"]
    token, email = _student(client)
    uid = _user_id(email)
    _set_profile(uid)
    with SessionLocal() as db:
        db.add(InteractionSignal(user_id=uid, kind="course", item_id=shared,
                                 signal_type="LIKE", weight=2.0))
        db.commit()
    for _ in range(5):
        _, other_email = _student(client)
        other_id = _user_id(other_email)
        with SessionLocal() as db:
            db.add(InteractionSignal(user_id=other_id, kind="course",
                                     item_id=shared, signal_type="LIKE",
                                     weight=2.0))
            db.add(InteractionSignal(user_id=other_id, kind="course",
                                     item_id=boosted, signal_type="LIKE",
                                     weight=2.0))
            db.commit()
    items = {i["item_id"]: i for i in client.get(
        "/api/v1/phase04/recommendations/courses",
        headers=auth(token)).json()["items"]}
    assert items[boosted]["breakdown"]["collaborative"]["score"] > 0
    assert items[boosted]["breakdown"]["collaborative"]["weight"] > 0

    # Cold-start student (no signals): collaborative weight scaled to 0,
    # remainder redistributed to content, ranking still returns items.
    cold_token, _ = _student(client)
    data = _overview(client, cold_token)
    assert data["methodology"]["weights"]["collaborative"] == 0.0
    assert data["methodology"]["weights"]["content"] > 0.30
    assert data["recommendations"]["courses"]


def test_feedback_suppress_boost_and_saved(client):
    token, email = _student(client)
    _set_profile(_user_id(email))
    courses = client.get("/api/v1/phase04/recommendations/courses",
                         headers=auth(token)).json()["items"]
    target, liked = courses[0], courses[5]
    before = liked["match_score"]

    r = client.post("/api/v1/phase04/feedback", headers=auth(token), json={
        "kind": "course", "item_id": target["item_id"],
        "action": "NOT_INTERESTED"})
    assert r.status_code == 200, r.text
    r = client.post("/api/v1/phase04/feedback", headers=auth(token), json={
        "kind": "course", "item_id": liked["item_id"], "action": "LIKE"})
    assert r.json()["actions"] == ["LIKE"]
    r = client.post("/api/v1/phase04/feedback", headers=auth(token), json={
        "kind": "course", "item_id": liked["item_id"], "action": "SAVE"})
    assert r.json()["saved"] is True

    after = {i["item_id"]: i for i in client.get(
        "/api/v1/phase04/recommendations/courses",
        headers=auth(token)).json()["items"]}
    assert target["item_id"] not in after
    assert after[liked["item_id"]]["match_score"] > before
    assert after[liked["item_id"]]["breakdown"]["feedback_adjustment"] == 10.0
    assert after[liked["item_id"]]["saved"] is True

    saved = client.get("/api/v1/phase04/saved", headers=auth(token)).json()
    assert liked["item_id"] in {i["item_id"] for i in saved["items"]}


def test_alternatives_differ_and_regenerate_rate_limit(client):
    token, email = _student(client)
    _set_profile(_user_id(email))
    first = _overview(client, token)
    top_before = {i["item_id"] for i in first["recommendations"]["courses"][:3]}
    r = client.post("/api/v1/phase04/regenerate", headers=auth(token),
                    json={"alternatives": True})
    assert r.status_code == 200, r.text
    alt_top = {i["item_id"] for i in r.json()["recommendations"]["courses"][:3]}
    assert alt_top.isdisjoint(top_before)
    # Immediate non-alternatives regenerate is rate limited (2s window).
    r = client.post("/api/v1/phase04/regenerate", headers=auth(token),
                    json={"alternatives": False})
    assert r.status_code == 429


def test_filters(client):
    token, email = _student(client)
    _set_profile(_user_id(email), budget="PREMIUM")
    free = client.get("/api/v1/phase04/recommendations/courses?price=free",
                      headers=auth(token)).json()["items"]
    assert free and all((i["meta"]["price_pkr"] or 0) == 0 for i in free)
    searched = client.get(
        "/api/v1/phase04/recommendations/courses?search=machine%20learning",
        headers=auth(token)).json()["items"]
    # Search matches title/description/topics/required skills.
    assert searched and searched[0]["title"] == "Machine Learning Fundamentals"
    capped = client.get(
        "/api/v1/phase04/recommendations/teachers?max_price=2000",
        headers=auth(token)).json()["items"]
    assert all((i["meta"]["hourly_price_pkr"] or 0) <= 2000 for i in capped)


# --------------------------------------------------------- learning path --
def test_learning_path_ai_goal_skip_remediation_and_math(client):
    token, email = _student(client)
    uid = _user_id(email)
    _set_profile(uid, weekly=10,
                 skills={"Programming Languages": "Advanced",
                         "Artificial Intelligence": "Intermediate"})
    # Strong AI (>=70) skips AI milestones; weak Computer Networks is not in
    # the AI template, so a remediation milestone is inserted early.
    _assessment(uid, {"Artificial Intelligence": 85, "Computer Networks": 20,
                      "Programming Fundamentals": 55})
    r = client.post("/api/v1/phase04/learning-path/generate",
                    headers=auth(token),
                    json={"goal": "Become an AI Engineer"})
    assert r.status_code == 200, r.text
    path = r.json()
    topics = [m["topic"] for m in path["milestones"]]
    assert topics[0] == "Python Programming"
    assert topics[1] == "Remediation: Computer Networks"
    assert topics.index("Machine Learning Fundamentals") < \
        topics.index("Deep Learning") < topics.index("AI Capstone Project")
    ml = next(m for m in path["milestones"]
              if m["topic"] == "Machine Learning Fundamentals")
    assert "Deep Learning" not in ml["prerequisites"]
    assert ml["status"] == "SKIPPED" and "proficiency" in ml["skip_reason"]
    python_m = path["milestones"][0]
    assert python_m["status"] == "SKIPPED"  # Advanced onboarding skill
    import math
    assert path["estimated_weeks"] == math.ceil(
        path["remaining_hours"] / 10)
    assert path["next_topic"]["topic"] == "Remediation: Computer Networks"
    assert any(m["resources"] for m in path["milestones"])

    # Milestone patch updates progress.
    target = path["next_topic"]
    r = client.patch(f"/api/v1/phase04/learning-path/milestones/{target['id']}",
                     headers=auth(token), json={"status": "COMPLETED"})
    assert r.status_code == 200, r.text
    updated = r.json()
    assert updated["completed_count"] == 1
    assert updated["progress_percent"] > path["progress_percent"]

    download = client.get("/api/v1/phase04/learning-path/download",
                          headers=auth(token))
    assert download.status_code == 200
    assert "skillbridge-learning-path.md" in \
        download.headers["content-disposition"]
    assert "# Learning Path: Become an AI Engineer" in download.text
    assert "Remediation: Computer Networks" in download.text


def test_learning_path_all_goals(client):
    from app.modules.phase04.learning_path import TEMPLATES
    from app.modules.phase04.profile_analysis import GOALS
    assert set(TEMPLATES) == set(GOALS)
    assert len(TEMPLATES["Become an AI Engineer"]) == 10
    for goal, milestones in TEMPLATES.items():
        assert 8 <= len(milestones) <= 10, goal


# --------------------------------------------------------------- mentors --
def test_mentor_express_interest_and_duplicate(client):
    token, email = _student(client)
    _set_profile(_user_id(email), research=True,
                 domains=["Artificial Intelligence"])
    mentor_id = _mentor("AI Mentor P04", ["Artificial Intelligence",
                                          "Machine Learning"])
    body = {"topic": "Final year project guidance", "message": "Hello"}
    r = client.post(f"/api/v1/phase04/mentors/{mentor_id}/express-interest",
                    headers=auth(token), json=body)
    assert r.status_code == 201, r.text
    first_id = r.json()["id"]
    r = client.post(f"/api/v1/phase04/mentors/{mentor_id}/express-interest",
                    headers=auth(token), json=body)
    assert r.status_code == 200
    assert r.json()["id"] == first_id
    pending = _mentor("Pending Mentor2 P04", ["AI"], verified=False)
    r = client.post(f"/api/v1/phase04/mentors/{pending}/express-interest",
                    headers=auth(token), json=body)
    assert r.status_code == 404


# -------------------------------------------------------------- security --
def test_security_roles_and_cross_student(client):
    teacher = register(client, f"p04-role-{uuid.uuid4().hex[:8]}@test.example",
                       role="TEACHER", name="Role Teacher")
    r = client.get("/api/v1/phase04/overview",
                   headers=auth(teacher["access_token"]))
    assert r.status_code == 403

    token_a, email_a = _student(client)
    _set_profile(_user_id(email_a))
    path = client.post("/api/v1/phase04/learning-path/generate",
                       headers=auth(token_a), json={}).json()
    token_b, _ = _student(client)
    milestone_id = path["milestones"][0]["id"]
    r = client.patch(f"/api/v1/phase04/learning-path/milestones/{milestone_id}",
                     headers=auth(token_b), json={"status": "COMPLETED"})
    assert r.status_code == 404
    r = client.get("/api/v1/phase04/detail/course/does-not-exist",
                   headers=auth(token_a))
    assert r.status_code == 404


def test_evaluation_module():
    from app.modules.phase04.evaluation import run_evaluation
    result = run_evaluation()
    assert result["simulated"] is True
    assert result["catalog_size"] == 24
    assert set(result["fixtures"]) == {
        "ai_goal_weak_data_structures", "web_goal", "research_oriented",
        "cold_start", "free_budget"}
    for metrics in result["fixtures"].values():
        for key in ("precision_at_5", "precision_at_10", "recall_at_10",
                    "ndcg_at_10"):
            assert 0.0 <= metrics[key] <= 1.0
    assert 0.0 <= result["coverage_at_10"] <= 1.0
    print("evaluation averages:", result["averages"],
          "coverage:", result["coverage_at_10"])


def test_generate_performance(client):
    token, email = _student(client)
    _set_profile(_user_id(email))
    started = time.perf_counter()
    data = _overview(client, token)
    elapsed_ms = (time.perf_counter() - started) * 1000
    print(f"phase04 overview generate: {elapsed_ms:.1f} ms")
    assert data["recommendations"]["courses"]
    assert elapsed_ms < 2000


# -------------------------------------------------------------- migration --
def test_migration_upgrade_downgrade_reupgrade():
    tmp = tempfile.mkdtemp(prefix="skillbridge-p04-mig-")
    db_path = f"{tmp}/mig.db"
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{db_path}"}
    backend = os.path.join(os.path.dirname(__file__), "..")

    def alembic(*args):
        r = subprocess.run([sys.executable, "-m", "alembic", *args],
                           cwd=backend, env=env, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr + r.stdout
        return r

    alembic("upgrade", "b8c9d0e1f2a3")
    alembic("upgrade", "head")
    conn = sqlite3.connect(db_path)
    tables = {r[0] for r in conn.execute(
        "select name from sqlite_master where type='table'")}
    for expected in ("student_learning_profiles", "catalog_resources",
                     "recommendation_runs", "recommendation_records",
                     "saved_recommendations", "recommendation_feedback",
                     "interaction_signals", "learning_paths",
                     "learning_milestones"):
        assert expected in tables, expected
    conn.close()
    alembic("downgrade", "b8c9d0e1f2a3")
    conn = sqlite3.connect(db_path)
    tables = {r[0] for r in conn.execute(
        "select name from sqlite_master where type='table'")}
    assert "catalog_resources" not in tables
    assert "student_onboarding" in tables  # phase03 untouched
    conn.close()
    alembic("upgrade", "head")
