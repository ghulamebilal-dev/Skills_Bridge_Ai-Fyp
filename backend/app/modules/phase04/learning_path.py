"""Personalized learning paths from goal templates.

Personalization: a milestone is pre-completed (SKIPPED with skip_reason)
when the matching assessment category is >=70% or the matching onboarding
technical skill is Advanced; weak assessment categories not covered by the
template get a remediation milestone inserted early; covered weak areas
raise that milestone's priority. estimated_weeks uses remaining hours /
weekly_hours (default 6). Generating archives the previous ACTIVE path.
"""
import json
import math

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import User
from app.db.models_phase04 import CatalogResource, LearningMilestone, LearningPath
from app.modules.phase04.rules import CATEGORY_KEYWORDS, keyword_hits


def _t(topic, description, category, prerequisites, priority, hours, keywords):
    return {"topic": topic, "description": description, "category": category,
            "prerequisites": prerequisites, "priority": priority,
            "estimated_hours": hours, "keywords": keywords}


TEMPLATES = {
 "Become an AI Engineer": [
  _t("Python Programming", "Python syntax, functions, OOP basics and problem solving.", "Programming Fundamentals", [], 1, 30, ["python", "programming"]),
  _t("Mathematics for Machine Learning", "Linear algebra, probability and statistics for ML.", "Artificial Intelligence", ["Python Programming"], 1, 25, ["mathematics", "statistics", "linear algebra"]),
  _t("Data Handling with Pandas and SQL", "Cleaning, exploring and querying data.", "Database Management", ["Python Programming"], 2, 20, ["pandas", "sql", "data science"]),
  _t("Machine Learning Fundamentals", "Regression, classification, evaluation and scikit-learn.", "Artificial Intelligence", ["Mathematics for Machine Learning", "Data Handling with Pandas and SQL"], 1, 40, ["machine learning", "ai"]),
  _t("Deep Learning", "Neural networks, CNNs and sequence models with PyTorch.", "Artificial Intelligence", ["Machine Learning Fundamentals"], 1, 40, ["deep learning", "neural"]),
  _t("Natural Language Processing", "Text processing, embeddings and transformers.", "Artificial Intelligence", ["Deep Learning"], 2, 30, ["nlp", "natural language"]),
  _t("Computer Vision", "Image classification, detection and OpenCV.", "Artificial Intelligence", ["Deep Learning"], 2, 30, ["computer vision", "opencv"]),
  _t("APIs and Backend for AI", "Serving models behind REST APIs.", "Web Development", ["Python Programming"], 2, 20, ["api", "backend", "fastapi"]),
  _t("MLOps and Deployment", "Docker, cloud deployment and model monitoring.", "Software Engineering", ["Machine Learning Fundamentals", "APIs and Backend for AI"], 2, 25, ["docker", "cloud", "devops"]),
  _t("AI Capstone Project", "End-to-end AI project with portfolio write-up.", "Artificial Intelligence", ["Deep Learning", "MLOps and Deployment"], 1, 35, ["ai", "project", "machine learning"]),
 ],
 "Become a Full-Stack Developer": [
  _t("HTML, CSS and JavaScript", "Web fundamentals and DOM programming.", "Web Development", [], 1, 30, ["html", "css", "javascript", "web"]),
  _t("Frontend with React", "Components, state and routing in React.", "Web Development", ["HTML, CSS and JavaScript"], 1, 35, ["react", "frontend", "web"]),
  _t("Backend APIs", "REST APIs, authentication and validation.", "Web Development", ["HTML, CSS and JavaScript"], 1, 30, ["backend", "api", "fastapi", "node"]),
  _t("Databases and SQL", "Schema design, SQL and ORMs.", "Database Management", ["Backend APIs"], 1, 25, ["sql", "database"]),
  _t("Data Structures for Developers", "Core structures used in real applications.", "Data Structures", [], 2, 25, ["data structures", "dsa"]),
  _t("Git and Software Engineering Practice", "Version control, testing and agile workflow.", "Software Engineering", [], 2, 15, ["git", "software engineering", "testing"]),
  _t("Cloud Deployment", "Deploying full stack apps to the cloud.", "Software Engineering", ["Backend APIs", "Frontend with React"], 2, 20, ["cloud", "docker", "deployment"]),
  _t("Full-Stack Portfolio Project", "Ship a complete product end to end.", "Web Development", ["Frontend with React", "Databases and SQL", "Cloud Deployment"], 1, 40, ["full stack", "project"]),
 ],
 "Become a Data Scientist": [
  _t("Python for Data", "Python, NumPy and Pandas essentials.", "Programming Fundamentals", [], 1, 25, ["python", "pandas", "data science"]),
  _t("Statistics and Probability", "Distributions, inference and hypothesis testing.", "Data Science", ["Python for Data"], 1, 30, ["statistics", "probability"]),
  _t("SQL and Databases", "Querying and modelling relational data.", "Database Management", [], 1, 20, ["sql", "database"]),
  _t("Data Visualization and Storytelling", "Charts, dashboards and communicating findings.", "Data Science", ["Python for Data"], 2, 20, ["visualization", "analytics", "data science"]),
  _t("Machine Learning", "Supervised learning and model evaluation.", "Artificial Intelligence", ["Statistics and Probability"], 1, 40, ["machine learning", "ai"]),
  _t("Experimentation and A/B Testing", "Designing and analysing experiments.", "Data Science", ["Statistics and Probability"], 2, 15, ["statistics", "analytics"]),
  _t("Big Data and Cloud Tools", "Working with larger datasets in the cloud.", "Cloud Computing", ["SQL and Databases"], 3, 20, ["cloud", "aws"]),
  _t("Data Science Capstone", "Portfolio project from question to insight.", "Data Science", ["Machine Learning", "Data Visualization and Storytelling"], 1, 35, ["data science", "project"]),
 ],
 "Become a Cybersecurity Engineer": [
  _t("Computer Networks", "OSI/TCP-IP, routing and protocols.", "Computer Networks", [], 1, 30, ["networks", "tcp", "osi"]),
  _t("Linux and Operating Systems", "Linux administration and OS internals.", "Operating Systems", [], 1, 30, ["linux", "operating systems"]),
  _t("Python for Security", "Scripting and automation for security tasks.", "Programming Fundamentals", [], 2, 20, ["python", "programming"]),
  _t("Cybersecurity Fundamentals", "Threats, cryptography and security controls.", "Cybersecurity", ["Computer Networks"], 1, 35, ["cybersecurity", "security", "cryptography"]),
  _t("Ethical Hacking Labs", "Recon, exploitation basics and reporting.", "Cybersecurity", ["Cybersecurity Fundamentals", "Linux and Operating Systems"], 1, 35, ["ethical hacking", "security"]),
  _t("Web Application Security", "OWASP risks and secure development.", "Web Development", ["Cybersecurity Fundamentals"], 2, 25, ["web", "security"]),
  _t("Cloud Security", "IAM and securing cloud workloads.", "Cloud Computing", ["Cybersecurity Fundamentals"], 2, 20, ["cloud", "aws", "security"]),
  _t("Security Capstone / CTF Portfolio", "CTF write-ups and a home-lab portfolio.", "Cybersecurity", ["Ethical Hacking Labs"], 1, 30, ["cybersecurity", "security"]),
 ],
 "Become a Software Engineer": [
  _t("Programming Fundamentals", "A first language deeply: Python or Java.", "Programming Fundamentals", [], 1, 30, ["python", "programming"]),
  _t("Object-Oriented Programming", "Classes, inheritance and design principles.", "Object-Oriented Programming", ["Programming Fundamentals"], 1, 25, ["oop", "object oriented"]),
  _t("Data Structures", "Arrays to graphs, with complexity analysis.", "Data Structures", ["Programming Fundamentals"], 1, 35, ["data structures", "dsa"]),
  _t("Algorithms", "Sorting, searching, recursion and dynamic programming.", "Algorithms", ["Data Structures"], 1, 35, ["algorithms", "dsa"]),
  _t("Databases and SQL", "Relational design and querying.", "Database Management", [], 2, 20, ["sql", "database"]),
  _t("Software Engineering Practice", "Git, testing, agile and design patterns.", "Software Engineering", ["Object-Oriented Programming"], 1, 25, ["software engineering", "git", "testing"]),
  _t("Web or Systems Specialisation", "APIs and backend, or operating systems depth.", "Web Development", ["Databases and SQL"], 2, 30, ["backend", "api", "web"]),
  _t("Portfolio Project", "A substantial, documented software project.", "Software Engineering", ["Software Engineering Practice"], 1, 40, ["project", "software engineering"]),
 ],
 "Improve programming skills": [
  _t("Programming Fundamentals", "Syntax, control flow and functions in Python.", "Programming Fundamentals", [], 1, 25, ["python", "programming"]),
  _t("Problem Solving Patterns", "Common patterns for coding problems.", "Algorithms", ["Programming Fundamentals"], 1, 25, ["algorithms", "problem solving"]),
  _t("Data Structures", "The structures behind everyday code.", "Data Structures", ["Programming Fundamentals"], 1, 30, ["data structures", "dsa"]),
  _t("Object-Oriented Programming", "Structuring larger programs with classes.", "Object-Oriented Programming", ["Programming Fundamentals"], 2, 20, ["oop", "object oriented"]),
  _t("Databases and SQL Basics", "Storing and querying application data.", "Database Management", [], 2, 15, ["sql", "database"]),
  _t("Building Small Projects", "Weekly mini-projects to consolidate skills.", "Software Engineering", ["Data Structures"], 1, 30, ["project", "programming"]),
  _t("Git and Code Quality", "Version control, testing and refactoring.", "Software Engineering", [], 2, 15, ["git", "testing"]),
  _t("Competitive Programming Practice", "Timed problem sets to build speed.", "Algorithms", ["Problem Solving Patterns"], 2, 25, ["competitive programming", "algorithms"]),
 ],
 "Prepare for technical interviews": [
  _t("Programming Language Fluency", "Interview-ready Python or Java.", "Programming Fundamentals", [], 1, 20, ["python", "programming"]),
  _t("Data Structures Deep Dive", "Arrays, hash maps, trees, graphs, heaps.", "Data Structures", ["Programming Language Fluency"], 1, 40, ["data structures", "dsa"]),
  _t("Algorithms and Complexity", "Big-O, sorting, searching, DP, greedy.", "Algorithms", ["Data Structures Deep Dive"], 1, 40, ["algorithms", "dsa"]),
  _t("Object-Oriented Design Basics", "Class design questions in interviews.", "Object-Oriented Programming", ["Programming Language Fluency"], 2, 15, ["oop", "object oriented"]),
  _t("Databases and SQL Questions", "Joins, indexing and schema questions.", "Database Management", [], 2, 15, ["sql", "database"]),
  _t("Operating Systems and Networks Basics", "Processes, threads, TCP/IP essentials.", "Operating Systems", [], 2, 20, ["operating systems", "networks"]),
  _t("Mock Interview Practice", "Timed mock interviews with feedback.", "Algorithms", ["Algorithms and Complexity"], 1, 25, ["interviews", "dsa"]),
  _t("Portfolio and Resume Projects", "Projects that evidence your skills.", "Software Engineering", [], 2, 25, ["project", "software engineering"]),
 ],
 "Explore research opportunities": [
  _t("Research Methods", "Questions, methodology and ethics.", "Research", [], 1, 20, ["research", "methodology"]),
  _t("Literature Review Skills", "Finding, reading and synthesising papers.", "Research", ["Research Methods"], 1, 20, ["research", "thesis"]),
  _t("Statistics for Research", "Design and analysis of studies.", "Data Science", [], 1, 25, ["statistics", "research"]),
  _t("Domain Foundations", "Core theory in your chosen research domain.", "Artificial Intelligence", [], 1, 35, ["ai", "machine learning", "research"]),
  _t("Academic Writing", "Structure, citation and clear argument.", "Research", ["Literature Review Skills"], 2, 20, ["thesis", "academic writing", "publications"]),
  _t("Tools for Researchers", "Reference managers, LaTeX and reproducibility.", "Software Engineering", [], 2, 15, ["git", "research"]),
  _t("Research Proposal", "A complete, defensible proposal draft.", "Research", ["Research Methods", "Domain Foundations"], 1, 30, ["research", "thesis"]),
  _t("Mentorship and Publication Plan", "Working with a mentor toward submission.", "Research", ["Research Proposal"], 1, 20, ["research", "publications", "mentorship"]),
 ],
}

