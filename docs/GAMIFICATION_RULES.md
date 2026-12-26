# Gamification Rules — SkillBridge AI Phase 05

All XP, badges, challenges, streaks, levels and leaderboard positions are
computed server-side from verified learning activity. The frontend can
never grant XP: there is no XP-grant endpoint (POST attempts return 404,
tested), and every award carries a unique idempotency key in the
append-only `xp_events` ledger. Total XP is the ledger sum; the cached
account total is reconciled against it on every access. XP is never
removed.

## XP values (admin-configurable, defaults)

| Event | XP | Notes |
|---|---:|---|
| Daily learning goal | 20 | Once per local day; preference daily minutes if set, else 30 study minutes or 1 meaningful activity |
| Adaptive assessment complete | 30 | Once per attempt, max 3 assessment XP awards per local day (anti-farming) |
| Assessment score ≥ 80% | +40 | Additional bonus (Phase 03 total 70) |
| Learning-path milestone complete | 50 | Once ever per milestone id; toggling cannot re-farm |
| Course complete | 100 | Existing enrolment/lesson completion flow |
| Lesson complete | 20 | Existing flow |
| 7-day streak | 75 | Once per streak run reaching 7 days |
| Weekly challenge complete | 100 | Per challenge definition reward |
| Onboarding complete | 25 | Once |
| Preferences complete | 15 | Once |

Legacy actions keep their values (assessment submit 30 + pass bonus 20,
course enrol 10, booking 25, trial 15, goal 40, mentorship 25). Admins
can change any value (0–1000) for future events only; changes are
audit-logged. Admins cannot grant arbitrary XP to a student.

## Levels (admin-configurable thresholds)

| Level | Title | Cumulative XP |
|---:|---|---:|
| 1 | Beginner Explorer | 0 |
| 2 | Curious Learner | 100 |
| 3 | Skill Builder | 250 |
| 4 | Knowledge Seeker | 400 |
| 5 | Rising Expert | 500 |
| 6 | Advanced Learner | 1,000 |
| 7 | Master Achiever | 1,750 |

Level-up is recorded and notified once per level; rewards unlock at
Level 3 (profile frame), Level 5 (title + frame) and Level 7
(certificate). Threshold edits must stay strictly increasing and never
remove XP.

## Badges

Seeded across Learning, Assessment, Consistency and Achievement
categories: First Step, Consistent Learner, Course Completer (3 courses),
Knowledge Explorer, Perfect Score, Assessment Champion (10 assessments),
Quick Thinker (≥80% within 10 minutes server time), Skill Master
(≥90% on 3 assessments), 3/7/30-Day Streak, Dedicated Learner (30 active
days), First Course Completed, Learning Path Completed, Weekly Challenge
Winner, plus legacy badges. Community Contributor is inactive until a
real community feature exists. Badges auto-evaluate after relevant
events, award once, and locked badges show condition progress. Admins
manage definitions with validated condition types only.

## Challenges

5 daily + 7 weekly templates from the brief (learning activities,
assessment questions, study minutes, weak-skill review, milestones,
sessions, XP earned, assessments, weak-subject improvement) are
auto-instantiated per period in the student's timezone; admins can also
create one-off challenges with start/end dates. Progress is computed
from actual activity records in the window — never client-reported.
Completion awards XP idempotently; expired incomplete challenges close
with no reward.

## Streaks, timezone, freezes

- A learning day counts only for meaningful activity: lesson, milestone,
  assessment or course completion, or a valid study session (≥10 minutes
  with heartbeats). **Logging in never counts.**
- Days are counted in the student's timezone (default `Asia/Karachi`,
  editable in gamification settings).
- History is backfilled from existing activity/ledger/attempt records so
  returning students are not zeroed.
- Freeze rule: earn 1 streak freeze per 7-day streak multiple, bank max
  2; a freeze auto-covers a single missed day (no chaining) and is shown
  in the UI. A break pauses the streak; XP and badges are never removed.
- Study sessions use server timestamps only (client duration ignored):
  duration = min(elapsed, heartbeat span + 2 min grace), capped at 4 h.

## Leaderboard privacy

- **Opt-in, default off.** Students choose visibility, display name
  (full name / first name + initial / custom alias) and avatar sharing.
- Windows: global, weekly, monthly, subject (XP category tag), peers
  (same academic level, fallback same goal — labelled Peers, no fake
  friends system). Weekly/monthly reset by window computation; rank
  change is versus the previous window.
- Only public fields are exposed (display name, level, XP, badge count,
  equipped frame/title, avatar if opted in). Academic/personal data is
  never shown. Your own rank is always visible privately to you.

## Rewards

Digital certificates (Markdown download with verification ID + hash for
level/path/course achievements), profile frames and recognition titles
(equip one of each, shown on dashboard/leaderboard). Earned only through
genuine conditions; no financial rewards or payments in this phase.

## Notifications

Per-category preferences (XP, level, badge, challenge, streak,
leaderboard) with dedupe keys. XP notifications fire immediately at
≥50 XP by default (preference: immediate / threshold / off); challenge
availability is one deduped summary per period; leaderboard alerts only
for top-10 entry. No duplicate notifications.
