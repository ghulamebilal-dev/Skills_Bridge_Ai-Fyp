"""Phase 06 migration: upgrade from Phase 05 head with legacy rows,
downgrade to d5e6f7a8b9c0, re-upgrade. Pinned to the Phase 06 revision
(e6f7a8b9c0d1) rather than head so later phases do not break it."""
import os
import sqlite3
import subprocess
import sys
import tempfile


def _alembic(backend, env, *args):
    result = subprocess.run([sys.executable, "-m", "alembic", *args],
                            cwd=backend, env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    return result


def test_phase06_migration_upgrade_downgrade_reupgrade_with_legacy_rows():
    tmp = tempfile.mkdtemp(prefix="skillbridge-mig06-")
    db_path = f"{tmp}/mig.db"
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{db_path}",
           "STORAGE_DIR": f"{tmp}/storage"}
    backend = os.path.join(os.path.dirname(__file__), "..")

    _alembic(backend, env, "upgrade", "d5e6f7a8b9c0")
    # Legacy rows that must survive the Phase 06 migration.
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT INTO users (id,email,password_hash,full_name,role,status,"
        "email_verified,timezone,created_at,updated_at) VALUES "
        "('u1','legacy@test.example','x','Legacy Teacher','TEACHER','ACTIVE',"
        "1,'Asia/Karachi','2026-01-01','2026-01-01')")
    conn.execute(
        "INSERT INTO teacher_profiles (id,user_id,experience_years,languages,"
        "teaching_mode,trial_available,trial_duration_minutes,"
        "verification_status,hourly_price_pkr,is_research_mentor,rating_avg,"
        "rating_count,created_at,updated_at) VALUES "
        "('tp1','u1',5,'English','ONLINE',1,30,'VERIFIED',0,0,0,0,"
        "'2026-01-01','2026-01-01')")
    conn.execute(
        "INSERT INTO teacher_services (id,teacher_id,kind,title,description,"
        "price_pkr,duration_minutes,mode,status,created_at,updated_at) VALUES "
        "('c1','tp1','COURSE','Legacy Course','Legacy description',0,60,"
        "'ONLINE','APPROVED','2026-01-01','2026-01-01')")
    conn.execute(
        "INSERT INTO course_modules (id,course_service_id,title,sort_order,"
        "created_at,updated_at) VALUES ('m1','c1','Legacy Module',0,"
        "'2026-01-01','2026-01-01')")
    conn.execute(
        "INSERT INTO lessons (id,module_id,title,content,duration_minutes,"
        "sort_order,is_preview,created_at,updated_at) VALUES "
        "('l1','m1','Legacy Lesson','text',15,0,0,'2026-01-01','2026-01-01')")
    conn.commit()
    conn.close()

    _alembic(backend, env, "upgrade", "e6f7a8b9c0d1")
    conn = sqlite3.connect(db_path)
    tables = {r[0] for r in conn.execute(
        "select name from sqlite_master where type='table'")}
    for expected in ("course_categories", "course_prerequisites",
                     "course_completion_configs", "lesson_notes",
                     "live_classes", "live_class_join_events",
                     "attendance_records", "assignments",
                     "assignment_submissions", "discussion_threads",
                     "discussion_replies", "course_certificates"):
        assert expected in tables, expected
    row = conn.execute(
        "SELECT title, language, prerequisite_mode, is_demo "
        "FROM teacher_services WHERE id='c1'").fetchone()
    assert row == ("Legacy Course", "English", "warn", 0)
    row = conn.execute(
        "SELECT lesson_type FROM lessons WHERE id='l1'").fetchone()
    assert row == ("text",)
    version = conn.execute("SELECT version_num FROM alembic_version").fetchone()
    assert version[0] == "e6f7a8b9c0d1"
    conn.close()

    _alembic(backend, env, "downgrade", "d5e6f7a8b9c0")
    conn = sqlite3.connect(db_path)
    tables = {r[0] for r in conn.execute(
        "select name from sqlite_master where type='table'")}
    assert "live_classes" not in tables
    assert "course_categories" not in tables
    row = conn.execute(
        "SELECT title FROM teacher_services WHERE id='c1'").fetchone()
    assert row == ("Legacy Course",)
    conn.close()

    _alembic(backend, env, "upgrade", "e6f7a8b9c0d1")
    conn = sqlite3.connect(db_path)
    assert conn.execute(
        "SELECT version_num FROM alembic_version").fetchone()[0] == "e6f7a8b9c0d1"
    assert conn.execute(
        "SELECT title FROM teacher_services WHERE id='c1'").fetchone() == (
        "Legacy Course",)
    conn.close()
