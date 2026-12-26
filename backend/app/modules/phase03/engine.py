"""Phase 03 adaptive assessment engine (modular, independently testable).

Separation of concerns:
- question management / seeding .... seed_bank() in this module + question_bank.py
- ability estimation ............... estimate_theta() (EAP, 2PL, normal prior)
- adaptive selection ............... select_next() (max Fisher information
                                     subject to category-coverage rules)
- answer evaluation ................ evaluate() in router via stored key
- result generation ................ build_results()
- profile update ................... router mirrors results onto dashboard data

Model: two-parameter logistic (2PL). P(correct|theta) = 1/(1+exp(-a(theta-b))).
Guessing (3PL c) is intentionally not modelled yet; parameters are
PROVISIONAL, assigned by difficulty band at seed time. Estimates are
labelled provisional in the UI and must not be presented as calibrated
measurement. See docs/ADAPTIVE_ASSESSMENT_MODEL.md for formulas, thresholds
and the calibration strategy.

Reuses the audited Phase-3-blueprint IRT primitives
(app.modules.ai.adaptive_learning.irt: probability_correct,
fisher_information) rather than duplicating them; extends EAP with a
non-zero prior mean derived from onboarding technical background.
"""
import hashlib
import json
import math
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models_phase03 import SkillQuestion
from app.modules.ai.adaptive_learning.irt import fisher_information, probability_correct
from app.modules.phase03.question_bank import CATEGORIES, QUESTIONS

MIN_ITEMS = 15
MAX_ITEMS = 20
SE_TARGET = 0.38          # stop after MIN_ITEMS once posterior SD <= this
COVERAGE_WINDOW = 12      # every category appears at least once by item 12
MAX_PER_CATEGORY = 3      # no category dominates a 20-item attempt
PRIOR_SD = 1.0

# Provisional parameter assignment by difficulty band (documented).
_B_BANDS = {"EASY": (-1.9, -1.35, -0.85), "MEDIUM": (-0.35, 0.0, 0.35),
            "HARD": (0.85, 1.35, 1.9)}
_A_CYCLE = (1.15, 1.35, 1.55, 1.25, 1.45, 1.05)

LEVELS = ("Beginner", "Elementary", "Intermediate", "Advanced")


def provisional_params(difficulty: str, index_in_band: int, global_index: int) -> tuple[float, float]:
    b = _B_BANDS[difficulty][index_in_band % 3]
    a = _A_CYCLE[global_index % len(_A_CYCLE)]
    return a, b