_SKILL_TO_CATEGORY = {
    "Programming Languages": "Programming Fundamentals",
    "Web Development": "Web Development",
    "Database Management": "Database Management",
    "Data Structures and Algorithms": "Data Structures",
    "Artificial Intelligence": "Artificial Intelligence",
    "Machine Learning": "Artificial Intelligence",
    "Computer Networks": "Computer Networks",
    "Cybersecurity": "Cybersecurity",
}


def _proficient(profile: dict, milestone: dict) -> str | None:
    for cat in profile.get("categories") or []:
        if cat["category"] == milestone["category"] and cat["percent"] >= 70:
            return (f"Already demonstrated proficiency in {cat['category']} "
                    f"({cat['percent']:.0f}% in your skill assessment)")
    for skill, level in (profile.get("technical_skills") or {}).items():
        if level == "Advanced" and _SKILL_TO_CATEGORY.get(skill) == milestone["category"]:
            return f"Already demonstrated proficiency in {skill} (Advanced in onboarding)"
    return None


def personalize(profile: dict, goal: str) -> list[dict]:
    template = [dict(m) for m in TEMPLATES[goal]]
    covered_text = " ".join(m["topic"] + " " + m["category"] + " "
                            + " ".join(m["keywords"]) for m in template)
    remediation = []
    for category in profile.get("weak_areas") or []:
        keywords = CATEGORY_KEYWORDS.get(category, [category])
        if keyword_hits(keywords, covered_text) and any(
                m["category"] == category for m in template):
            for m in template:
                if m["category"] == category:
                    m["priority"] = 1
                    m["description"] += f" Extra focus: this targets your weak area ({category})."
        else:
            remediation.append(_t(
                f"Remediation: {category}",
                f"Focused practice to strengthen {category}, identified as a weak area in your assessment.",
                category, [], 1, 15, keywords[:4]))
    # Remediation goes early, after the first (foundational) milestone.
    milestones = template[:1] + remediation + template[1:]
    for m in milestones:
        reason = None if m["topic"].startswith("Remediation:") else _proficient(profile, m)
        m["status"] = "SKIPPED" if reason else "PENDING"
        m["skip_reason"] = reason
    return milestones


