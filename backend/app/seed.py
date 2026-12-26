"""Idempotent development seed: reference data + clearly-labelled DEMO accounts.
Run: python -m app.seed   (never run automatically in production)
Demo passwords are documented in README and must be changed/removed before
any real deployment."""
from datetime import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.models import (AcademicLevel, Availability, ListingStatus,
                           PsychologistProfile, ResearcherMentorshipRequest,
                           ResearcherProfile, Role, ServiceKind, Skill,
                           StudentProfile, Subject, TeacherLevel,
                           TeacherProfile, TeacherService, TeacherSkill,
                           TeacherSubject, TeachingMode, User,
                           VerificationStatus)
from app.db.session import SessionLocal
# Register every phase's models (FK targets such as course_categories live
# in models_phase06; without this `python -m app.seed` fails on flush).
from app.db import (models_phase03, models_phase04, models_phase05,  # noqa: F401
                    models_phase06, models_phase07, models_phase2,
                    models_phase3, models_v2)

LEVELS = [("MATRIC", "Matric", 1), ("INTERMEDIATE", "Intermediate", 2), ("BS", "BS", 3),
          ("MPHIL_MS", "MPhil/MS", 4), ("PHD", "PhD", 5)]
SUBJECTS = ["Mathematics", "Physics", "Chemistry", "Biology", "English", "Computer Science",
            "Programming", "Data Science", "Statistics", "Urdu", "Islamiyat", "Economics"]
SKILLS = ["Exam Preparation", "Assignment Help", "Research Methods", "IELTS", "Python",
          "Web Development", "Thesis Guidance", "Concept Building"]

DEMO_TEACHERS = [
    dict(email="demo.teacher1@skillbridge.example", name="Dr. Ayesha Khan (Demo)",
         headline="Mathematics specialist for Matric to BS", subjects=["Mathematics", "Statistics"],
         skills=["Exam Preparation", "Concept Building"], levels=["MATRIC", "INTERMEDIATE", "BS"],
            exp=9, rating=(0.0, 0), city="Lahore",
         services=[("One-to-one Mathematics session", ServiceKind.SERVICE, 2500, 60, "BS"),
                   ("Matric Mathematics crash course", ServiceKind.COURSE, 18000, 60, "MATRIC")]),
    dict(email="demo.teacher2@skillbridge.example", name="Prof. Bilal Ahmed (Demo)",
         headline="Physics and research mentor for MPhil/PhD", subjects=["Physics"],
         skills=["Research Methods", "Thesis Guidance"], levels=["BS", "MPHIL_MS", "PHD"],
         exp=14, rating=(0.0, 0), city="Islamabad",
         services=[("Advanced Physics mentoring", ServiceKind.SERVICE, 4000, 90, "MPHIL_MS"),
                   ("Research proposal workshop", ServiceKind.WORKSHOP, 6000, 180, "PHD")]),
    dict(email="demo.teacher3@skillbridge.example", name="Ms. Fatima Noor (Demo)",
         headline="English and IELTS coach", subjects=["English"],
         skills=["IELTS", "Assignment Help"], levels=["INTERMEDIATE", "BS"],
         exp=6, rating=(0.0, 0), city="Karachi",
         services=[("IELTS speaking practice", ServiceKind.SERVICE, 2000, 45, "BS"),
                   ("Academic writing seminar", ServiceKind.SEMINAR, 1500, 120, "BS")]),
    dict(email="demo.teacher4@skillbridge.example", name="Mr. Hassan Raza (Demo)",
         headline="Computer Science and Python programming", subjects=["Computer Science", "Programming"],
         skills=["Python", "Web Development"], levels=["INTERMEDIATE", "BS", "MPHIL_MS"],
         exp=8, rating=(0.0, 0), city="Faisalabad",
         services=[("Python programming session", ServiceKind.SERVICE, 3000, 60, "BS"),
                   ("Data Science foundations course", ServiceKind.COURSE, 25000, 90, "BS")]),
]


def _subject(db: Session, name: str) -> Subject:
    return db.scalar(select(Subject).where(Subject.name == name))