def _slug(category: str, prompt: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", category.lower()).strip("-")
    digest = hashlib.sha1(prompt.encode()).hexdigest()[:10]
    return f"{base}-{digest}"


def seed_bank(db: Session) -> int:
    """Idempotent: inserts missing questions by slug, returns bank size."""
    existing = {q.slug for q in db.scalars(select(SkillQuestion)).all()}
    band_counter: dict[tuple[str, str], int] = {}
    added = 0
    for i, (category, difficulty, prompt, options, correct, explanation) in enumerate(QUESTIONS):
        key = (category, difficulty)
        band_idx = band_counter.get(key, 0)
        band_counter[key] = band_idx + 1
        slug = _slug(category, prompt)
        if slug in existing:
            continue
        a, b = provisional_params(difficulty, band_idx, i)
        db.add(SkillQuestion(
            slug=slug, category=category, difficulty=difficulty, prompt=prompt,
            options_json=json.dumps(list(options)), correct_option_index=correct,
            explanation=explanation, irt_a=a, irt_b=b, is_active=True))
        added += 1
    if added:
        db.commit()
    return len(existing) + added


def prior_from_technical(skills: dict | None) -> float:
    """Bounded onboarding prior: mean self-rated level mapped to theta.

    None/Beginner/Intermediate/Advanced -> 0/1/2/3, centred at 1.0 and
    scaled by 0.45, clamped to [-0.8, 0.9]. No onboarding data -> 0.0.
    Self-report only shifts the starting point; answers quickly dominate.
    """
    if not skills:
        return 0.0
    scale = {"none": 0, "beginner": 1, "intermediate": 2, "advanced": 3}
    values = [scale[str(v).strip().lower()] for v in skills.values()
              if str(v).strip().lower() in scale]
    if not values:
        return 0.0
    theta = (sum(values) / len(values) - 1.0) * 0.45
    return round(max(-0.8, min(0.9, theta)), 4)


def estimate_theta(responses: list[tuple[bool, float, float]],
                   prior_mean: float = 0.0) -> tuple[float, float]:
    """EAP theta + posterior SD (standard error) on a -4..4 grid (0.05).

    responses: [(is_correct, b, a)]. Prior N(prior_mean, PRIOR_SD^2).
    """
    grid = [x / 20 for x in range(-80, 81)]
    log_post = []
    for theta in grid:
        lp = -0.5 * ((theta - prior_mean) / PRIOR_SD) ** 2
        for correct, b, a in responses:
            p = min(max(probability_correct(theta, b, a), 1e-9), 1 - 1e-9)
            lp += math.log(p) if correct else math.log(1 - p)
        log_post.append(lp)
    peak = max(log_post)
    weights = [math.exp(lp - peak) for lp in log_post]
    total = sum(weights) or 1.0
    mean = sum(t * w for t, w in zip(grid, weights)) / total
    var = sum(w * (t - mean) ** 2 for t, w in zip(grid, weights)) / total
    return round(mean, 4), round(math.sqrt(max(var, 0.0)), 4)


def select_next(theta: float, candidates: list[SkillQuestion],
                answered_categories: list[str]) -> SkillQuestion | None:
    """Maximum Fisher information at theta, subject to coverage rules:

    1. While any category is uncovered and fewer than COVERAGE_WINDOW items
       have been answered, only uncovered categories are eligible (so all
       10 categories appear within the first 10-12 items).
    2. Afterwards categories already at MAX_PER_CATEGORY are excluded, and
       only categories within one of the minimum count stay eligible
       (balanced coverage, no domination).
    Deterministic tie-break by slug; no random selection.
    """
    if not candidates:
        return None
    counts = {c: answered_categories.count(c) for c in CATEGORIES}
    uncovered = [c for c in CATEGORIES if counts[c] == 0]
    if uncovered and len(answered_categories) < COVERAGE_WINDOW:
        eligible = [q for q in candidates if q.category in uncovered]
    else:
        min_count = min(counts.values()) if counts else 0
        eligible = [q for q in candidates
                    if counts.get(q.category, 0) < MAX_PER_CATEGORY
                    and counts.get(q.category, 0) <= min_count + 1]
    if not eligible:
        eligible = candidates
    return max(sorted(eligible, key=lambda q: q.slug),
               key=lambda q: fisher_information(theta, q.irt_b, q.irt_a))


def should_stop(answered: int, standard_error: float) -> bool:
    if answered >= MAX_ITEMS:
        return True
    return answered >= MIN_ITEMS and standard_error <= SE_TARGET


def skill_level(theta: float) -> str:
    """Documented theta thresholds (provisional)."""
    if theta < -1.0:
        return "Beginner"
    if theta < -0.2:
        return "Elementary"
    if theta <= 0.8:
        return "Intermediate"
    return "Advanced"


def classify_category(percent: float) -> str:
    """Strong >= 70%, Weak < 40%, otherwise Intermediate (documented)."""
    if percent >= 70:
        return "STRONG"
    if percent < 40:
        return "WEAK"
    return "INTERMEDIATE"


def build_results(responses: list[dict]) -> dict:
    """responses: [{category, is_correct, b, a}] -> result aggregates."""
    total = len(responses)
    correct = sum(1 for r in responses if r["is_correct"])
    by_category: dict[str, list[dict]] = {}
    for r in responses:
        by_category.setdefault(r["category"], []).append(r)
    categories = []
    for category in CATEGORIES:
        rows = by_category.get(category, [])
        if not rows:
            continue
        c = sum(1 for r in rows if r["is_correct"])
        percent = round(100.0 * c / len(rows), 1)
        cat_theta, _ = estimate_theta(
            [(r["is_correct"], r["b"], r["a"]) for r in rows])
        categories.append({
            "category": category, "asked": len(rows), "correct": c,
            "percent": percent, "category_theta": cat_theta,
            "classification": classify_category(percent),
            "low_n": len(rows) < 3,
        })
    return {
        "total": total, "correct": correct, "incorrect": total - correct,
        "score_percent": round(100.0 * correct / total, 1) if total else 0.0,
        "categories": categories,
        "strong": [c["category"] for c in categories if c["classification"] == "STRONG"],
        "intermediate": [c["category"] for c in categories if c["classification"] == "INTERMEDIATE"],
        "weak": [c["category"] for c in categories if c["classification"] == "WEAK"],
    }