def _resource_links(db: Session, milestone: dict) -> list[str]:
    rows = db.scalars(select(CatalogResource).where(
        CatalogResource.is_active.is_(True))).all()
    scored = []
    for row in rows:
        text = f"{row.title} {row.subject} {row.topics_json}"
        hits = keyword_hits(milestone["keywords"], text)
        if hits:
            scored.append((-hits, row.title, row.id))
    scored.sort()
    return [rid for _, _, rid in scored[:2]]


def generate_path(db: Session, user: User, profile: dict, goal: str) -> LearningPath:
    weekly = float(profile.get("weekly_hours") or 6) or 6.0
    milestones = personalize(profile, goal)
    for path in db.scalars(select(LearningPath).where(
            LearningPath.user_id == user.id, LearningPath.status == "ACTIVE")):
        path.status = "ARCHIVED"
    version = (db.scalar(select(func.max(LearningPath.version)).where(
        LearningPath.user_id == user.id)) or 0) + 1
    total = sum(m["estimated_hours"] for m in milestones)
    remaining = sum(m["estimated_hours"] for m in milestones
                    if m["status"] in ("PENDING", "IN_PROGRESS"))
    path = LearningPath(user_id=user.id, goal=goal, version=version,
                        status="ACTIVE", weekly_hours=weekly,
                        estimated_weeks=math.ceil(remaining / weekly) if remaining else 0,
                        total_hours=total,
                        profile_version=profile.get("version", 1))
    db.add(path)
    db.flush()
    for index, m in enumerate(milestones):
        db.add(LearningMilestone(
            path_id=path.id, sort_order=index, topic=m["topic"],
            description=m["description"], category=m["category"],
            prerequisites_json=json.dumps(m["prerequisites"]),
            priority=m["priority"], estimated_hours=m["estimated_hours"],
            status=m["status"],
            resource_ids_json=json.dumps(_resource_links(db, m)),
            skip_reason=m["skip_reason"]))
    db.flush()
    db.refresh(path)
    return path


