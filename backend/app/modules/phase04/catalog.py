"""Catalog provider layer + candidate construction.

InternalCatalogProvider reads CatalogResource rows (sample catalog, clearly
labelled provider='SkillBridge Sample Catalog', is_sample=True) plus real
approved TeacherService courses. A future external provider only needs to
implement the CatalogProvider protocol. Candidates also include verified
teachers and verified researcher mentors from the live marketplace tables.
Eligibility (rules first): teacher/mentor verified + account ACTIVE;
course APPROVED + teacher verified/active + not already enrolled.
"""
import json
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (AccountStatus, Availability, ListingStatus,
                           ResearcherProfile, Role, ServiceKind,
                           TeacherProfile, TeacherService, User,
                           VerificationStatus)
from app.db.models_phase04 import CatalogResource

SAMPLE_PROVIDER = "SkillBridge Sample Catalog"

# slug, title, subject, type, difficulty, price_pkr, hours, topics, required, description
_RAW = [
 ("python-foundations-course", "Python Programming Foundations", "Programming", "COURSE", "BEGINNER", 0, 20,
  ["python", "programming", "coding"], ["none"],
  "Learn Python programming from scratch: variables, loops, functions and problem solving for beginners."),
 ("python-oop-course", "Object-Oriented Programming in Python and Java", "Programming", "COURSE", "INTERMEDIATE", 6000, 16,
  ["oop", "object oriented", "classes", "java", "python"], ["python basics"],
  "Master object oriented programming: classes, inheritance, polymorphism and design principles in Python and Java."),
 ("dsa-mastery-course", "Data Structures and Algorithms Mastery", "Computer Science", "COURSE", "INTERMEDIATE", 9000, 30,
  ["data structures", "algorithms", "dsa", "trees", "graphs", "sorting"], ["programming basics"],
  "Data structures and algorithms for interviews and software engineering: arrays, linked lists, trees, graphs, sorting, dynamic programming and complexity analysis."),
 ("dsa-interview-resource", "Technical Interview DSA Practice Pack", "Computer Science", "RESOURCE", "INTERMEDIATE", 0, 12,
  ["dsa", "algorithms", "interviews", "problem solving"], ["data structures basics"],
  "Free practice pack of data structures and algorithms interview problems with explained solutions."),
 ("ml-fundamentals-course", "Machine Learning Fundamentals", "Artificial Intelligence", "COURSE", "INTERMEDIATE", 15000, 36,
  ["machine learning", "ai", "artificial intelligence", "python", "statistics"], ["python", "statistics basics"],
  "Machine learning fundamentals: regression, classification, model evaluation and scikit-learn projects for aspiring AI engineers and data scientists."),
 ("deep-learning-course", "Deep Learning and Neural Networks", "Artificial Intelligence", "COURSE", "ADVANCED", 22000, 40,
  ["deep learning", "neural networks", "ai", "pytorch", "computer vision", "nlp"], ["machine learning", "python"],
  "Deep learning with PyTorch: neural networks, CNNs for computer vision, transformers and NLP applications."),
 ("ai-math-resource", "Mathematics for Machine Learning Notes", "Artificial Intelligence", "RESOURCE", "BEGINNER", 0, 10,
  ["mathematics", "linear algebra", "statistics", "machine learning", "ai"], ["basic algebra"],
  "Free notes on linear algebra, probability and statistics needed for machine learning and artificial intelligence."),
 ("nlp-course", "Natural Language Processing Essentials", "Artificial Intelligence", "COURSE", "ADVANCED", 18000, 28,
  ["nlp", "natural language processing", "ai", "transformers", "text"], ["python", "machine learning"],
  "Natural language processing: text classification, embeddings, transformers and LLM application basics."),
 ("data-science-course", "Data Science with Python and Pandas", "Data Science", "COURSE", "BEGINNER", 12000, 32,
  ["data science", "python", "pandas", "statistics", "visualization", "analytics"], ["python basics"],
  "Data science workflow with Python, Pandas, statistics, data visualization and SQL for analytics roles."),
 ("sql-database-course", "SQL and Database Management", "Database Management", "COURSE", "BEGINNER", 5000, 18,
  ["sql", "database", "dbms", "mysql", "postgresql", "queries"], ["none"],
  "Database management with SQL: schema design, normalization, joins, indexes and PostgreSQL/MySQL practice."),
 ("web-frontend-course", "Frontend Web Development with React", "Web Development", "COURSE", "BEGINNER", 10000, 30,
  ["web development", "react", "javascript", "frontend", "html", "css"], ["html basics"],
  "Frontend web development: HTML, CSS, JavaScript and React to build modern full stack ready interfaces."),
 ("web-backend-course", "Backend APIs with FastAPI and Node", "Web Development", "COURSE", "INTERMEDIATE", 11000, 28,
  ["web development", "backend", "api", "full stack", "fastapi", "node", "database"], ["python or javascript"],
  "Backend web development: REST APIs, authentication, databases and deployment for full stack developers."),
 ("fullstack-project-resource", "Full-Stack Portfolio Project Guide", "Web Development", "RESOURCE", "INTERMEDIATE", 0, 8,
  ["full stack", "web", "project", "react", "api"], ["web basics"],
  "Free guide to planning and shipping a full stack portfolio project with React and a REST API."),
 ("mobile-flutter-course", "Mobile App Development with Flutter", "Mobile Development", "COURSE", "INTERMEDIATE", 13000, 30,
  ["mobile", "flutter", "dart", "app development"], ["programming basics"],
  "Build cross-platform mobile apps with Flutter and Dart, from UI widgets to publishing."),
 ("cybersecurity-course", "Cybersecurity Fundamentals and Ethical Hacking", "Cybersecurity", "COURSE", "INTERMEDIATE", 16000, 34,
  ["cybersecurity", "security", "ethical hacking", "networks", "linux", "cryptography"], ["networking basics"],
  "Cybersecurity fundamentals: threats, cryptography, network security, Linux hardening and ethical hacking labs."),
 ("networks-course", "Computer Networks Essentials", "Computer Networks", "COURSE", "BEGINNER", 7000, 22,
  ["computer networks", "networking", "tcp", "osi", "protocols", "routing"], ["none"],
  "Computer networks from the OSI model to TCP/IP, routing, DNS and network troubleshooting."),
 ("operating-systems-course", "Operating Systems Concepts", "Operating Systems", "COURSE", "INTERMEDIATE", 8000, 24,
  ["operating systems", "os", "processes", "threads", "linux", "memory management"], ["c basics"],
  "Operating systems: processes, threads, scheduling, memory management, file systems and Linux internals."),
 ("cloud-aws-course", "Cloud Computing with AWS", "Cloud Computing", "COURSE", "INTERMEDIATE", 17000, 26,
  ["cloud computing", "aws", "devops", "deployment"], ["linux basics"],
  "Cloud computing on AWS: compute, storage, networking, IAM and deploying applications."),
 ("devops-resource", "Git, Docker and DevOps Starter Guide", "Software Engineering", "RESOURCE", "BEGINNER", 0, 9,
  ["git", "docker", "devops", "software engineering", "deployment"], ["command line basics"],
  "Free starter guide to Git workflows, Docker containers and CI/CD for software engineering teams."),
 ("software-engineering-course", "Software Engineering and Design Patterns", "Software Engineering", "COURSE", "INTERMEDIATE", 9500, 24,
  ["software engineering", "design patterns", "testing", "agile", "sdlc", "git"], ["oop"],
  "Software engineering practice: SDLC, agile, testing, design patterns and code quality."),
 ("research-methods-resource", "Research Methods and Thesis Writing Guide", "Research", "RESOURCE", "BEGINNER", 0, 7,
  ["research", "thesis", "methodology", "academic writing", "publications"], ["none"],
  "Free guide to research methodology, literature review, thesis structure and academic writing for research opportunities."),
 ("statistics-course", "Statistics for Data Science", "Data Science", "COURSE", "INTERMEDIATE", 8500, 20,
  ["statistics", "probability", "data science", "analytics"], ["basic mathematics"],
  "Statistics and probability for data science: distributions, hypothesis testing, regression and inference."),
 ("computer-vision-course", "Computer Vision Applications", "Artificial Intelligence", "COURSE", "ADVANCED", 20000, 30,
  ["computer vision", "ai", "deep learning", "opencv", "image"], ["python", "deep learning basics"],
  "Computer vision with OpenCV and deep learning: image classification, detection and deployment."),
 ("programming-problem-resource", "Competitive Programming Problem Set", "Programming", "RESOURCE", "ADVANCED", 0, 15,
  ["competitive programming", "algorithms", "problem solving", "coding"], ["algorithms basics"],
  "Free advanced competitive programming problems covering algorithms, graphs and dynamic programming."),
]

