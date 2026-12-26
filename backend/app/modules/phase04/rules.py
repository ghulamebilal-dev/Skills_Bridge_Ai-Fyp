"""Rule-based scoring components (each 0..1) + eligibility helpers.

Budget caps (PKR): FREE = 0; LOW hourly<=2000 / course<=10000;
MEDIUM hourly<=4000 / course<=25000; PREMIUM = uncapped. Within cap = 1,
above cap decays, paid item on a FREE budget = 0. Hard exclude when
price > cap * phase04_budget_hard_exclude_multiplier (cap > 0 only, so a
FREE-budget student still sees paid items, ranked down with budget=0).
Mentors carry no price: budget component is a neutral 0.7.
"""
import math
import re

from app.core.config import get_settings

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday",
            "Saturday", "Sunday")

# Assessment category -> keywords that indicate an item teaches that area.
CATEGORY_KEYWORDS = {
    "Programming Fundamentals": ["programming", "python", "coding", "fundamentals", "variables", "loops"],
    "Object-Oriented Programming": ["object oriented", "oop", "classes", "inheritance", "java", "c++"],
    "Data Structures": ["data structures", "arrays", "linked list", "trees", "graphs", "hash", "stack", "queue", "dsa"],
    "Algorithms": ["algorithms", "sorting", "searching", "complexity", "dynamic programming", "recursion", "dsa"],
    "Database Management": ["database", "sql", "mysql", "postgresql", "normalization", "queries", "dbms"],
    "Web Development": ["web", "html", "css", "javascript", "react", "frontend", "backend", "full stack", "api"],
    "Computer Networks": ["networks", "networking", "tcp", "osi", "protocols", "routing"],
    "Operating Systems": ["operating systems", "os", "processes", "threads", "memory management", "linux", "scheduling"],
    "Artificial Intelligence": ["artificial intelligence", "ai", "machine learning", "deep learning", "neural", "nlp", "computer vision", "data science"],
    "Software Engineering": ["software engineering", "sdlc", "testing", "agile", "design patterns", "git", "devops"],
}

GOAL_KEYWORDS = {
    "Become an AI Engineer": ["artificial intelligence", "ai", "machine learning", "deep learning", "neural", "python", "data science", "nlp", "computer vision", "mlops"],
    "Become a Full-Stack Developer": ["web", "full stack", "javascript", "react", "frontend", "backend", "api", "database", "node"],
    "Become a Data Scientist": ["data science", "statistics", "python", "pandas", "machine learning", "sql", "visualization", "analytics"],
    "Become a Cybersecurity Engineer": ["cybersecurity", "security", "networks", "ethical hacking", "cryptography", "linux"],
    "Become a Software Engineer": ["software engineering", "programming", "data structures", "algorithms", "oop", "testing", "git"],
    "Improve programming skills": ["programming", "python", "coding", "algorithms", "data structures", "problem solving"],
    "Prepare for technical interviews": ["interviews", "data structures", "algorithms", "dsa", "problem solving", "coding"],
    "Explore research opportunities": ["research", "thesis", "publications", "methodology", "academic", "mentorship"],
}

BUDGET_CAPS = {  # budget -> (hourly cap, course cap); None = uncapped
    "FREE": (0, 0), "LOW": (2000, 10000), "MEDIUM": (4000, 25000),
    "PREMIUM": (None, None),
}


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9+# ]+", " ", (text or "").lower())


def keyword_hits(keywords, text: str) -> int:
    hay = f" {_norm(text)} "
    return sum(1 for kw in keywords if f" {_norm(kw).strip()} " in hay
               or _norm(kw).strip() in hay)


def budget_cap(profile: dict, item: dict):
    budget = profile.get("budget")
    if budget not in BUDGET_CAPS:
        return None
    hourly_cap, course_cap = BUDGET_CAPS[budget]
    return hourly_cap if item.get("price_kind") == "hourly" else course_cap


def hard_excluded_by_budget(profile: dict, item: dict) -> bool:
    price, cap = item.get("price"), budget_cap(profile, item)
    if price is None or not cap:
        return False
    multiplier = get_settings().phase04_budget_hard_exclude_multiplier
    return price > cap * multiplier