def active_path(db: Session, user: User) -> LearningPath | None:
    return db.scalar(select(LearningPath).where(
        LearningPath.user_id == user.id, LearningPath.status == "ACTIVE")
        .order_by(LearningPath.version.desc()))


def serialize_path(db: Session, path: LearningPath) -> dict:
    milestones = sorted(path.milestones, key=lambda m: m.sort_order)
    resource_titles = {}
    all_ids = [rid for m in milestones
               for rid in json.loads(m.resource_ids_json or "[]")]
    if all_ids:
        for row in db.scalars(select(CatalogResource).where(
                CatalogResource.id.in_(all_ids))):
            resource_titles[row.id] = row.title
    out_milestones = []
    for m in milestones:
        out_milestones.append({
            "id": m.id, "sort_order": m.sort_order, "topic": m.topic,
            "description": m.description, "category": m.category,
            "prerequisites": json.loads(m.prerequisites_json or "[]"),
            "priority": m.priority, "estimated_hours": m.estimated_hours,
            "status": m.status, "skip_reason": m.skip_reason,
            "resources": [{"id": rid, "title": resource_titles[rid]}
                          for rid in json.loads(m.resource_ids_json or "[]")
                          if rid in resource_titles],
        })
    completed = sum(1 for m in milestones if m.status == "COMPLETED")
    done = sum(1 for m in milestones if m.status in ("COMPLETED", "SKIPPED"))
    remaining = sum(m.estimated_hours for m in milestones
                    if m.status in ("PENDING", "IN_PROGRESS"))
    weekly = path.weekly_hours or 6.0
    next_topic = next((m for m in out_milestones
                       if m["status"] in ("PENDING", "IN_PROGRESS")), None)
    return {
        "id": path.id, "goal": path.goal, "version": path.version,
        "weekly_hours": path.weekly_hours,
        "estimated_weeks": math.ceil(remaining / weekly) if remaining else 0,
        "total_hours": path.total_hours, "remaining_hours": remaining,
        "progress_percent": round(100 * done / len(milestones)) if milestones else 0,
        "milestones": out_milestones, "next_topic": next_topic,
        "completed_count": completed, "total_count": len(milestones),
    }


