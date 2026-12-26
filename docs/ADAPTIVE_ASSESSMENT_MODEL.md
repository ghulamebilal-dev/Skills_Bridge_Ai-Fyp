# Adaptive Skill Assessment — Model Documentation

**Provisional estimate disclaimer.** Item parameters are assigned by
difficulty band at seed time, not calibrated on real response data. Theta,
skill level and category scores are therefore *provisional estimates* for
guidance and placement, labelled as such in the UI. They must not be
presented as scientifically validated measurement until the calibration
strategy below has been run on collected response data.

## Model: two-parameter logistic (2PL) IRT

For ability theta and item with discrimination `a` and difficulty `b`:

    P(correct | theta) = 1 / (1 + exp(-a * (theta - b)))

Guessing (3PL `c`) is intentionally not modelled yet: with four options a
guessing floor exists in reality, and ignoring it slightly inflates low
estimates; this is one reason estimates are provisional. Fisher information
of an item at theta:

    I(theta) = a^2 * P(theta) * (1 - P(theta))

## Question bank and provisional parameters

90 authored Computer Science MCQs: 10 categories (Programming Fundamentals,
Object-Oriented Programming, Data Structures, Algorithms, Database
Management, Web Development, Computer Networks, Operating Systems,
Artificial Intelligence, Software Engineering) x 9 items
(3 Easy / 3 Medium / 3 Hard), each with 4 options, one correct answer and
an explanation (`backend/app/modules/phase03/question_bank.py`, seeded
idempotently by slug).

Provisional parameter assignment (`engine.provisional_params`):

| Difficulty | b values (spread within band) | a values |
|---|---|---|
| Easy   | -1.90, -1.35, -0.85 | cycle 1.05-1.55 |
| Medium | -0.35, 0.00, 0.35   | cycle 1.05-1.55 |
| Hard   | 0.85, 1.35, 1.90    | cycle 1.05-1.55 |

## Ability estimation (EAP)

After every answer, theta is re-estimated by expected-a-posteriori (EAP)
over a grid theta in [-4, 4] step 0.05, with a normal prior
N(prior_mean, 1). The reported standard error is the posterior standard
deviation. Prior mean comes from onboarding technical background:
self-rated levels None/Beginner/Intermediate/Advanced map to 0/1/2/3,
centred at 1.0, scaled by 0.45, clamped to [-0.8, 0.9]; no onboarding data
means prior mean 0. Self-report only shifts the starting point; answers
quickly dominate the posterior.

## Item selection

Maximum Fisher information at the current theta, subject to coverage:

1. While any of the 10 categories is uncovered and fewer than 12 items
   have been answered, only uncovered categories are eligible — so every
   category appears at least once within the first 10-12 items.
2. Afterwards, categories already at 3 items are excluded and only
   categories within one of the minimum count stay eligible, so no
   category dominates.
3. No item repeats within an attempt. Tie-break is deterministic (slug);
   selection is never random.

## Stopping rule

Minimum 15 items, maximum 20. After the minimum, the attempt stops early
when the standard error is <= 0.38. Honest behaviour note: for extreme
patterns (all-correct / all-wrong) theta moves beyond the bank's difficulty
range, information per item drops, SE stays above 0.38, and the attempt
runs to the 20-item maximum (simulated: all-correct SE 0.42 at item 20,
all-wrong SE 0.43). Classification is unambiguous long before that; the
extra items mainly serve category coverage. Mixed patterns typically stop
at 15-16 items.

## Skill level classification (theta thresholds)

| Level | Theta |
|---|---|
| Beginner | theta < -1.0 |
| Elementary | -1.0 <= theta < -0.2 |
| Intermediate | -0.2 <= theta <= 0.8 |
| Advanced | theta > 0.8 |

Overall score percent is simply correct / total. Category classification
uses percent correct within the category: Strong >= 70%, Intermediate
40-69%, Weak < 40%, with a low-n caveat (1-3 items per category in one
attempt, so single-category scores are indicative only). A per-category
theta (EAP on that category's responses, standard prior) is stored
alongside.

## Attempt integrity rules

One in-progress attempt per student (start resumes it); answers validated
server-side against the current item only; answered items are read-only
(they drove adaptation); correct answers/explanations are never in API
payloads before completion; submit is idempotent; completed attempts are
immutable; retakes create new attempts with history kept; max 10 attempt
starts per student per day.

## Calibration strategy (future, requires real data)

1. Collect response data (every `skill_responses` row already stores item,
   correctness and theta trajectory).
2. Once items have >= 200-300 responses each, estimate parameters by
   marginal maximum likelihood (EM) or joint estimation, anchoring the
   scale with a set of anchor items; the existing guarded Rasch utility in
   `app/modules/ai/adaptive_learning/irt.py` is a starting point for 1PL,
   to be extended to 2PL (and evaluated for 3PL guessing).
3. Check item fit (infit/outfit, ICC plots), differential item functioning
   across groups, and parameter stability across cohorts; retire or revise
   misfitting items.
4. Re-validate theta thresholds against external criteria (course
   performance, instructor placement) before dropping the provisional
   label.