SAMPLE_CATALOG = [{
    "slug": slug, "title": title, "subject": subject, "item_type": itype,
    "difficulty": difficulty, "price_pkr": price, "duration_hours": hours,
    "topics": topics, "required_skills": required, "description": desc,
    "format": "Online course" if itype == "COURSE" else "Guided resource",
    "mode": "ONLINE", "provider": SAMPLE_PROVIDER, "is_sample": True,
    "overview": [f"Covers {', '.join(topics[:3])}",
                 f"{difficulty.title()} level, about {hours} hours",
                 "Sample catalog item for evaluating recommendations"],
} for slug, title, subject, itype, difficulty, price, hours, topics, required, desc in _RAW]


def seed_catalog(db: Session) -> int:
    """Idempotent by slug. Returns number of rows inserted."""
    inserted = 0
    for spec in SAMPLE_CATALOG:
        if db.scalar(select(CatalogResource).where(
                CatalogResource.slug == spec["slug"])):
            continue
        db.add(CatalogResource(
            slug=spec["slug"], title=spec["title"],
            description=spec["description"], subject=spec["subject"],
            topics_json=json.dumps(spec["topics"]),
            difficulty=spec["difficulty"],
            required_skills_json=json.dumps(spec["required_skills"]),
            duration_hours=spec["duration_hours"], format=spec["format"],
            item_type=spec["item_type"], mode=spec["mode"],
            provider=spec["provider"], price_pkr=spec["price_pkr"],
            is_sample=True, is_active=True,
            overview_json=json.dumps(spec["overview"])))
        inserted += 1
    db.flush()
    return inserted