def seed(db: Session) -> None:
    for code, label, order in LEVELS:
        if not db.scalar(select(AcademicLevel).where(AcademicLevel.code == code)):
            db.add(AcademicLevel(code=code, label=label, sort_order=order))
    for name in SUBJECTS:
        if not db.scalar(select(Subject).where(Subject.name == name)):
            db.add(Subject(name=name, slug=name.lower().replace(" ", "-")))
    for name in SKILLS:
        if not db.scalar(select(Skill).where(Skill.name == name)):
            db.add(Skill(name=name))
    db.flush()

    settings = get_settings()
    if settings.admin_email and settings.admin_password:
        if not db.scalar(select(User).where(User.email == settings.admin_email.lower())):
            db.add(User(email=settings.admin_email.lower(),
                        password_hash=hash_password(settings.admin_password),
                        full_name=settings.admin_name, role=Role.ADMIN, email_verified=True))
            print(f"Admin provisioned: {settings.admin_email}")

    demo_users = [("demo.student@skillbridge.example", "Demo Student", Role.STUDENT),
                  ("demo.psychologist@skillbridge.example", "Demo Psychologist", Role.PSYCHOLOGIST),
                  ("demo.researcher@skillbridge.example", "Demo Researcher (Mentor)", Role.RESEARCHER)]
    for email, name, role in demo_users:
        if not db.scalar(select(User).where(User.email == email)):
            user = User(email=email, password_hash=hash_password("DemoPass123"), full_name=name,
                        role=role, email_verified=True)
            db.add(user); db.flush()
            if role == Role.STUDENT:
                db.add(StudentProfile(user_id=user.id, academic_level="BS",
                                      institution="Demo University"))
            elif role == Role.RESEARCHER:
                db.add(ResearcherProfile(
                    user_id=user.id, headline="Research mentor (demo seed data)",
                    bio="Clearly-labelled demo researcher/mentor account for local "
                        "development and evaluation of SkillBridge AI Phase 1.",
                    institution="Demo University",
                    research_interests='["Adaptive learning", "Learning analytics", "Research methods"]',
                    expertise="Thesis guidance, research design, academic writing",
                    experience_years=10,
                    verification_status=VerificationStatus.VERIFIED))
            else:
                db.add(PsychologistProfile(user_id=user.id, specialization="Student wellbeing",
                                           verification_status=VerificationStatus.VERIFIED))

    # Pending-verification demo accounts so the admin approve/reject
    # workflow can be exercised immediately after seeding (demo data only).
    for email, name, role in [
            ("demo.pending.teacher@skillbridge.example", "Demo Pending Teacher", Role.TEACHER),
            ("demo.pending.psychologist@skillbridge.example", "Demo Pending Psychologist", Role.PSYCHOLOGIST),
            ("demo.pending.researcher@skillbridge.example", "Demo Pending Researcher", Role.RESEARCHER)]:
        if not db.scalar(select(User).where(User.email == email)):
            user = User(email=email, password_hash=hash_password("DemoPass123"),
                        full_name=name, role=role, email_verified=True)
            db.add(user); db.flush()
            if role == Role.TEACHER:
                db.add(TeacherProfile(user_id=user.id, headline="Awaiting verification (demo)",
                                      verification_status=VerificationStatus.PENDING))
            elif role == Role.PSYCHOLOGIST:
                db.add(PsychologistProfile(user_id=user.id, specialization="Awaiting verification (demo)",
                                           verification_status=VerificationStatus.PENDING))
            else:
                db.add(ResearcherProfile(user_id=user.id, headline="Awaiting verification (demo)",
                                         institution="Demo University",
                                         verification_status=VerificationStatus.PENDING))
    db.flush()
    _demo_student = db.scalar(select(User).where(
        User.email == "demo.student@skillbridge.example"))
    _demo_researcher = db.scalar(select(ResearcherProfile).join(
        User, ResearcherProfile.user_id == User.id).where(
        User.email == "demo.researcher@skillbridge.example"))
    if _demo_student and _demo_researcher and not db.scalar(
            select(ResearcherMentorshipRequest).where(
                ResearcherMentorshipRequest.researcher_id == _demo_researcher.id,
                ResearcherMentorshipRequest.student_id == _demo_student.id)):
        db.add(ResearcherMentorshipRequest(
            researcher_id=_demo_researcher.id, student_id=_demo_student.id,
            topic="Choosing a final-year research topic (demo seed request)",
            message="Demo seed data: guidance on narrowing a research question.",
            status="PENDING"))
        db.flush()

    for spec in DEMO_TEACHERS:
        existing_user = db.scalar(select(User).where(User.email == spec["email"]))
        if existing_user:
            if existing_user.teacher_profile:
                existing_user.teacher_profile.rating_avg = 0
                existing_user.teacher_profile.rating_count = 0
            continue
        user = User(email=spec["email"], password_hash=hash_password("DemoPass123"),
                    full_name=spec["name"], role=Role.TEACHER, email_verified=True)
        db.add(user); db.flush()
        profile = TeacherProfile(
            user_id=user.id, headline=spec["headline"],
            bio=f"{spec['name']} is a clearly-labelled demo teacher account for local "
                f"development and evaluation of SkillBridge AI Phase 1.",
            qualifications="Demo qualifications on file (seed data).",
            experience_years=spec["exp"], languages="English, Urdu",
            teaching_mode=TeachingMode.ONLINE, city=spec["city"], trial_available=True,
            trial_duration_minutes=30, verification_status=VerificationStatus.VERIFIED,
            hourly_price_pkr=min(s[2] for s in spec["services"]
                                 if s[1] == ServiceKind.SERVICE),
            rating_avg=spec["rating"][0], rating_count=spec["rating"][1])
        db.add(profile); db.flush()
        for name in spec["subjects"]:
            db.add(TeacherSubject(teacher_id=profile.id, subject_id=_subject(db, name).id))
        for name in spec["skills"]:
            skill = db.scalar(select(Skill).where(Skill.name == name))
            db.add(TeacherSkill(teacher_id=profile.id, skill_id=skill.id))
        for code in spec["levels"]:
            level = db.scalar(select(AcademicLevel).where(AcademicLevel.code == code))
            db.add(TeacherLevel(teacher_id=profile.id, level_id=level.id))
        for weekday in range(5):  # Mon-Fri 09:00-17:00 Asia/Karachi
            db.add(Availability(teacher_id=profile.id, weekday=weekday,
                                start_time=time(9, 0), end_time=time(17, 0),
                                timezone="Asia/Karachi"))
        for title, kind, price, duration, level_code in spec["services"]:
            db.add(TeacherService(
                teacher_id=profile.id, kind=kind, title=title,
                description=f"{title} with {spec['name']}. Demo listing created by the seed command.",
                subject_id=_subject(db, spec["subjects"][0]).id, level_code=level_code,
                price_pkr=price, duration_minutes=duration, mode=TeachingMode.ONLINE,
                status=ListingStatus.APPROVED))
    db.commit()
    print("Seed complete.")


