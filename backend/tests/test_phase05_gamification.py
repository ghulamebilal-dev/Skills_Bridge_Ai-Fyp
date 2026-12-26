"""Phase 05 gamification: ledger awards, levels, badges, challenges,
streaks/freezes, study sessions, leaderboard privacy, rewards,
notifications, admin APIs and migration."""
import os
import subprocess
import sys
import tempfile
import uuid
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.db.models import AuditLog, Notification, StudentProfile, User
from app.db.models_phase03 import SkillAttempt, SkillCategoryResult
from app.db.models_phase04 import LearningMilestone, LearningPath
from app.db.models_phase05 import (DailyActivity, StudentGamificationAccount,
                                   XpConfig)
from app.db.models_phase2 import XpEvent
from app.db.session import SessionLocal
from app.modules.phase05 import streaks as streaks_svc
from app.modules.phase05 import study_sessions as sessions_svc
from app.modules.phase05.catalog import ensure_catalog
from app.modules.phase05.xp import award, evaluate_all, on_assessment_completed
from tests.conftest import auth, login, register


def _student(client, name="Phase5 Student"):
    email = f"p5{uuid.uuid4().hex[:10]}@test.example"
    token = register(client, email, "STUDENT", name)["access_token"]
    with SessionLocal() as db:
        uid = db.scalar(select(User.id).where(User.email == email))
    return token, uid


def _admin(client):
    return login(client, "admin@test.example", "AdminPass123")["access_token"]


def _total(uid):
    with SessionLocal() as db:
        return int(db.scalar(select(func.coalesce(func.sum(XpEvent.points), 0))
                             .where(XpEvent.student_id == uid)) or 0)


def _award(uid, action, key, **kw):
    with SessionLocal() as db:
        ensure_catalog(db)
        result = award(db, uid, action, key, **kw)
        db.commit()
        return result


