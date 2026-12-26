# Recommendation Evaluation — Phase 04 (SIMULATED)

> **These are simulated results on synthetic fixtures, not measured on real
> students.** No real-user evaluation was performed; the platform has no
> production interaction history yet. Do not quote these numbers as
> real-world recommendation quality.

## Method

`python -m app.modules.phase04.evaluation` ranks the 24-item SkillBridge
Sample Catalog for five constructed student-profile fixtures with
hand-labelled relevant items, using the same hybrid ranking code as the API
(content = hashing embeddings, labelled lexical-semantic approximation;
collaborative weight 0 because fixtures have no interaction signals — the
cold-start condition). Metrics: Precision@5, Precision@10, Recall@10,
NDCG@10, catalog coverage@10 (share of catalog appearing in any top-10),
intra-list diversity@10 (mean pairwise 1 − cosine of item texts).

Fixtures: AI goal with weak Data Structures; web/full-stack goal;
research-oriented; cold start (no onboarding/assessment/preferences);
free-budget data-science goal.

## Results (simulated fixture run, 2026-12-22)

| Fixture | P@5 | P@10 | Recall@10 | NDCG@10 | Diversity@10 |
|---|---|---|---|---|---|
| ai_goal_weak_data_structures | 0.80 | 0.70 | 1.00 | 0.942 | 0.864 |
| web_goal | 0.80 | 0.40 | 0.80 | 0.854 | 0.922 |
| research_oriented | 1.00 | 0.50 | 1.00 | 1.000 | 0.891 |
| cold_start | 0.20 | 0.30 | 0.75 | 0.631 | 0.888 |
| free_budget | 0.60 | 0.40 | 0.80 | 0.797 | 0.896 |
| **Average** | **0.68** | **0.46** | **0.87** | **0.845** | **0.892** |

Coverage@10: **0.875** (21 of 24 catalog items appear in some top-10).

Top-5 per fixture:

- ai_goal_weak_data_structures: ml-fundamentals-course, ai-math-resource,
  dsa-interview-resource, deep-learning-course, dsa-mastery-course
- web_goal: web-backend-course, web-frontend-course,
  fullstack-project-resource, mobile-flutter-course, sql-database-course
- research_oriented: nlp-course, research-methods-resource,
  ai-math-resource, ml-fundamentals-course, deep-learning-course
- cold_start: python-foundations-course, ml-fundamentals-course,
  python-oop-course, computer-vision-course, deep-learning-course
- free_budget: ai-math-resource, dsa-interview-resource,
  data-science-course, research-methods-resource, python-foundations-course

## Interpretation (honest)

- Personalized fixtures (AI/web/research) rank labelled-relevant items at the
  top, which mainly proves the content/skill-gap/goal components respond to
  the profile as designed — the labels were authored with the same domain
  knowledge, so this is a sanity check, not independent validation.
- Cold start is weak by construction (P@5 0.20): with no profile, ranking
  falls back to a generic beginner prior. The UI therefore pushes onboarding/
  assessment completion instead of pretending matches are personal.
- Free-budget ranking improved after adding the budget gate (paid items ×0.5
  for FREE budgets): P@5 0.20 → 0.60, NDCG@10 0.354 → 0.797 on this fixture.
- Collaborative filtering is **not** evaluated here (no real interaction
  data); it is unit-tested with constructed signals and density-scaled so it
  cannot dominate while data is sparse. Leave-one-out on demo interactions
  was not run because no demo interactions are seeded (by design — CF uses
  real signals only).

## What real evaluation requires

Production interaction logs (impressions, saves, enrolments, completions,
feedback) with time-based splits, plus relevance labels from actual student
outcomes. See the training-pipeline outline in
`RECOMMENDATION_ARCHITECTURE.md`.