def seed_phase2(db: Session) -> None:
    """Idempotent Phase 2 demo data (labelled demo, seed command only)."""
    import json as _json

    from app.core.phase2 import ensure_gamification_catalog
    from app.db.models_phase2 import (Announcement, Assessment,
                                      AssessmentQuestion, CourseModule,
                                      Difficulty, Lesson,
                                      PsychologistAvailability)

    ensure_gamification_catalog(db)

    # Research mentor: demo teacher 2 (Physics / MPhil-PhD).
    mentor_user = db.scalar(select(User).where(
        User.email == "demo.teacher2@skillbridge.example"))
    if mentor_user and mentor_user.teacher_profile:
        mentor_user.teacher_profile.is_research_mentor = True
        mentor_user.teacher_profile.research_domains = _json.dumps(
            ["Astrophysics", "Materials Science", "Research Methods"])

    # Course content for the two seeded demo courses.
    demo_courses = {
        "Matric Mathematics crash course": [
            ("Algebra Foundations", ["Linear equations refresher",
                                     "Quadratic equations step by step",
                                     "Word problems practice"]),
            ("Geometry Essentials", ["Triangles and congruence",
                                     "Circles: theorems that matter"]),
        ],
        "Data Science foundations course": [
            ("Python for Data", ["NumPy essentials", "Pandas dataframes"]),
            ("Statistics Basics", ["Mean, median and spread",
                                   "Probability intuition"]),
        ],
    }
    for title, modules in demo_courses.items():
        course = db.scalar(select(TeacherService).where(TeacherService.title == title))
        if not course:
            continue
        if db.scalar(select(CourseModule).where(
                CourseModule.course_service_id == course.id)):
            continue
        for mi, (module_title, lessons) in enumerate(modules):
            module = CourseModule(course_service_id=course.id, title=module_title,
                                  sort_order=mi)
            db.add(module); db.flush()
            for li, lesson_title in enumerate(lessons):
                db.add(Lesson(
                    module_id=module.id, title=lesson_title, sort_order=li,
                    duration_minutes=30, is_preview=(mi == 0 and li == 0),
                    content=f"Demo lesson content for '{lesson_title}'. "
                            f"This seeded lesson exists so enrollment, progress "
                            f"and materials workflows can be evaluated locally."))

    # Published demo assessment by demo teacher 1.
    teacher1 = db.scalar(select(User).where(
        User.email == "demo.teacher1@skillbridge.example"))
    if teacher1 and not db.scalar(select(Assessment).where(
            Assessment.title == "Algebra Basics Check (Demo)")):
        assessment = Assessment(
            created_by=teacher1.id, title="Algebra Basics Check (Demo)",
            description="Seeded demo assessment for evaluating the assessment workflow.",
            subject_name="Mathematics", topic="Algebra", level_code="BS",
            duration_minutes=15, max_attempts=3, require_all_answers=True,
            pass_percent=50, is_published=True, is_practice=True)
        db.add(assessment); db.flush()
        questions = [
            ("What is x if 2x + 6 = 14?", ["3", "4", "5", "10"], 1, Difficulty.EASY),
            ("Which expression equals (x+2)(x+3)?",
             ["x^2+5x+6", "x^2+6x+5", "x^2+5x+5", "x^2+6"], 0, Difficulty.MEDIUM),
            ("The roots of x^2 - 5x + 6 = 0 are:",
             ["1 and 6", "2 and 3", "-2 and -3", "5 and 6"], 1, Difficulty.MEDIUM),
            ("If f(x)=3x^2, what is f'(x)?", ["3x", "6x", "x^2", "6"], 1, Difficulty.HARD),
        ]
        for i, (prompt, options, correct, difficulty) in enumerate(questions):
            db.add(AssessmentQuestion(
                assessment_id=assessment.id, prompt=prompt,
                options_json=_json.dumps(options), correct_option_index=correct,
                difficulty=difficulty, topic="Algebra", points=1, sort_order=i))

    # Psychologist demo profile + availability.
    psych_user = db.scalar(select(User).where(
        User.email == "demo.psychologist@skillbridge.example"))
    if psych_user and psych_user.psychologist_profile:
        profile = psych_user.psychologist_profile
        profile.bio = ("Demo psychologist account for local evaluation of the "
                       "wellbeing module. Not a real clinician.")
        profile.experience_years = 7
        profile.session_fee_pkr = 3000
        if not db.scalar(select(PsychologistAvailability).where(
                PsychologistAvailability.psychologist_id == profile.id)):
            for weekday in range(5):
                db.add(PsychologistAvailability(
                    psychologist_id=profile.id, weekday=weekday,
                    start_time=time(10, 0), end_time=time(16, 0),
                    timezone="Asia/Karachi"))

    admin = db.scalar(select(User).where(User.role == Role.ADMIN))
    if admin and not db.scalar(select(Announcement).where(
            Announcement.title == "Welcome to SkillBridge Phase 2 (Demo)")):
        db.add(Announcement(
            created_by=admin.id, title="Welcome to SkillBridge Phase 2 (Demo)",
            body="Courses, assessments, gamification, research mentorship and "
                 "wellbeing support are now available. This is seeded demo content."))
    db.commit()
    print("Phase 2 seed complete.")