# ------------------------------------------------------------------- XP ---
def test_dashboard_defaults_and_levels_seeded(client):
    token, uid = _student(client)
    r = client.get("/api/v1/phase05/dashboard", headers=auth(token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total_xp"] == 0 and body["level"]["level"] == 1
    assert body["level"]["name"] == "Beginner Explorer"
    assert body["streak"]["current_streak"] == 0
    assert body["active_challenges"]
    levels = client.get("/api/v1/phase05/levels", headers=auth(token)).json()
    assert [(l["level"], l["min_xp"]) for l in levels["levels"]] == [
        (1, 0), (2, 100), (3, 250), (4, 400), (5, 500), (6, 1000), (7, 1750)]


def test_award_uses_config_and_is_idempotent(client):
    token, uid = _student(client)
    first = _award(uid, "milestone_complete", f"m:{uid}:1")
    assert first["awarded"] and first["points"] == 50
    second = _award(uid, "milestone_complete", f"m:{uid}:1")
    assert not second["awarded"] and second["reason"] == "duplicate"
    # Unique constraint is the real guard against concurrent duplicates.
    with SessionLocal() as db:
        db.add(XpEvent(student_id=uid, action="milestone_complete", points=50,
                       idempotency_key=f"m:{uid}:1"))
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()
    history = client.get("/api/v1/phase05/xp-history", headers=auth(token)).json()
    assert history["total_xp"] == _total(uid)


def test_ledger_reconciliation_repairs_cache(client):
    token, uid = _student(client)
    _award(uid, "course_complete", f"c:{uid}")
    with SessionLocal() as db:  # corrupt the cache; reads must reconcile
        account = db.scalar(select(StudentGamificationAccount).where(
            StudentGamificationAccount.student_id == uid))
        account.total_xp = 999999
        db.commit()
    body = client.get("/api/v1/phase05/dashboard", headers=auth(token)).json()
    assert body["total_xp"] == _total(uid) < 999999


def test_client_cannot_grant_xp(client):
    token, uid = _student(client)
    for path in ("/api/v1/phase05/xp", "/api/v1/phase05/award",
                 "/api/v1/phase05/xp-history"):
        r = client.post(path, headers=auth(token), json={"points": 1000})
        assert r.status_code in (403, 404, 405), (path, r.status_code)
    assert _total(uid) == 0


def test_level_up_at_620_is_rising_expert_and_notified_once(client):
    token, uid = _student(client)
    _award(uid, "course_complete", f"big:{uid}", points=620)
    body = client.get("/api/v1/phase05/dashboard", headers=auth(token)).json()
    assert body["level"]["level"] == 5
    assert body["level"]["name"] == "Rising Expert"
    with SessionLocal() as db:
        evaluate_all(db, uid)
        db.commit()
        notes = db.scalars(select(Notification).where(
            Notification.user_id == uid,
            Notification.kind == "gamification_level")).all()
    assert len([n for n in notes if "Level 5" in n.title]) == 1


def test_assessment_xp_high_score_and_daily_cap(client):
    token, uid = _student(client)
    with SessionLocal() as db:
        ensure_catalog(db)
        for i in range(4):
            out = on_assessment_completed(db, uid, f"attempt-{uid}-{i}", 90.0,
                                          category="Programming")
            db.commit()
            if i < 3:
                assert out["awards"][0]["points"] == 30
                assert out["awards"][1]["points"] == 40  # >=80% bonus
            else:
                assert out["awards"][0]["reason"] == "daily_cap"
    with SessionLocal() as db:
        completes = db.scalar(select(func.count()).select_from(XpEvent).where(
            XpEvent.student_id == uid, XpEvent.action == "assessment_complete"))
    assert completes == 3


def test_milestone_toggle_cannot_farm_xp(client):
    token, uid = _student(client)
    with SessionLocal() as db:
        path = LearningPath(user_id=uid, goal="Become an AI Engineer")
        db.add(path)
        db.flush()
        milestone = LearningMilestone(path_id=path.id, sort_order=1,
                                      topic="Python Basics", description="d",
                                      category="Programming")
        db.add(milestone)
        db.commit()
        mid = milestone.id
    url = f"/api/v1/phase04/learning-path/milestones/{mid}"
    for status in ("COMPLETED", "PENDING", "COMPLETED", "COMPLETED"):
        r = client.patch(url, headers=auth(token), json={"status": status})
        assert r.status_code == 200, r.text
    with SessionLocal() as db:
        rows = db.scalars(select(XpEvent).where(
            XpEvent.student_id == uid,
            XpEvent.action == "milestone_complete")).all()
    assert len(rows) == 1 and rows[0].points == 50


def test_onboarding_and_preferences_hooks_award_once(client):
    token, uid = _student(client)
    client.put("/api/v1/phase03/onboarding", headers=auth(token), json={
        "academic_level": "BS", "institution": "Uni", "degree_program": "CS",
        "current_semester": "7th",
        "technical_skills": {"Programming Languages": "Intermediate"},
        "learning_interests": ["Artificial Intelligence"]})
    for _ in range(2):
        r = client.post("/api/v1/phase03/onboarding/complete", headers=auth(token))
        assert r.status_code == 200, r.text
    with SessionLocal() as db:
        rows = db.scalars(select(XpEvent).where(
            XpEvent.student_id == uid,
            XpEvent.action == "onboarding_complete")).all()
    assert len(rows) == 1 and rows[0].points == 25


# --------------------------------------------------------------- badges ---
def test_badges_progress_earn_and_inactive_community(client):
    token, uid = _student(client)
    _award(uid, "lesson_complete", f"lesson:{uid}:1")
    badges = client.get("/api/v1/phase05/badges", headers=auth(token)).json()["items"]
    by_code = {b["code"]: b for b in badges}
    assert by_code["first_step"]["earned"]
    assert by_code["first_lesson"]["earned"]
    assert not by_code["course_completer"]["earned"]
    assert by_code["course_completer"]["progress"] == 0
    assert by_code["community_contributor"]["is_active"] is False
    assert not by_code["community_contributor"]["earned"]
    for code in ("consistent_learner", "perfect_score", "quick_thinker",
                 "skill_master", "weekly_challenge_winner", "streak_30",
                 "dedicated_learner", "knowledge_explorer"):
        assert code in by_code, code


def test_assessment_badges_from_real_attempts(client):
    token, uid = _student(client)
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        for i, score in enumerate((100.0, 95.0, 92.0)):
            db.add(SkillAttempt(user_id=uid, status="COMPLETED", theta=1.0,
                                started_at=now - timedelta(minutes=5),
                                completed_at=now, total_questions=10,
                                correct_count=10, score_percent=score,
                                skill_level="Advanced"))
        db.commit()
    badges = client.get("/api/v1/phase05/badges", headers=auth(token)).json()["items"]
    by_code = {b["code"]: b for b in badges}
    assert by_code["perfect_score"]["earned"]
    assert by_code["skill_master"]["earned"]       # 90%+ x3
    assert by_code["quick_thinker"]["earned"]      # >=80% within 10 min
    assert by_code["assessment_champion"]["progress"] == 3


# ----------------------------------------------------------- challenges ---
def test_challenge_progress_completion_and_reward_once(client):
    token, uid = _student(client)
    for i in range(3):
        _award(uid, "lesson_complete", f"lesson:{uid}:{i}")
        with SessionLocal() as db:  # meaningful activity events
            from app.core.phase2 import log_activity
            log_activity(db, uid, "lesson_completed", "lesson", str(i))
            db.commit()
    body = client.get("/api/v1/phase05/challenges", headers=auth(token)).json()
    daily = next(c for c in body["items"] if c["code"] == "daily_activities_3")
    assert daily["status"] == "COMPLETED" and daily["progress"] == 3
    assert daily["xp_awarded"] == 30
    before = _total(uid)
    client.get("/api/v1/phase05/challenges", headers=auth(token))
    assert _total(uid) == before  # completion pays once per period


def test_challenge_expiry(client):
    token, uid = _student(client)
    client.get("/api/v1/phase05/challenges", headers=auth(token))
    with SessionLocal() as db:
        from app.db.models_phase05 import ChallengeProgress
        row = db.scalar(select(ChallengeProgress).where(
            ChallengeProgress.student_id == uid,
            ChallengeProgress.period_key != "once",
            ChallengeProgress.status == "ACTIVE"))
        row.window_end = datetime.now(timezone.utc) - timedelta(days=1)
        db.commit()
        row_id = row.id
    body = client.get("/api/v1/phase05/challenges", headers=auth(token)).json()
    expired = [c for c in body["history"] if c["id"] == row_id]
    assert expired and expired[0]["status"] == "EXPIRED"


# -------------------------------------------------------------- streaks ---
def _seed_days(uid, days, minutes=0):
    with SessionLocal() as db:
        for day in days:
            db.add(DailyActivity(student_id=uid, local_date=day,
                                 activity_count=1, minutes=minutes,
                                 source="test"))
        db.commit()


def test_streak_consecutive_missed_and_freeze(client):
    token, uid = _student(client)
    today = datetime.now(ZoneInfo("Asia/Karachi")).date()
    _seed_days(uid, [today - timedelta(days=d) for d in (3, 2, 1, 0)])
    with SessionLocal() as db:
        info = streaks_svc.streak_info(db, uid)
        db.commit()
    assert info["current_streak"] == 4 and info["longest_streak"] == 4
    assert info["total_active_days"] == 4
    # Missed yesterday with a banked freeze: streak survives.
    token2, uid2 = _student(client)
    _seed_days(uid2, [today - timedelta(days=d) for d in (3, 2, 0)])
    with SessionLocal() as db:
        from app.modules.phase05.common import get_account
        get_account(db, uid2).streak_freezes = 1
        db.commit()
        info = streaks_svc.streak_info(db, uid2)
        db.commit()
    assert info["current_streak"] == 4 and info["freezes_banked"] == 0
    assert any(c["freeze_used"] for c in info["calendar_90d"])


def test_streak_seven_awards_xp_and_freeze_once(client):
    token, uid = _student(client)
    today = datetime.now(ZoneInfo("Asia/Karachi")).date()
    _seed_days(uid, [today - timedelta(days=d) for d in range(6, -1, -1)])
    with SessionLocal() as db:
        streaks_svc.evaluate_streak_rewards(db, uid)
        db.commit()
        streaks_svc.evaluate_streak_rewards(db, uid)
        db.commit()
    with SessionLocal() as db:
        rows = db.scalars(select(XpEvent).where(
            XpEvent.student_id == uid, XpEvent.action == "streak_7")).all()
        account = db.scalar(select(StudentGamificationAccount).where(
            StudentGamificationAccount.student_id == uid))
    assert len(rows) == 1 and rows[0].points == 75
    assert account.streak_freezes == 1


def test_login_only_does_not_count_and_timezone_boundary(client):
    token, uid = _student(client)  # registered + authenticated reads only
    body = client.get("/api/v1/phase05/streaks", headers=auth(token)).json()
    assert body["current_streak"] == 0 and body["total_active_days"] == 0
    # 20:30 UTC = 01:30 next day in Asia/Karachi: activity lands on the
    # local date, not the UTC date.
    moment = datetime(2026, 1, 1, 20, 30, tzinfo=timezone.utc)
    with SessionLocal() as db:
        row = streaks_svc.record_daily_activity(db, uid, source="test",
                                                now=moment, evaluate=False)
        db.commit()
        assert row.local_date == date(2026, 1, 2)



def test_daily_goal_awards_once(client):
    token, uid = _student(client)
    with SessionLocal() as db:
        streaks_svc.record_daily_activity(db, uid, source="lesson")
        db.commit()
        streaks_svc.record_daily_activity(db, uid, source="lesson")
        db.commit()
        rows = db.scalars(select(XpEvent).where(
            XpEvent.student_id == uid, XpEvent.action == "daily_goal")).all()
    assert len(rows) == 1 and rows[0].points == 20


# --------------------------------------------------------- study session --
def test_study_session_server_duration_and_validity(client):
    token, uid = _student(client)
    r = client.post("/api/v1/phase05/study-sessions/start", headers=auth(token),
                    json={"subject": "Math", "duration_minutes": 9999})
    assert r.status_code == 201, r.text
    session = r.json()
    assert session["duration_minutes"] == 0  # client duration ignored
    r = client.post(f"/api/v1/phase05/study-sessions/{session['id']}/end",
                    headers=auth(token), json={"duration_minutes": 9999})
    assert r.status_code == 200
    assert r.json()["is_valid"] is False  # ended immediately
    # Service-level: 15 minutes with heartbeats is valid and feeds streak.
    start = datetime.now(timezone.utc) - timedelta(minutes=15)
    with SessionLocal() as db:
        row = sessions_svc.start_session(db, uid, now=start)
        sessions_svc.heartbeat(db, uid, row.id, now=start + timedelta(minutes=7))
        sessions_svc.heartbeat(db, uid, row.id, now=start + timedelta(minutes=14))
        ended = sessions_svc.end_session(db, uid, row.id,
                                         now=start + timedelta(minutes=15))
        db.commit()
        assert ended.is_valid and 10 <= ended.duration_minutes <= 17


def test_study_session_cross_student_404(client):
    token, uid = _student(client)
    other, _ = _student(client)
    session = client.post("/api/v1/phase05/study-sessions/start",
                          headers=auth(token), json={}).json()
    r = client.post(f"/api/v1/phase05/study-sessions/{session['id']}/heartbeat",
                    headers=auth(other))
    assert r.status_code == 404


# ----------------------------------------------------------- leaderboard --
def test_leaderboard_privacy_alias_and_self_rank(client):
    token_a, uid_a = _student(client, "Ayesha Khan")
    token_b, uid_b = _student(client, "Bilal Ahmed")
    _award(uid_a, "course_complete", f"lb:{uid_a}", points=300, category="Math")
    _award(uid_b, "course_complete", f"lb:{uid_b}", points=200, category="Math")
    # Neither opted in: public list empty, own rank still private-visible.
    board = client.get("/api/v1/phase05/leaderboard", headers=auth(token_a)).json()
    assert board["items"] == [] and board["you"]["rank"] is not None
    assert board["you"]["opted_in"] is False
    # Opt in with alias.
    r = client.put("/api/v1/phase05/settings", headers=auth(token_a), json={
        "leaderboard_opt_in": True, "display_mode": "alias", "alias": "StarLearner"})
    assert r.status_code == 200, r.text
    client.put("/api/v1/phase05/settings", headers=auth(token_b),
               json={"leaderboard_opt_in": True, "display_mode": "first_initial"})
    board = client.get("/api/v1/phase05/leaderboard", headers=auth(token_b)).json()
    names = [i["display_name"] for i in board["items"]]
    assert "StarLearner" in names and "Bilal A." in names
    assert "Ayesha Khan" not in names
    for item in board["items"]:  # public fields only
        assert "email" not in item and "student_id" not in item


def test_leaderboard_windows_subject_peers_pagination(client):
    token, uid = _student(client, "Window Tester")
    with SessionLocal() as db:
        profile = db.scalar(select(StudentProfile).where(
            StudentProfile.user_id == uid))
        if profile is None:
            profile = StudentProfile(user_id=uid)
            db.add(profile)
        profile.academic_level = "BS"
        db.commit()
    _award(uid, "milestone_complete", f"w:{uid}", points=120, category="Physics")
    client.put("/api/v1/phase05/settings", headers=auth(token),
               json={"leaderboard_opt_in": True, "display_mode": "full"})
    for window, extra in (("weekly", ""), ("monthly", ""),
                          ("subject", "&subject=Physics"), ("peers", "")):
        board = client.get(f"/api/v1/phase05/leaderboard?window={window}{extra}",
                           headers=auth(token)).json()
        assert board["you"]["xp"] >= 120, window
        assert board["page"] == 1 and board["pages"] >= 1
    board = client.get("/api/v1/phase05/leaderboard?page=1&page_size=1",
                       headers=auth(token)).json()
    assert len(board["items"]) <= 1


# --------------------------------------------------------------- rewards --
def test_rewards_unlock_equip_and_certificate(client):
    token, uid = _student(client, "Reward Tester")
    _award(uid, "course_complete", f"rw:{uid}", points=1800)
    rewards = client.get("/api/v1/phase05/rewards", headers=auth(token)).json()
    by_code = {r["code"]: r for r in rewards["items"]}
    assert by_code["level3_frame"]["unlocked"]
    assert by_code["level5_title"]["unlocked"]
    assert by_code["level7_certificate"]["unlocked"]
    assert by_code["course_certificate"]["unlocked"]
    r = client.post(f"/api/v1/phase05/rewards/{by_code['level3_frame']['id']}/equip",
                    headers=auth(token))
    assert r.status_code == 200 and r.json()["equipped"]["frame"]["code"] == "level3_frame"
    r = client.post(f"/api/v1/phase05/rewards/{by_code['level5_title']['id']}/equip",
                    headers=auth(token))
    assert r.json()["equipped"]["title"]["name"] == "Rising Expert"
    cert = client.get(
        f"/api/v1/phase05/rewards/{by_code['level7_certificate']['id']}/certificate",
        headers=auth(token))
    assert cert.status_code == 200
    assert "Reward Tester" in cert.text and "Verification ID" in cert.text
    # Another student cannot download it.
    other, _ = _student(client)
    r = client.get(
        f"/api/v1/phase05/rewards/{by_code['level7_certificate']['id']}/certificate",
        headers=auth(other))
    assert r.status_code == 404


# ----------------------------------------------------------- notifications --
def test_notification_dedupe_and_prefs(client):
    token, uid = _student(client)
    client.put("/api/v1/phase05/settings", headers=auth(token),
               json={"notification_prefs": {"badge": False},
                     "xp_notify_mode": "immediate"})
    _award(uid, "lesson_complete", f"n:{uid}:1")
    with SessionLocal() as db:
        evaluate_all(db, uid)
        db.commit()
        badge_notes = db.scalars(select(Notification).where(
            Notification.user_id == uid,
            Notification.kind == "gamification_badge")).all()
        xp_notes = db.scalars(select(Notification).where(
            Notification.user_id == uid,
            Notification.kind == "gamification_xp")).all()
    assert badge_notes == []          # pref off
    assert len(xp_notes) == 1         # immediate mode, deduped on re-eval
    # Threshold mode: small awards do not notify.
    token2, uid2 = _student(client)
    _award(uid2, "lesson_complete", f"n:{uid2}:1")
    with SessionLocal() as db:
        xp_notes = db.scalars(select(Notification).where(
            Notification.user_id == uid2,
            Notification.kind == "gamification_xp")).all()
    assert xp_notes == []


def test_settings_validation_and_sync(client):
    token, uid = _student(client)
    r = client.put("/api/v1/phase05/settings", headers=auth(token),
                   json={"timezone": "Not/AZone"})
    assert r.status_code == 422
    r = client.put("/api/v1/phase05/settings", headers=auth(token),
                   json={"timezone": "Asia/Karachi", "leaderboard_opt_in": True})
    assert r.status_code == 200 and r.json()["leaderboard_opt_in"] is True
    with SessionLocal() as db:
        profile = db.scalar(select(StudentProfile).where(
            StudentProfile.user_id == uid))
    if profile is not None:
        assert profile.leaderboard_opt_in is True


# ----------------------------------------------------------------- admin --
def test_admin_crud_audit_and_student_forbidden(client):
    token, uid = _student(client)
    admin = _admin(client)
    assert client.get("/api/v1/phase05/admin/xp-config",
                      headers=auth(token)).status_code == 403
    assert client.put("/api/v1/phase05/admin/xp-config/lesson_complete",
                      headers=auth(token), json={"points": 999}).status_code == 403
    # XP config edit applies to future awards; restore afterwards.
    r = client.put("/api/v1/phase05/admin/xp-config/lesson_complete",
                   headers=auth(admin), json={"points": 25})
    assert r.status_code == 200 and r.json()["points"] == 25
    try:
        result = _award(uid, "lesson_complete", f"cfg:{uid}")
        assert result["points"] == 25
    finally:
        client.put("/api/v1/phase05/admin/xp-config/lesson_complete",
                   headers=auth(admin), json={"points": 20})
    r = client.put("/api/v1/phase05/admin/xp-config/lesson_complete",
                   headers=auth(admin), json={"points": 5000})
    assert r.status_code == 422  # range 0-1000
    # Level threshold validation: must stay increasing.
    r = client.put("/api/v1/phase05/admin/levels/3", headers=auth(admin),
                   json={"min_xp": 50})
    assert r.status_code == 422
    # Badge + challenge + reward CRUD.
    code = f"test_badge_{uuid.uuid4().hex[:6]}"
    r = client.post("/api/v1/phase05/admin/badges", headers=auth(admin), json={
        "code": code, "name": "Test Badge", "description": "d",
        "condition_type": "total_xp", "condition_threshold": 10})
    assert r.status_code == 201, r.text
    r = client.post("/api/v1/phase05/admin/challenges", headers=auth(admin), json={
        "code": f"test_ch_{uuid.uuid4().hex[:6]}", "title": "Test",
        "description": "d", "period_type": "WEEKLY", "metric": "xp_earned",
        "target_count": 10, "reward_xp": 10})
    assert r.status_code == 201, r.text
    challenge_id = r.json()["id"]
    r = client.put(f"/api/v1/phase05/admin/challenges/{challenge_id}",
                   headers=auth(admin), json={"is_active": False})
    assert r.status_code == 200 and r.json()["is_active"] is False
    r = client.post("/api/v1/phase05/admin/rewards", headers=auth(admin), json={
        "code": f"test_rw_{uuid.uuid4().hex[:6]}", "name": "Test Frame",
        "description": "d", "kind": "FRAME", "unlock_type": "level",
        "unlock_value": "2"})
    assert r.status_code == 201, r.text
    analytics = client.get("/api/v1/phase05/admin/analytics",
                           headers=auth(admin)).json()
    assert analytics["total_xp_awarded"] > 0 and "by_action" in analytics
    activity = client.get("/api/v1/phase05/admin/activity",
                          headers=auth(admin)).json()
    assert activity["total"] > 0
    with SessionLocal() as db:
        audits = db.scalars(select(AuditLog).where(
            AuditLog.action.like("phase05.%"))).all()
    assert len(audits) >= 5


def test_student_only_endpoints_reject_teacher(client):
    email = f"t{uuid.uuid4().hex[:10]}@test.example"
    token = register(client, email, "TEACHER", "Teacher")["access_token"]
    assert client.get("/api/v1/phase05/dashboard",
                      headers=auth(token)).status_code == 403
    assert client.get("/api/v1/phase05/leaderboard",
                      headers=auth(token)).status_code == 403


# -------------------------------------------------------------- migration --
def test_phase05_migration_upgrade_downgrade_reupgrade():
    tmp = tempfile.mkdtemp(prefix="skillbridge-p05-mig-")
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{tmp}/mig.db"}
    backend = os.path.join(os.path.dirname(__file__), "..")

    def run(*args):
        result = subprocess.run([sys.executable, "-m", "alembic", *args],
                                cwd=backend, env=env, capture_output=True, text=True)
        assert result.returncode == 0, result.stderr

    run("upgrade", "head")
    import sqlite3
    conn = sqlite3.connect(f"{tmp}/mig.db")
    tables = {r[0] for r in conn.execute(
        "select name from sqlite_master where type='table'")}
    for expected in ("xp_configs", "gamification_levels", "daily_activities",
                     "study_sessions", "challenge_progress", "reward_definitions",
                     "student_rewards", "leaderboard_snapshots",
                     "student_gamification_settings"):
        assert expected in tables, expected
    xp_cols = {r[1] for r in conn.execute("PRAGMA table_info(xp_events)")}
    assert {"category", "source_type", "source_id"} <= xp_cols
    run("downgrade", "c9d0e1f2a3b4")
    tables = {r[0] for r in conn.execute(
        "select name from sqlite_master where type='table'")}
    assert "xp_configs" not in tables and "users" in tables
    run("upgrade", "head")
    tables = {r[0] for r in conn.execute(
        "select name from sqlite_master where type='table'")}
    assert "xp_configs" in tables
