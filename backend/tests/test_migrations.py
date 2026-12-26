"""Migration test: alembic upgrade head on a fresh database, then downgrade."""
import os
import subprocess
import sys
import tempfile


def test_alembic_upgrade_and_downgrade():
    tmp = tempfile.mkdtemp(prefix="skillbridge-mig-")
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{tmp}/mig.db"}
    backend = os.path.join(os.path.dirname(__file__), "..")
    up = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"],
                        cwd=backend, env=env, capture_output=True, text=True)
    assert up.returncode == 0, up.stderr
    import sqlite3
    tables = {r[0] for r in sqlite3.connect(f"{tmp}/mig.db").execute(
        "select name from sqlite_master where type='table'")}
    for expected in ("users", "teacher_profiles", "teacher_services", "bookings",
                     "trial_requests", "audit_logs", "notifications",
                     "email_deliveries", "webhook_events"):
        assert expected in tables
    delivery_columns = {r[1] for r in sqlite3.connect(f"{tmp}/mig.db").execute(
        "pragma table_info(email_deliveries)")}
    for expected in ("max_attempts", "message_id", "provider_message_id",
                     "payload_encrypted", "next_attempt_at", "last_attempt_at",
                     "locked_at", "locked_by", "delivered_at", "bounced_at",
                     "complained_at"):
        assert expected in delivery_columns
    delivery_indexes = {r[1] for r in sqlite3.connect(f"{tmp}/mig.db").execute(
        "pragma index_list(email_deliveries)")}
    assert "ix_email_deliveries_queue" in delivery_indexes
    assert "ix_email_deliveries_message_id" in delivery_indexes
    down = subprocess.run([sys.executable, "-m", "alembic", "downgrade", "base"],
                          cwd=backend, env=env, capture_output=True, text=True)
    assert down.returncode == 0, down.stderr