SAMPLE_DOCS = [
    ("Study Skills Basics (Sample)", "study-skills-basics.txt",
     "Study skills basics. Effective study uses spaced repetition: review "
     "material after one day, three days and one week instead of cramming. "
     "Active recall means closing the book and writing what you remember. "
     "Pomodoro sessions of 25 minutes focused study with 5 minute breaks "
     "help concentration. Set a specific goal for each session, practise "
     "with past questions, and sleep well before an exam."),
    ("Research Methods Basics (Sample)", "research-methods-basics.txt",
     "Research methods basics. A research question should be specific and "
     "answerable. Literature review means finding, reading and comparing "
     "prior studies before collecting data. Quantitative methods measure "
     "variables numerically; qualitative methods explore meaning through "
     "interviews and observation. Always cite sources, avoid plagiarism, "
     "and get ethics approval before involving human participants."),
    ("SkillBridge Platform Guide (Sample)", "platform-guide.txt",
     "SkillBridge platform guide. Students can search verified teachers, "
     "request a trial session, enrol in courses, take assessments and set "
     "learning goals. Teachers publish services and courses after "
     "verification. The AI assistant can find teachers and courses, "
     "summarise your progress and answer from your uploaded documents, "
     "but it cannot book, enrol or pay on your behalf."),
]

