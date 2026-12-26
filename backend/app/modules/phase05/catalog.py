"""Phase 05 seeded defaults (idempotent ``ensure_catalog``).

Called lazily before gamification reads/awards and from seed.py. Existing
rows are never overwritten (admin edits survive); only missing rows are
created and NULL definition fields on legacy badge/challenge rows filled.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models_phase05 import GamificationLevel, RewardDefinition, XpConfig
from app.db.models_phase2 import Badge, Challenge

# key -> (points, label). Legacy keys keep their Phase 2 values exactly so
# existing behaviour/tests are unchanged; new Phase 05 keys per brief.
# Phase 03 assessment: assessment_complete 30, plus an additional
# assessment_high_score 40 when score >= 80 (70 total). The legacy
# learning-router assessment keeps assessment_submit 30 + pass bonus 20.
XP_DEFAULTS = {
    "daily_goal": (20, "Daily goal completed"),
    "assessment_complete": (30, "Assessment completed"),
    "assessment_high_score": (40, "Assessment score 80% or higher (bonus)"),
    "milestone_complete": (50, "Learning-path milestone completed"),
    "course_complete": (100, "Course completed"),
    "streak_7": (75, "7-day streak reached"),
    "weekly_challenge": (100, "Weekly challenge completed (default reward)"),
    "lesson_complete": (20, "Lesson completed"),
    "onboarding_complete": (25, "Onboarding completed"),
    "preferences_complete": (15, "Learning preferences completed"),
    # Phase 06 LMS (once per module/assignment/quiz via idempotency keys).
    "module_complete": (25, "Module completed"),
    "assignment_evaluated": (30, "Assignment evaluated"),
    "quiz_pass": (40, "Quiz passed"),
    # Legacy Phase 2 actions (values unchanged).
    "course_enroll": (10, "Course enrolment"),
    "assessment_submit": (30, "Assessment submitted (legacy)"),
    "assessment_pass_bonus": (20, "Assessment 80%+ bonus (legacy)"),
    "booking_complete": (25, "Booked session completed"),
    "trial_complete": (15, "Trial session completed"),
    "goal_complete": (40, "Learning goal completed"),
    "mentorship_session": (25, "Mentorship session completed"),
}

LEVEL_DEFAULTS = [
    (1, "Beginner Explorer", 0, "Start earning XP from lessons, assessments and milestones.", "compass"),
    (2, "Curious Learner", 100, "You are building momentum. Daily goals and streaks now matter.", "sparkles"),
    (3, "Skill Builder", 250, "Unlocks the Skill Builder profile frame.", "hammer"),
    (4, "Knowledge Seeker", 400, "Challenges and weak-area review give the fastest progress now.", "book-open"),
    (5, "Rising Expert", 500, "Unlocks the Rising Expert title and profile frame.", "trending-up"),
    (6, "Advanced Learner", 1000, "Near the top: keep streaks and weekly challenges going.", "graduation-cap"),
    (7, "Master Achiever", 1750, "Unlocks the Master Achiever certificate.", "crown"),
]

# code, name, description, icon, category, condition_type, threshold, active
BADGE_DEFAULTS = [
    ("first_step", "First Step", "Complete your first meaningful learning activity.", "footprints", "getting_started", "first_activity", 1, True),
    ("consistent_learner", "Consistent Learner", "Learn on 7 different days.", "calendar-check", "streaks", "active_days", 7, True),
    ("dedicated_learner", "Dedicated Learner", "Learn on 30 different days.", "calendar-heart", "streaks", "active_days", 30, True),
    ("streak_3", "3-Day Streak", "Learn on 3 consecutive days.", "flame", "streaks", "streak_days", 3, True),
    ("streak_7", "7-Day Streak", "Learn on 7 consecutive days.", "flame", "streaks", "streak_days", 7, True),
    ("streak_30", "30-Day Streak", "Learn on 30 consecutive days.", "flame", "streaks", "streak_days", 30, True),
    ("first_course_completed", "First Course Completed", "Complete your first course.", "graduation-cap", "courses", "course_complete", 1, True),
    ("course_completer", "Course Completer", "Complete 3 courses.", "library", "courses", "course_complete", 3, True),
    ("learning_path_completed", "Learning Path Completed", "Complete every milestone in a learning path.", "route", "courses", "path_completed", 1, True),
    ("knowledge_explorer", "Knowledge Explorer", "Earn XP in 3 different subject categories.", "compass", "exploration", "categories_explored", 3, True),
    ("perfect_score", "Perfect Score", "Score 100% on an assessment.", "target", "assessments", "perfect_assessments", 1, True),
    ("assessment_champion", "Assessment Champion", "Complete 10 assessments.", "trophy", "assessments", "assessments_completed", 10, True),
    # Quick Thinker: score >=80% on a Phase 03 assessment finished within
    # 10 minutes of starting (server timestamps).
    ("quick_thinker", "Quick Thinker", "Score 80%+ on an assessment within 10 minutes.", "zap", "assessments", "quick_high_assessment", 1, True),
    # Skill Master: score >=90% on 3 assessments (documented choice over
    # theta bands, which are provisional/un-calibrated).
    ("skill_master", "Skill Master", "Score 90%+ on 3 assessments.", "gem", "assessments", "high_assessments_90", 3, True),
    ("weekly_challenge_winner", "Weekly Challenge Winner", "Complete a weekly challenge.", "medal", "challenges", "weekly_challenges_completed", 1, True),
    # No community feature exists yet: seeded inactive so it can never be
    # awarded until a real community action exists to measure.
    ("community_contributor", "Community Contributor", "Contribute to the community (coming soon).", "users", "community", "community_contributions", 1, False),
    # Legacy Phase 2 badges (codes kept; definitions filled in).
    ("first_lesson", "First Steps", "Complete your first lesson.", "footprints", "courses", "lesson_complete", 1, True),
    ("course_finisher", "Course Finisher", "Complete every lesson in a course.", "graduation-cap", "courses", "course_complete", 1, True),
    ("assessment_ace", "Assessment Ace", "Score 80% or more on an assessment.", "target", "assessments", "high_assessment_80", 1, True),
    ("xp_500", "500 XP Club", "Earn 500 total XP.", "star", "milestones", "total_xp", 500, True),
    ("goal_setter", "Goal Setter", "Create your first learning goal.", "flag", "getting_started", "goals_created", 1, True),
    ("researcher", "Research Explorer", "Start a research mentorship.", "microscope", "exploration", "research_started", 1, True),
]

# code, title, description, period, metric, target, reward_xp, difficulty
CHALLENGE_DEFAULTS = [
    ("daily_activities_3", "Daily Learner", "Complete 3 learning activities today.", "DAILY", "learning_activities", 3, 30, "EASY"),
    ("daily_study_30", "Focus Session", "Study for 30 minutes today.", "DAILY", "study_minutes", 30, 30, "EASY"),
    ("daily_questions_10", "Question Sprint", "Answer 10 assessment questions today.", "DAILY", "assessment_questions", 10, 30, "EASY"),
    ("daily_milestone_1", "Milestone Maker", "Complete 1 learning-path milestone today.", "DAILY", "milestones", 1, 40, "MEDIUM"),
    ("daily_weak_review", "Weak-Area Review", "Review a weak area today (remediation milestone or an assessment covering a weak category).", "DAILY", "weak_review", 1, 40, "MEDIUM"),
    ("weekly_activities_15", "Weekly Momentum", "Complete 15 learning activities this week.", "WEEKLY", "learning_activities", 15, 100, "MEDIUM"),
    ("weekly_assessments_3", "Assessment Week", "Complete 3 assessments this week.", "WEEKLY", "assessments", 3, 100, "MEDIUM"),
    ("weekly_study_180", "Deep Study Week", "Study for 180 minutes this week.", "WEEKLY", "study_minutes", 180, 100, "MEDIUM"),
    ("weekly_milestones_5", "Path Pusher", "Complete 5 milestones this week.", "WEEKLY", "milestones", 5, 120, "HARD"),
    ("weekly_xp_300", "XP Hunter", "Earn 300 XP this week.", "WEEKLY", "xp_earned", 300, 100, "MEDIUM"),
    ("weekly_sessions_5", "Session Regular", "Finish 5 valid study sessions this week.", "WEEKLY", "sessions", 5, 80, "EASY"),
    ("weekly_weak_improvement", "Comeback Kid", "Improve your score in a previously weak category this week.", "WEEKLY", "weak_improvement", 1, 100, "HARD"),
]

# code, name, description, kind, unlock_type, unlock_value, icon
REWARD_DEFAULTS = [
    ("level3_frame", "Skill Builder Frame", "Profile frame unlocked at Level 3.", "FRAME", "level", "3", "frame"),
    ("level5_title", "Rising Expert", "Title unlocked at Level 5.", "TITLE", "level", "5", "badge-check"),
    ("level5_frame", "Rising Expert Frame", "Profile frame unlocked at Level 5.", "FRAME", "level", "5", "frame"),
    ("level7_certificate", "Master Achiever Certificate", "Certificate unlocked at Level 7.", "CERTIFICATE", "level", "7", "award"),
    ("path_certificate", "Learning Path Certificate", "Certificate for completing a learning path.", "CERTIFICATE", "path_completed", None, "route"),
    ("course_certificate", "Course Completion Certificate", "Certificate for completing a course.", "CERTIFICATE", "course_completed", None, "graduation-cap"),
    ("streak30_frame", "Flame Frame", "Profile frame for the 30-Day Streak badge.", "FRAME", "badge", "streak_30", "flame"),
]

METRICS = ("learning_activities", "assessment_questions", "study_minutes",
           "milestones", "sessions", "xp_earned", "assessments",
           "weak_review", "weak_improvement")


def ensure_catalog(db: Session) -> None:
    for key, (points, label) in XP_DEFAULTS.items():
        if not db.scalar(select(XpConfig).where(XpConfig.key == key)):
            db.add(XpConfig(key=key, points=points, label=label))
    for level, name, min_xp, benefits, icon in LEVEL_DEFAULTS:
        if not db.scalar(select(GamificationLevel).where(GamificationLevel.level == level)):
            db.add(GamificationLevel(level=level, name=name, min_xp=min_xp,
                                     benefits=benefits, icon=icon))
    for code, name, desc, icon, category, cond, threshold, active in BADGE_DEFAULTS:
        badge = db.scalar(select(Badge).where(Badge.code == code))
        if badge is None:
            db.add(Badge(code=code, name=name, description=desc, icon=icon,
                         category=category, condition_type=cond,
                         condition_threshold=threshold, is_active=active))
        elif badge.condition_type is None:  # legacy row: fill definition only
            badge.category, badge.condition_type = category, cond
            badge.condition_threshold, badge.is_active = threshold, active
    for code, title, desc, period, metric, target, reward, difficulty in CHALLENGE_DEFAULTS:
        if not db.scalar(select(Challenge).where(Challenge.code == code)):
            db.add(Challenge(code=code, title=title, description=desc,
                             action=metric, target_count=target, reward_xp=reward,
                             is_active=True, period_type=period, metric=metric,
                             difficulty=difficulty, is_template=True))
    # Legacy challenges: metric falls back to the xp action they count.
    for ch in db.scalars(select(Challenge).where(Challenge.metric.is_(None))).all():
        ch.metric = ch.action
    for code, name, desc, kind, unlock_type, unlock_value, icon in REWARD_DEFAULTS:
        if not db.scalar(select(RewardDefinition).where(RewardDefinition.code == code)):
            db.add(RewardDefinition(code=code, name=name, description=desc, kind=kind,
                                    unlock_type=unlock_type, unlock_value=unlock_value,
                                    icon=icon))
    db.flush()


def xp_points(db: Session, key: str, default: int = 0) -> int:
    """Configured points for an action; inactive/missing config falls back
    to the seeded default (or ``default`` for unknown keys)."""
    cfg = db.scalar(select(XpConfig).where(XpConfig.key == key))
    if cfg is not None:
        return cfg.points if cfg.is_active else 0
    return XP_DEFAULTS.get(key, (default, ""))[0]
