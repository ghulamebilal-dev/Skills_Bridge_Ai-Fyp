# Phase Reports PH-0..PH-9 (Blueprint v2, single-run build per user order)
User ordered all phases to a final ZIP in one go, overriding wait-for-approval
between phases (R-17 reports still produced).
- PH-0 Foundation: existing tested monolith retained; design tokens/components,
  Docker Compose db/redis/backend/frontend. NOTE ASSUMPTION versions (see audit).
- PH-1 Public/auth/roles: landing, /join 3 cards, /signup/[role], login+2FA
  (privileged), verify/reset, /crisis, admin 403 (R-03).
- PH-2 Onboarding/profiles/verification: student/expert/psychologist onboarding
  routes, guardian consent request/confirm (R-16), verification queue.
- PH-3 Adaptive assessment AI-01: IRT 2PL max-info, score/level/mastery, seed
  items labelled seed/demo (72; pilot needs 150 reviewed).
- PH-4 Recommendations/path/prediction/orchestrator AI-02/03/04/07: hybrid
  hard-filter recommender match%+because, DAG path, Ridge NOT_TRAINED honesty.
- PH-5 RAG/research AI-06: BM25+dense+RRF cited-or-refuse, EN/UR, retrieval-only
  fallback; real LLM provider adapter (env key) for grounded answers.
- PH-6 Wellbeing AI-05/09: consent, PHQ-9/GAD-7 deterministic, crisis before
  storage, non-diagnostic copy, calm_mode boolean only, psychologist booking.
- PH-7 Gamification AI-08: XP exactly-once + daily cap 100, levels, quests,
  opt-in leaderboard hidden in calm mode.
- PH-8 Classroom/events/payments/certificates: events+registration+attendance+
  certificate codes/verify, real Stripe (test default, live gated) +
  Easypaisa/JazzCash adapters (not live-tested), WebRTC/LiveKit env adapters.
- PH-9 Hardening/release: tests below, secret scan, gap audit, setup guide.
