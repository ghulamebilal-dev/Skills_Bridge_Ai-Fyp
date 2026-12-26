"""Wellbeing AI boundary.

There is NO trained wellbeing/risk model and this module never produces a
risk score. Phase 2 screening (PHQ-9/GAD-7 with consent + safety guidance)
remains the only wellbeing signal, visible to the student and — with
explicit consent — their chosen psychologist. Teachers never get access.
"""


def wellbeing_ai_status() -> dict:
    return {
        "status": "NOT_TRAINED",
        "status_label": "Model Not Trained",
        "risk_score": None,
        "detail": "No wellbeing risk model is trained or deployed. Screening "
                  "results (Phase 2) are shown to the student and, only with "
                  "explicit consent, their chosen psychologist. No automated "
                  "risk scoring is performed.",
    }