MODEL_SEEDS = [
    ("performance_prediction", "performance_prediction",
     "Predicts target_percent from learning features. NOT_CONFIGURED until "
     "trained on a real registered dataset and deployed by an admin."),
    ("recommender", "recommendation",
     "Teacher/course recommendation. Baseline hybrid rules are live; no "
     "learned ranker is trained."),
    ("irt_adaptive", "adaptive_testing",
     "1PL/2PL adaptive practice with difficulty-based item parameters; "
     "uncalibrated until real response data is calibrated."),
    ("wellbeing_risk", "wellbeing",
     "No wellbeing risk model is trained; no risk scores are produced."),
]


def seed_phase3(db: Session) -> None:
    """Idempotent Phase 3 seed: labelled sample documents (PUBLIC_SAMPLE)
    chunked/embedded through the real pipeline + NOT_CONFIGURED model
    metadata. No trained model, metric or prediction is seeded."""
    from app.core.storage import get_storage
    from app.db.models_phase2 import ModelMetadata, ModelVersion
    from app.db.models_phase3 import AiDocument
    from app.modules.ai.rag.pipeline import ingest_document

    admin = db.scalar(select(User).where(User.role == Role.ADMIN))
    for title, filename, text in SAMPLE_DOCS:
        if db.scalar(select(AiDocument).where(
                AiDocument.title == title, AiDocument.is_sample.is_(True))):
            continue
        data = text.encode("utf-8")
        doc = AiDocument(owner_id=admin.id if admin else None, title=title,
                         filename=filename, content_type="text/plain",
                         visibility="PUBLIC_SAMPLE", is_sample=True,
                         status="PENDING")
        doc.storage_key = get_storage().save("ai-documents", data, ".txt")
        db.add(doc)
        db.flush()
        ingest_document(db, doc, data)
    for name, task, description in MODEL_SEEDS:
        if db.scalar(select(ModelMetadata).where(ModelMetadata.name == name)):
            continue
        metadata = ModelMetadata(name=name, task=task, description=description)
        db.add(metadata)
        db.flush()
        db.add(ModelVersion(model_id=metadata.id,
                            version="0.0.0-not-configured",
                            status="NOT_CONFIGURED"))
    db.commit()
    seed_phase03_bank(db)
    print("Phase 3 seed complete.")


def seed_phase03_bank(db: Session) -> None:
    """Phase 03 adaptive-assessment question bank (idempotent)."""
    from app.modules.phase03.engine import seed_bank
    total = seed_bank(db)
    print(f"Phase 03 question bank seeded: {total} questions.")


def seed_phase04(db: Session) -> None:
    """Idempotent Phase 04 seed: the labelled sample catalog only.

    No demo interaction signals are seeded (collaborative filtering uses
    real signals only; cold start is handled by density scaling), and no
    fake users are created."""
    from app.modules.phase04.catalog import seed_catalog
    inserted = seed_catalog(db)
    db.commit()
    print(f"Phase 04 sample catalog seeded: {inserted} new items.")