def _loads(raw, default):
    try:
        value = json.loads(raw) if raw else default
    except (ValueError, TypeError):
        return default
    return value if isinstance(value, type(default)) else default


def _initials(name: str) -> str:
    parts = [p for p in (name or "?").replace("(", " ").split()
             if p and p[0].isalpha()]
    return "".join(p[0].upper() for p in parts[:2]) or "?"


def _mode(value) -> str | None:
    raw = value.value if hasattr(value, "value") else value
    return {"IN_PERSON": "PHYSICAL"}.get(raw, raw)


def _meta(**overrides) -> dict:
    meta = {"price_pkr": None, "hourly_price_pkr": None, "rating": None,
            "rating_count": None, "experience_years": None,
            "qualifications": None, "expertise": None, "subjects": [],
            "availability_summary": None, "availability": [],
            "verified": False, "mode": None, "level": None,
            "difficulty": None, "duration_hours": None, "provider": None,
            "is_sample": False, "subject": None, "required_skills": [],
            "research_interests": [], "institution": None, "overview": [],
            "source": None, "view_url": None}
    meta.update(overrides)
    return meta


def _slots_summary(slots) -> str | None:
    if not slots:
        return None
    days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    return ", ".join(f"{days[s['weekday']]} {s['start']}-{s['end']}"
                     for s in slots[:5])


class CatalogProvider(Protocol):
    def catalog_items(self, db: Session) -> list[dict]: ...


class InternalCatalogProvider:
    """CatalogResource rows + real approved TeacherService courses."""

    def catalog_items(self, db: Session) -> list[dict]:
        items = []
        for row in db.scalars(select(CatalogResource).where(
                CatalogResource.is_active.is_(True))):
            topics = _loads(row.topics_json, [])
            required = _loads(row.required_skills_json, [])
            kind = "course" if row.item_type == "COURSE" else "resource"
            items.append({
                "kind": kind, "item_id": row.id, "title": row.title,
                "subtitle": f"{row.subject} · {row.difficulty.title()}",
                "description": row.description,
                "initials": _initials(row.title),
                "text": " ".join([row.title, row.subject, row.description]
                                 + topics + required),
                "topics": topics, "price": row.price_pkr,
                "price_kind": "course", "mode": row.mode,
                "availability": [],
                "meta": _meta(price_pkr=row.price_pkr, mode=row.mode,
                              level=row.difficulty, difficulty=row.difficulty,
                              duration_hours=row.duration_hours,
                              provider=row.provider, is_sample=row.is_sample,
                              subject=row.subject, required_skills=required,
                              overview=_loads(row.overview_json, []),
                              source="catalog",
                              view_url=f"/student/recommendations/detail/{kind}/{row.id}"),
            })
        return items