def path_markdown(db: Session, path: LearningPath) -> str:
    data = serialize_path(db, path)
    lines = [f"# Learning Path: {data['goal']}", "",
             f"- Version: {data['version']}",
             f"- Weekly study hours: {data['weekly_hours']}",
             f"- Estimated duration: {data['estimated_weeks']} weeks "
             f"({data['remaining_hours']:.0f} hours remaining of "
             f"{data['total_hours']:.0f} total)",
             f"- Progress: {data['progress_percent']}% "
             f"({data['completed_count']} completed of {data['total_count']})",
             "", "## Milestones", ""]
    for m in data["milestones"]:
        lines.append(f"### {m['sort_order'] + 1}. {m['topic']} [{m['status']}]")
        lines.append(m["description"])
        lines.append(f"- Category: {m['category']} · Priority: {m['priority']} "
                     f"· Estimated hours: {m['estimated_hours']:.0f}")
        if m["prerequisites"]:
            lines.append(f"- Prerequisites: {', '.join(m['prerequisites'])}")
        if m["skip_reason"]:
            lines.append(f"- Skipped: {m['skip_reason']}")
        for resource in m["resources"]:
            lines.append(f"- Resource: {resource['title']}")
        lines.append("")
    lines.append("Generated by SkillBridge AI Phase 04. Sample catalog "
                 "resources are labelled as such in the app.")
    return "\n".join(lines) + "\n"