def seed_phase05(db: Session) -> None:
    """Idempotent Phase 05 seed: XP config, levels, badges, challenges,
    rewards (defaults only; no fake student activity)."""
    from app.modules.phase05.catalog import ensure_catalog
    ensure_catalog(db)
    db.commit()
    print("Phase 05 gamification catalog seeded.")


def seed_phase06(db: Session) -> None:
    """Idempotent Phase 06 LMS demo data (labelled demo, seed command only).

    One free published demo course with authored text lessons, a real text
    material file in private storage, a published assignment and quiz, and
    an upcoming demo live class (external-link provider; the Meet URL is a
    labelled demo placeholder, not a real meeting). No fake video."""
    import json as _json
    from datetime import datetime, timedelta, timezone

    from app.core.storage import get_storage
    from app.db.models import Course as CourseDetail
    from app.db.models_phase06 import (Assignment, CourseCategory,
                                       CourseCompletionConfig, LiveClass)
    from app.db.models_phase2 import (Assessment, AssessmentQuestion,
                                      CourseModule, Difficulty, Lesson,
                                      LessonMaterial)

    for name, desc in [("Programming", "Software development and coding"),
                       ("Mathematics", "Maths from school to university"),
                       ("Science", "Physics, chemistry and biology"),
                       ("Languages", "English, Urdu and IELTS"),
                       ("Data Science", "Statistics, ML and analytics")]:
        if not db.scalar(select(CourseCategory).where(CourseCategory.name == name)):
            db.add(CourseCategory(name=name, slug=name.lower().replace(" ", "-"),
                                  description=desc))
    db.flush()

    teacher_user = db.scalar(select(User).where(
        User.email == "demo.teacher4@skillbridge.example"))
    if not teacher_user or not teacher_user.teacher_profile:
        db.commit()
        print("Phase 06 seed: demo teacher missing, categories only.")
        return
    title = "Python Basics for Beginners (Demo)"
    course = db.scalar(select(TeacherService).where(TeacherService.title == title))
    if course is None:
        category = db.scalar(select(CourseCategory).where(
            CourseCategory.name == "Programming"))
        course = TeacherService(
            teacher_id=teacher_user.teacher_profile.id, kind=ServiceKind.COURSE,
            title=title,
            description="A clearly-labelled demo LMS course: variables, "
                        "loops, functions and lists in Python, with text "
                        "lessons, an assignment, a quiz and a live class.",
            subject_id=_subject(db, "Programming").id, level_code="BS",
            price_pkr=0, duration_minutes=60, mode=TeachingMode.ONLINE,
            status=ListingStatus.APPROVED, category_id=category.id,
            difficulty="beginner", language="English", is_demo=True,
            objectives_json=_json.dumps([
                "Write and run small Python programs",
                "Use variables, conditionals and loops",
                "Define functions and work with lists"]),
            prerequisites_text="No prior programming experience needed.",
            total_duration_minutes=120,
            published_at=datetime.now(timezone.utc))
        db.add(course)
        db.flush()
        db.add(CourseDetail(service_id=course.id, total_sessions=4,
                            curriculum="Demo curriculum"))
        db.add(CourseCompletionConfig(course_service_id=course.id))
        modules = [
            ("Getting Started", [
                ("What Python is and where it runs",
                 "Python is a general-purpose programming language known for "
                 "readable syntax. Code runs top to bottom, one statement at "
                 "a time. In this demo lesson you would install Python, open "
                 "a terminal, and run your first program: print('Hello'). "
                 "The print function writes text to the screen, and strings "
                 "are written in quotes."),
                ("Variables and types",
                 "A variable is a name bound to a value: age = 21 binds the "
                 "name age to the integer 21. Python infers types: int for "
                 "whole numbers, float for decimals, str for text, bool for "
                 "True and False. Names should describe what they hold, and "
                 "assignment uses a single equals sign while comparison "
                 "uses two."),
            ]),
            ("Control Flow and Functions", [
                ("Conditionals and loops",
                 "An if statement runs a block only when its condition is "
                 "true; elif and else cover the other cases. A for loop "
                 "repeats over a sequence, for example for i in range(5): "
                 "runs five times with i from 0 to 4. Indentation, not "
                 "braces, defines blocks in Python."),
                ("Functions and lists",
                 "A function groups reusable code: def greet(name): returns "
                 "a greeting string. Lists hold ordered items in square "
                 "brackets, support indexing from 0, and grow with append. "
                 "Combining functions and lists lets you process collections "
                 "of data in a few clear lines."),
            ]),
        ]
        first_lesson = None
        for mi, (module_title, lessons) in enumerate(modules):
            module = CourseModule(course_service_id=course.id,
                                  title=module_title, sort_order=mi)
            db.add(module)
            db.flush()
            for li, (lesson_title, content) in enumerate(lessons):
                lesson = Lesson(module_id=module.id, title=lesson_title,
                                lesson_type="text", content=content,
                                duration_minutes=20, sort_order=li,
                                is_preview=(mi == 0 and li == 0))
                db.add(lesson)
                db.flush()
                if first_lesson is None:
                    first_lesson = lesson
        notes = (b"Python Basics demo notes\n\n"
                 b"print() writes to the screen. Variables bind names to "
                 b"values. if/elif/else choose a branch; for loops repeat "
                 b"over sequences; def defines a function; lists are "
                 b"ordered and index from 0.\n")
        key = get_storage().save("private", notes, ".txt")
        db.add(LessonMaterial(
            lesson_id=first_lesson.id, course_service_id=course.id,
            uploaded_by=teacher_user.id, material_kind="document",
            is_demo=True, title="Python basics notes (Demo)",
            storage_key=key, original_filename="python-basics-notes.txt",
            content_type="text/plain", size_bytes=len(notes)))
        db.add(Assignment(
            course_service_id=course.id, title="Write a greeting program (Demo)",
            instructions="Write a Python program that asks for a name and "
                         "prints a greeting. Submit your code as text or a "
                         ".txt file.",
            deadline=datetime.now(timezone.utc) + timedelta(days=14),
            max_marks=20, allowed_formats_json=_json.dumps(["txt", "pdf"]),
            submission_type="either", status="published", is_demo=True))
        quiz = Assessment(
            created_by=teacher_user.id, course_service_id=course.id,
            title="Python Basics Check (Demo)",
            description="Demo quiz with MCQ, true/false and short-answer "
                        "questions.", subject_name="Programming",
            topic=title, duration_minutes=15, max_attempts=3,
            pass_percent=50, is_published=True, is_practice=False,
            results_visibility="immediate", is_demo=True)
        db.add(quiz)
        db.flush()
        questions = [
            ("mcq", "Which keyword defines a function in Python?",
             ["func", "def", "function", "lambda only"], 1, None),
            ("true_false", "Python lists are indexed starting from 0.",
             ["True", "False"], 0, None),
            ("short_answer", "In one sentence, what does print() do?",
             [], -1, "It writes/outputs values to the screen (stdout)."),
        ]
        for i, (qtype, prompt, options, correct, correct_text) in enumerate(questions):
            db.add(AssessmentQuestion(
                assessment_id=quiz.id, prompt=prompt, question_type=qtype,
                options_json=_json.dumps(options),
                correct_option_index=correct, correct_answer_text=correct_text,
                points=2 if qtype == "short_answer" else 1, sort_order=i,
                difficulty=Difficulty.EASY, topic=title))
        db.add(LiveClass(
            course_service_id=course.id, host_user_id=teacher_user.id,
            title="Python Basics live Q&A (Demo)",
            description="Demo live class. The meeting link is a labelled "
                        "placeholder for local evaluation.",
            starts_at=datetime.now(timezone.utc) + timedelta(days=3),
            duration_minutes=60, timezone="Asia/Karachi",
            provider_type="external_link",
            participant_url="https://meet.google.com/dem-olms-clas",
            provider_status="external_link", is_demo=True))
    db.commit()
    print("Phase 06 LMS demo seed complete.")


def seed_all(db: Session) -> None:
    """Populate all idempotent demo accounts, listings, and learning catalogs."""
    seed(db)
    seed_phase2(db)
    seed_phase3(db)
    seed_phase04(db)
    seed_phase05(db)
    seed_phase06(db)


if __name__ == "__main__":
    with SessionLocal() as session:
        seed_all(session)