def build_candidates(db: Session, user: User) -> list[dict]:
    """All eligible candidates across the four kinds."""
    candidates: list[dict] = []

    teachers = db.scalars(select(TeacherProfile).join(
        User, TeacherProfile.user_id == User.id).where(
        TeacherProfile.verification_status == VerificationStatus.VERIFIED,
        User.status == AccountStatus.ACTIVE)).all()
    for profile in teachers:
        owner = db.get(User, profile.user_id)
        subjects = [link.subject.name for link in profile.subjects if link.subject]
        skills = [link.skill.name for link in profile.skills if link.skill]
        slots = [{"weekday": a.weekday,
                  "start": a.start_time.strftime("%H:%M"),
                  "end": a.end_time.strftime("%H:%M")}
                 for a in profile.availability]
        text = " ".join(filter(None, [
            owner.full_name, profile.headline, profile.bio,
            profile.expertise, " ".join(subjects), " ".join(skills),
            profile.qualifications]))
        candidates.append({
            "kind": "teacher", "item_id": profile.id,
            "title": owner.full_name, "subtitle": profile.headline,
            "description": profile.bio, "initials": _initials(owner.full_name),
            "text": text, "topics": subjects + skills,
            "price": profile.hourly_price_pkr or None, "price_kind": "hourly",
            "mode": _mode(profile.teaching_mode), "availability": slots,
            "meta": _meta(hourly_price_pkr=profile.hourly_price_pkr or None,
                          price_pkr=profile.hourly_price_pkr or None,
                          rating=(profile.rating_avg if profile.rating_count else None),
                          rating_count=profile.rating_count,
                          experience_years=profile.experience_years,
                          qualifications=profile.qualifications,
                          expertise=profile.expertise, subjects=subjects,
                          availability_summary=_slots_summary(slots),
                          availability=slots, verified=True,
                          mode=_mode(profile.teaching_mode),
                          source="teacher",
                          view_url=f"/teachers/{profile.id}"),
        })

    mentors = db.scalars(select(ResearcherProfile).join(
        User, ResearcherProfile.user_id == User.id).where(
        ResearcherProfile.verification_status == VerificationStatus.VERIFIED,
        User.status == AccountStatus.ACTIVE)).all()
    for profile in mentors:
        owner = db.get(User, profile.user_id)
        interests = _loads(profile.research_interests, [])
        slots = []
        for slot in _loads(profile.weekly_availability, []):
            if isinstance(slot, dict) and isinstance(slot.get("weekday"), int):
                slots.append({"weekday": slot["weekday"],
                              "start": str(slot.get("start", "09:00")),
                              "end": str(slot.get("end", "17:00"))})
        text = " ".join(filter(None, [
            owner.full_name, profile.headline, profile.bio,
            profile.expertise, profile.institution, profile.publications,
            " ".join(interests), "research mentorship thesis"]))
        candidates.append({
            "kind": "mentor", "item_id": profile.id,
            "title": owner.full_name, "subtitle": profile.headline,
            "description": profile.bio, "initials": _initials(owner.full_name),
            "text": text, "topics": interests,
            "price": None, "price_kind": "hourly",
            "mode": "ONLINE", "availability": slots,
            "meta": _meta(experience_years=profile.experience_years,
                          qualifications=profile.academic_background,
                          expertise=profile.expertise, subjects=interests,
                          availability_summary=_slots_summary(slots),
                          availability=slots, verified=True, mode="ONLINE",
                          research_interests=interests,
                          institution=profile.institution,
                          overview=[profile.publications] if profile.publications else [],
                          source="mentor",
                          view_url=f"/student/recommendations/detail/mentor/{profile.id}"),
        })

    enrolled = set()
    try:
        from app.db.models_phase2 import Enrollment
        enrolled = {row.course_service_id for row in db.scalars(
            select(Enrollment).where(Enrollment.student_id == user.id))}
    except Exception:
        pass
    services = db.scalars(select(TeacherService).join(
        TeacherProfile, TeacherService.teacher_id == TeacherProfile.id).join(
        User, TeacherProfile.user_id == User.id).where(
        TeacherService.kind == ServiceKind.COURSE,
        TeacherService.status == ListingStatus.APPROVED,
        TeacherProfile.verification_status == VerificationStatus.VERIFIED,
        User.status == AccountStatus.ACTIVE)).all()
    for service in services:
        if service.id in enrolled:
            continue
        teacher = service.teacher
        owner = db.get(User, teacher.user_id)
        subject = service.subject.name if service.subject else None
        text = " ".join(filter(None, [service.title, service.description,
                                      subject, owner.full_name,
                                      teacher.expertise]))
        candidates.append({
            "kind": "course", "item_id": service.id, "title": service.title,
            "subtitle": f"{subject or 'Course'} · {owner.full_name}",
            "description": service.description,
            "initials": _initials(service.title), "text": text,
            "topics": [subject] if subject else [],
            "price": service.price_pkr, "price_kind": "course",
            "mode": _mode(service.mode), "availability": [],
            "meta": _meta(price_pkr=service.price_pkr,
                          rating=(teacher.rating_avg if teacher.rating_count else None),
                          rating_count=teacher.rating_count,
                          experience_years=teacher.experience_years,
                          expertise=teacher.expertise,
                          subjects=[subject] if subject else [],
                          verified=True, mode=_mode(service.mode),
                          level=service.level_code,
                          duration_hours=round(service.duration_minutes / 60, 2),
                          provider=owner.full_name, subject=subject,
                          source="teacher_course",
                          view_url=f"/courses/{service.id}"),
        })

    candidates += InternalCatalogProvider().catalog_items(db)
    return candidates
