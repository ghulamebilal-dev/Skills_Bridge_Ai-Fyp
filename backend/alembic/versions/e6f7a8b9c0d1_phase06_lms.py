"""Phase 06 LMS: course categories/prerequisites/completion config, lesson
notes, live classes/join events/attendance, assignments/submissions,
discussions, course certificates; extends teacher_services, course_modules,
lessons, lesson_materials, enrollments, lesson_progress, assessments,
assessment_questions/attempts/responses, announcements, reviews.

Revision ID: e6f7a8b9c0d1
Revises: d5e6f7a8b9c0
"""
from alembic import op
import sqlalchemy as sa

revision = "e6f7a8b9c0d1"
down_revision = "d5e6f7a8b9c0"
branch_labels = None
depends_on = None


def _ts():
    return [sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False)]


def _fk(table, ondelete="CASCADE", name=None):
    return sa.ForeignKey(f"{table}.id", ondelete=ondelete, name=name)


def upgrade() -> None:
    # ---------------------------------------------------------- new tables --
    op.create_table(
        "course_categories",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False, unique=True),
        sa.Column("slug", sa.String(120), nullable=False, unique=True),
        sa.Column("description", sa.Text()),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        *_ts())
    op.create_index("ix_course_categories_slug", "course_categories", ["slug"])

    # ---------------------------------------------- extend existing tables --
    with op.batch_alter_table("teacher_services") as batch:
        batch.add_column(sa.Column("category_id", sa.String(36),
                                   _fk("course_categories", "SET NULL", name="fk_teacher_services_category")))
        batch.add_column(sa.Column("difficulty", sa.String(20)))
        batch.add_column(sa.Column("objectives_json", sa.Text()))
        batch.add_column(sa.Column("prerequisites_text", sa.Text()))
        batch.add_column(sa.Column("prerequisite_mode", sa.String(10),
                                   nullable=False, server_default="warn"))
        batch.add_column(sa.Column("thumbnail_key", sa.String(255)))
        batch.add_column(sa.Column("language", sa.String(60), nullable=False,
                                   server_default="English"))
        batch.add_column(sa.Column("total_duration_minutes", sa.Integer()))
        batch.add_column(sa.Column("is_demo", sa.Boolean(), nullable=False,
                                   server_default=sa.false()))
        batch.add_column(sa.Column("published_at", sa.DateTime(timezone=True)))
    op.create_index("ix_teacher_services_category_id", "teacher_services",
                    ["category_id"])

    with op.batch_alter_table("reviews") as batch:
        batch.alter_column("booking_id", existing_type=sa.String(36),
                           nullable=True)
        batch.add_column(sa.Column("course_service_id", sa.String(36),
                                   _fk("teacher_services", name="fk_reviews_course")))
        batch.create_unique_constraint("uq_review_student_course",
                                       ["student_id", "course_service_id"])
    op.create_index("ix_reviews_course_service_id", "reviews",
                    ["course_service_id"])

    with op.batch_alter_table("course_modules") as batch:
        batch.add_column(sa.Column("description", sa.Text()))

    with op.batch_alter_table("lessons") as batch:
        batch.add_column(sa.Column("lesson_type", sa.String(20), nullable=False,
                                   server_default="text"))
        batch.add_column(sa.Column("external_url", sa.String(1000)))

    with op.batch_alter_table("lesson_materials") as batch:
        batch.alter_column("lesson_id", existing_type=sa.String(36),
                           nullable=True)
        batch.add_column(sa.Column("course_service_id", sa.String(36),
                                   _fk("teacher_services", name="fk_materials_course")))
        batch.add_column(sa.Column("uploaded_by", sa.String(36),
                                   _fk("users", "SET NULL", name="fk_materials_uploader")))
        batch.add_column(sa.Column("material_kind", sa.String(30),
                                   nullable=False, server_default="file"))
        batch.add_column(sa.Column("is_demo", sa.Boolean(), nullable=False,
                                   server_default=sa.false()))
    op.create_index("ix_lesson_materials_course_service_id", "lesson_materials",
                    ["course_service_id"])

    with op.batch_alter_table("enrollments") as batch:
        batch.add_column(sa.Column("last_accessed_at", sa.DateTime(timezone=True)))

    with op.batch_alter_table("lesson_progress") as batch:
        batch.add_column(sa.Column("video_position_seconds", sa.Integer(),
                                   nullable=False, server_default="0"))
        batch.add_column(sa.Column("video_duration_seconds", sa.Integer()))
        batch.add_column(sa.Column("watch_percent", sa.Float(), nullable=False,
                                   server_default="0"))
        batch.add_column(sa.Column("last_heartbeat_at", sa.DateTime(timezone=True)))

    with op.batch_alter_table("assessments") as batch:
        batch.add_column(sa.Column("available_from", sa.DateTime(timezone=True)))
        batch.add_column(sa.Column("available_until", sa.DateTime(timezone=True)))
        batch.add_column(sa.Column("results_visibility", sa.String(20),
                                   nullable=False, server_default="immediate"))
        batch.add_column(sa.Column("is_demo", sa.Boolean(), nullable=False,
                                   server_default=sa.false()))

    with op.batch_alter_table("assessment_questions") as batch:
        batch.add_column(sa.Column("question_type", sa.String(20),
                                   nullable=False, server_default="mcq"))
        batch.add_column(sa.Column("correct_answer_text", sa.Text()))
        batch.add_column(sa.Column("explanation", sa.Text()))

    with op.batch_alter_table("assessment_attempts") as batch:
        batch.add_column(sa.Column("grading_status", sa.String(20),
                                   nullable=False, server_default="auto_graded"))
        batch.add_column(sa.Column("graded_by", sa.String(36),
                                   _fk("users", "SET NULL", name="fk_attempts_graded_by")))
        batch.add_column(sa.Column("graded_at", sa.DateTime(timezone=True)))

    with op.batch_alter_table("assessment_responses") as batch:
        batch.alter_column("selected_option_index", existing_type=sa.Integer(),
                           nullable=True)
        batch.alter_column("is_correct", existing_type=sa.Boolean(),
                           nullable=True)
        batch.add_column(sa.Column("text_answer", sa.Text()))
        batch.add_column(sa.Column("awarded_points", sa.Float()))
        batch.add_column(sa.Column("grader_feedback", sa.Text()))

    with op.batch_alter_table("announcements") as batch:
        batch.add_column(sa.Column("course_service_id", sa.String(36),
                                   _fk("teacher_services", name="fk_announcements_course")))
        batch.add_column(sa.Column("is_hidden", sa.Boolean(), nullable=False,
                                   server_default=sa.false()))
    op.create_index("ix_announcements_course_service_id", "announcements",
                    ["course_service_id"])

    # ------------------------------------------------------ remaining new --
    op.create_table(
        "course_prerequisites",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("course_service_id", sa.String(36), _fk("teacher_services"),
                  nullable=False),
        sa.Column("prerequisite_course_service_id", sa.String(36),
                  _fk("teacher_services"), nullable=False),
        *_ts(),
        sa.UniqueConstraint("course_service_id", "prerequisite_course_service_id",
                            name="uq_course_prerequisite"),
        sa.CheckConstraint(
            "course_service_id != prerequisite_course_service_id",
            name="ck_prerequisite_not_self"))
    op.create_index("ix_course_prerequisites_course_service_id",
                    "course_prerequisites", ["course_service_id"])
    op.create_index("ix_course_prerequisites_prerequisite_course_service_id",
                    "course_prerequisites", ["prerequisite_course_service_id"])

    op.create_table(
        "course_completion_configs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("course_service_id", sa.String(36), _fk("teacher_services"),
                  nullable=False),
        sa.Column("required_lesson_percent", sa.Integer(), nullable=False,
                  server_default="100"),
        sa.Column("require_all_assignments", sa.Boolean(), nullable=False,
                  server_default=sa.false()),
        sa.Column("require_all_quizzes_passed", sa.Boolean(), nullable=False,
                  server_default=sa.false()),
        sa.Column("min_attendance_percent", sa.Integer()),
        *_ts(),
        sa.UniqueConstraint("course_service_id", name="uq_completion_config_course"),
        sa.CheckConstraint("required_lesson_percent BETWEEN 1 AND 100",
                           name="ck_completion_lesson_percent"))

    op.create_table(
        "lesson_notes",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("student_id", sa.String(36), _fk("users"), nullable=False),
        sa.Column("lesson_id", sa.String(36), _fk("lessons"), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        *_ts(),
        sa.UniqueConstraint("student_id", "lesson_id",
                            name="uq_lesson_note_student_lesson"))
    op.create_index("ix_lesson_notes_student_id", "lesson_notes", ["student_id"])
    op.create_index("ix_lesson_notes_lesson_id", "lesson_notes", ["lesson_id"])

    op.create_table(
        "live_classes",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("course_service_id", sa.String(36), _fk("teacher_services"),
                  nullable=False),
        sa.Column("module_id", sa.String(36), _fk("course_modules", "SET NULL")),
        sa.Column("host_user_id", sa.String(36), _fk("users"), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=False,
                  server_default="60"),
        sa.Column("timezone", sa.String(64), nullable=False,
                  server_default="Asia/Karachi"),
        sa.Column("provider_type", sa.String(20), nullable=False,
                  server_default="external_link"),
        sa.Column("participant_url", sa.String(1000)),
        sa.Column("host_url", sa.String(1000)),
        sa.Column("provider_meeting_id", sa.String(200)),
        sa.Column("provider_status", sa.String(40)),
        sa.Column("cancelled_at", sa.DateTime(timezone=True)),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.Column("recording_url", sa.String(1000)),
        sa.Column("is_demo", sa.Boolean(), nullable=False,
                  server_default=sa.false()),
        *_ts(),
        sa.CheckConstraint("duration_minutes > 0", name="ck_live_duration_pos"))
    op.create_index("ix_live_class_course_start", "live_classes",
                    ["course_service_id", "starts_at"])
    op.create_index("ix_live_classes_host_user_id", "live_classes", ["host_user_id"])
    op.create_index("ix_live_classes_course_service_id", "live_classes",
                    ["course_service_id"])

    op.create_table(
        "live_class_join_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("live_class_id", sa.String(36), _fk("live_classes"),
                  nullable=False),
        sa.Column("user_id", sa.String(36), _fk("users"), nullable=False),
        sa.Column("role_in_class", sa.String(20), nullable=False,
                  server_default="student"),
        sa.Column("joined_at", sa.DateTime(timezone=True), nullable=False),
        *_ts())
    op.create_index("ix_join_event_class_user", "live_class_join_events",
                    ["live_class_id", "user_id"])
    op.create_index("ix_live_class_join_events_live_class_id",
                    "live_class_join_events", ["live_class_id"])
    op.create_index("ix_live_class_join_events_user_id",
                    "live_class_join_events", ["user_id"])

    op.create_table(
        "attendance_records",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("live_class_id", sa.String(36), _fk("live_classes"),
                  nullable=False),
        sa.Column("student_id", sa.String(36), _fk("users"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("marked_by", sa.String(36), _fk("users", "SET NULL")),
        sa.Column("note", sa.String(500)),
        *_ts(),
        sa.UniqueConstraint("live_class_id", "student_id",
                            name="uq_attendance_class_student"))
    op.create_index("ix_attendance_records_live_class_id", "attendance_records",
                    ["live_class_id"])
    op.create_index("ix_attendance_records_student_id", "attendance_records",
                    ["student_id"])

    op.create_table(
        "assignments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("course_service_id", sa.String(36), _fk("teacher_services"),
                  nullable=False),
        sa.Column("module_id", sa.String(36), _fk("course_modules", "SET NULL")),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("instructions", sa.Text(), nullable=False),
        sa.Column("deadline", sa.DateTime(timezone=True), nullable=False),
        sa.Column("max_marks", sa.Float(), nullable=False, server_default="100"),
        sa.Column("allowed_formats_json", sa.Text()),
        sa.Column("submission_type", sa.String(20), nullable=False,
                  server_default="either"),
        sa.Column("allow_update_before_deadline", sa.Boolean(), nullable=False,
                  server_default=sa.true()),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("reference_material_id", sa.String(36),
                  _fk("lesson_materials", "SET NULL")),
        sa.Column("is_demo", sa.Boolean(), nullable=False,
                  server_default=sa.false()),
        *_ts(),
        sa.CheckConstraint("max_marks > 0", name="ck_assignment_max_marks_pos"))
    op.create_index("ix_assignment_course_deadline", "assignments",
                    ["course_service_id", "deadline"])
    op.create_index("ix_assignments_course_service_id", "assignments",
                    ["course_service_id"])
    op.create_index("ix_assignments_status", "assignments", ["status"])

    op.create_table(
        "assignment_submissions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("assignment_id", sa.String(36), _fk("assignments"),
                  nullable=False),
        sa.Column("student_id", sa.String(36), _fk("users"), nullable=False),
        sa.Column("text_body", sa.Text()),
        sa.Column("storage_key", sa.String(255), unique=True),
        sa.Column("original_filename", sa.String(255)),
        sa.Column("content_type", sa.String(120)),
        sa.Column("size_bytes", sa.Integer()),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_late", sa.Boolean(), nullable=False,
                  server_default=sa.false()),
        sa.Column("status", sa.String(30), nullable=False,
                  server_default="submitted"),
        sa.Column("marks", sa.Float()),
        sa.Column("feedback", sa.Text()),
        sa.Column("evaluated_by", sa.String(36), _fk("users", "SET NULL")),
        sa.Column("evaluated_at", sa.DateTime(timezone=True)),
        *_ts(),
        sa.UniqueConstraint("assignment_id", "student_id",
                            name="uq_submission_assignment_student"))
    op.create_index("ix_assignment_submissions_assignment_id",
                    "assignment_submissions", ["assignment_id"])
    op.create_index("ix_assignment_submissions_student_id",
                    "assignment_submissions", ["student_id"])
    op.create_index("ix_assignment_submissions_status",
                    "assignment_submissions", ["status"])

    op.create_table(
        "discussion_threads",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("course_service_id", sa.String(36), _fk("teacher_services"),
                  nullable=False),
        sa.Column("lesson_id", sa.String(36), _fk("lessons", "SET NULL")),
        sa.Column("author_id", sa.String(36), _fk("users"), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("is_hidden", sa.Boolean(), nullable=False,
                  server_default=sa.false()),
        sa.Column("hidden_by", sa.String(36), _fk("users", "SET NULL")),
        sa.Column("hidden_reason", sa.String(500)),
        *_ts())
    op.create_index("ix_thread_course_created", "discussion_threads",
                    ["course_service_id", "created_at"])
    op.create_index("ix_discussion_threads_course_service_id",
                    "discussion_threads", ["course_service_id"])
    op.create_index("ix_discussion_threads_author_id", "discussion_threads",
                    ["author_id"])

    op.create_table(
        "discussion_replies",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("thread_id", sa.String(36), _fk("discussion_threads"),
                  nullable=False),
        sa.Column("author_id", sa.String(36), _fk("users"), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("is_hidden", sa.Boolean(), nullable=False,
                  server_default=sa.false()),
        sa.Column("hidden_by", sa.String(36), _fk("users", "SET NULL")),
        sa.Column("hidden_reason", sa.String(500)),
        *_ts())
    op.create_index("ix_reply_thread_created", "discussion_replies",
                    ["thread_id", "created_at"])
    op.create_index("ix_discussion_replies_thread_id", "discussion_replies",
                    ["thread_id"])

    op.create_table(
        "course_certificates",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("student_id", sa.String(36), _fk("users"), nullable=False),
        sa.Column("course_service_id", sa.String(36), _fk("teacher_services"),
                  nullable=False),
        sa.Column("enrollment_id", sa.String(36), _fk("enrollments", "SET NULL")),
        sa.Column("verification_id", sa.String(40), nullable=False, unique=True),
        sa.Column("verification_hash", sa.String(64), nullable=False),
        sa.Column("name_on_certificate", sa.String(160), nullable=False),
        sa.Column("course_title", sa.String(200), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="valid"),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.Column("revoked_by", sa.String(36), _fk("users", "SET NULL")),
        sa.Column("revoke_reason", sa.String(500)),
        *_ts(),
        sa.UniqueConstraint("student_id", "course_service_id",
                            name="uq_certificate_student_course"))
    op.create_index("ix_course_certificates_student_id", "course_certificates",
                    ["student_id"])
    op.create_index("ix_course_certificates_course_service_id",
                    "course_certificates", ["course_service_id"])
    op.create_index("ix_course_certificates_verification_id",
                    "course_certificates", ["verification_id"])
    op.create_index("ix_course_certificates_status", "course_certificates",
                    ["status"])


def downgrade() -> None:
    for table in ("course_certificates", "discussion_replies",
                  "discussion_threads", "assignment_submissions", "assignments",
                  "attendance_records", "live_class_join_events", "live_classes",
                  "lesson_notes", "course_completion_configs",
                  "course_prerequisites"):
        op.drop_table(table)

    op.drop_index("ix_announcements_course_service_id", table_name="announcements")
    with op.batch_alter_table("announcements") as batch:
        batch.drop_column("is_hidden")
        batch.drop_column("course_service_id")

    with op.batch_alter_table("assessment_responses") as batch:
        batch.drop_column("grader_feedback")
        batch.drop_column("awarded_points")
        batch.drop_column("text_answer")
        batch.alter_column("is_correct", existing_type=sa.Boolean(),
                           nullable=False)
        batch.alter_column("selected_option_index", existing_type=sa.Integer(),
                           nullable=False)

    with op.batch_alter_table("assessment_attempts") as batch:
        batch.drop_column("graded_at")
        batch.drop_column("graded_by")
        batch.drop_column("grading_status")

    with op.batch_alter_table("assessment_questions") as batch:
        batch.drop_column("explanation")
        batch.drop_column("correct_answer_text")
        batch.drop_column("question_type")

    with op.batch_alter_table("assessments") as batch:
        batch.drop_column("is_demo")
        batch.drop_column("results_visibility")
        batch.drop_column("available_until")
        batch.drop_column("available_from")

    with op.batch_alter_table("lesson_progress") as batch:
        batch.drop_column("last_heartbeat_at")
        batch.drop_column("watch_percent")
        batch.drop_column("video_duration_seconds")
        batch.drop_column("video_position_seconds")

    with op.batch_alter_table("enrollments") as batch:
        batch.drop_column("last_accessed_at")

    op.drop_index("ix_lesson_materials_course_service_id",
                  table_name="lesson_materials")
    with op.batch_alter_table("lesson_materials") as batch:
        batch.drop_column("is_demo")
        batch.drop_column("material_kind")
        batch.drop_column("uploaded_by")
        batch.drop_column("course_service_id")
        batch.alter_column("lesson_id", existing_type=sa.String(36),
                           nullable=False)

    with op.batch_alter_table("lessons") as batch:
        batch.drop_column("external_url")
        batch.drop_column("lesson_type")

    with op.batch_alter_table("course_modules") as batch:
        batch.drop_column("description")

    op.drop_index("ix_reviews_course_service_id", table_name="reviews")
    with op.batch_alter_table("reviews") as batch:
        batch.drop_constraint("uq_review_student_course", type_="unique")
        batch.drop_column("course_service_id")
        batch.alter_column("booking_id", existing_type=sa.String(36),
                           nullable=False)

    op.drop_index("ix_teacher_services_category_id", table_name="teacher_services")
    with op.batch_alter_table("teacher_services") as batch:
        for column in ("published_at", "is_demo", "total_duration_minutes",
                       "language", "thumbnail_key", "prerequisite_mode",
                       "prerequisites_text", "objectives_json", "difficulty",
                       "category_id"):
            batch.drop_column(column)

    op.drop_table("course_categories")