def budget_score(profile: dict, item: dict) -> float:
    price, cap = item.get("price"), budget_cap(profile, item)
    if price is None:
        return 0.7  # e.g. mentorship with no listed price: neutral
    if cap is None:
        return 1.0 if profile.get("budget") else 0.7
    if price <= cap:
        return 1.0
    if cap == 0:
        return 0.0  # paid item, FREE budget
    # Smooth decay above cap: at 2x cap ~0.37, at 3x cap ~0.14.
    return round(math.exp(-(price - cap) / cap), 4)


def mode_score(profile: dict, item: dict) -> float:
    want, have = profile.get("learning_mode"), item.get("mode")
    if not want or not have:
        return 0.5
    if want == have:
        return 1.0
    if "HYBRID" in (want, have):
        return 0.85
    return 0.2


def _minutes(hhmm):
    try:
        h, m = str(hhmm).split(":")[:2]
        return int(h) * 60 + int(m)
    except (ValueError, AttributeError):
        return None


def availability_score(profile: dict, item: dict) -> float:
    """Teachers/mentors: weekday + time overlap with student preferences.
    Courses/resources (no slots): mode match carries the component."""
    slots = item.get("availability") or []
    if not slots:
        return mode_score(profile, item)
    days = profile.get("available_days") or []
    if not days:
        slot_score = 0.5
    else:
        wanted = {WEEKDAYS.index(d) for d in days if d in WEEKDAYS}
        offered = {s["weekday"] for s in slots}
        overlap = len(wanted & offered)
        slot_score = overlap / len(wanted) if wanted else 0.5
        start, end = _minutes(profile.get("preferred_start")), _minutes(profile.get("preferred_end"))
        if start is not None and end is not None and end > start and overlap:
            best = 0.0
            for s in slots:
                if s["weekday"] not in wanted:
                    continue
                ss, ee = _minutes(s.get("start")), _minutes(s.get("end"))
                if ss is None or ee is None:
                    continue
                covered = max(0, min(end, ee) - max(start, ss))
                best = max(best, covered / (end - start))
            slot_score = 0.6 * slot_score + 0.4 * best
    return round(0.7 * slot_score + 0.3 * mode_score(profile, item), 4)


def skill_gap_score(profile: dict, item: dict) -> float:
    """Weak-category coverage (full weight) + intermediate (half weight).
    No assessment yet: neutral 0.25 so content/goal drive cold-start."""
    weak, inter = profile.get("weak_areas") or [], profile.get("intermediate_areas") or []
    if not weak and not inter:
        return 0.25
    text = item.get("text", "")
    score, total = 0.0, 0.0
    for category in weak:
        total += 1.0
        if keyword_hits(CATEGORY_KEYWORDS.get(category, [category]), text):
            score += 1.0
    for category in inter:
        total += 0.5
        if keyword_hits(CATEGORY_KEYWORDS.get(category, [category]), text):
            score += 0.5
    return round(0.1 + 0.9 * (score / total), 4) if total else 0.25


def goal_score(profile: dict, item: dict) -> float:
    goals = profile.get("goals") or []
    if not goals and not profile.get("custom_goal") and not profile.get("research_mode"):
        return 0.3
    text = item.get("text", "")
    best = 0.1
    for goal in goals:
        hits = keyword_hits(GOAL_KEYWORDS.get(goal, [goal]), text)
        best = max(best, min(1.0, 0.25 + 0.25 * hits) if hits else 0.1)
    if profile.get("custom_goal"):
        words = [w for w in _norm(profile["custom_goal"]).split() if len(w) > 3]
        if words:
            hits = keyword_hits(words, text)
            best = max(best, min(1.0, 0.25 + 0.25 * hits) if hits else best)
    if profile.get("research_mode"):
        domains = profile.get("research_domains") or []
        if item.get("kind") == "mentor":
            best = max(best, 0.8)
        if domains and keyword_hits(domains, text):
            best = max(best, 0.9)
    return round(best, 4)
