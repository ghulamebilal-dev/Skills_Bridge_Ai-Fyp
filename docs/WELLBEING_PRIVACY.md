# Wellbeing privacy & safety model

## Principles

1. **Consent first.** Screening requires explicit consent on every
   submission (recorded in `consent_records`). Sharing screening results
   with a psychologist is a separate, revocable consent scoped to that
   psychologist; the latest consent record wins.
2. **No diagnosis, no AI clinical decisions.** PHQ-9 and GAD-7 use the
   validated questionnaire wording and deterministic scoring. Results are
   presented as a score band with a non-diagnostic explanation encouraging
   discussion with a qualified professional.
3. **Deterministic safety guidance.** A positive PHQ-9 self-harm item
   (question 9 > 0) immediately returns safety guidance with crisis
   contacts (`CRISIS_CONTACTS` env; defaults: Rescue 1122, Edhi Foundation
   115, local emergency services / trusted person). This is a hard-coded
   rule, independent of any AI model. Verify/replace contacts with your
   institution's approved list before deployment.
4. **Strict separation.** Screening results and consultation notes live in
   dedicated tables (`screening_results`, `consultation_notes`) with no
   teacher-facing or admin-facing detail access:
   - Screening: the student; a psychologist **only** with current share
     consent (access is audit-logged).
   - Consultation notes: the authoring psychologist; the student only for
     notes the psychologist explicitly shared. Admins: **no access**.
   - Admin oversight is aggregate counts only (`/admin/phase2-overview`).
   - Teachers receive nothing — not scores, not risk categories, not even
     appointment existence.
   - Gamification receives at most the student's own calm-mode flag.
5. **Data minimization & retention.** Appointment reasons are written by
   the student and visible only to the chosen psychologist. Recommended
   retention (configure per institutional policy): screening results and
   notes retained while the account is active, deletable on student request
   via an admin-assisted, audit-logged process; consent records retained as
   proof of consent. Automated retention jobs are a deployment task.
6. **Rate limiting** applies to screening and appointment endpoints.

## Access matrix (enforced in `app/modules/wellbeing/router.py`, tested)

| Data | Student (own) | Chosen psychologist | Other psychologist | Teacher | Admin |
|---|---|---|---|---|---|
| Screening answers/scores | ✅ | Only with share consent | ❌ | ❌ | ❌ (count only) |
| Appointment + reason | ✅ | ✅ | ❌ | ❌ | ❌ (count only) |
| Consultation notes | Shared only | Author only | ❌ | ❌ | ❌ |
| Consent records | ✅ | ❌ | ❌ | ❌ | ❌ |
