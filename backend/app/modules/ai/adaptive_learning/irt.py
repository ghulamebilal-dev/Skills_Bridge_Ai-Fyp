"""Item Response Theory: 1PL (Rasch) / 2PL probability, Fisher information,
EAP theta estimation on a grid, max-information item selection, and a
guarded item-calibration utility.

Honesty boundary: seeded/existing questions have NULL irt parameters, so
sessions use difficulty-mapped b values (EASY=-1, MEDIUM=0, HARD=1, a=1)
and are labelled calibrated=False. Theta is then an uncalibrated ability
estimate for practice adaptation — not a calibrated measurement. The
calibration utility below only produces parameters from a real response
matrix supplied by an admin/researcher; nothing auto-calibrates silently.
"""
import math

DIFFICULTY_B = {"EASY": -1.0, "MEDIUM": 0.0, "HARD": 1.0}


def item_params(question) -> tuple[float, float, bool]:
    """(b, a, calibrated) for an AssessmentQuestion-like object."""
    b = getattr(question, "irt_difficulty", None)
    a = getattr(question, "irt_discrimination", None)
    if (b is not None and a is not None and math.isfinite(b)
            and math.isfinite(a) and 0 < a <= 4 and -6 <= b <= 6):
        return float(b), float(a), True
    difficulty = getattr(question, "difficulty", "MEDIUM")
    name = difficulty.value if hasattr(difficulty, "value") else str(difficulty)
    return DIFFICULTY_B.get(name, 0.0), 1.0, False


def probability_correct(theta: float, difficulty_b: float,
                        discrimination_a: float = 1.0) -> float:
    z = discrimination_a * (theta - difficulty_b)
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    ez = math.exp(z)
    return ez / (1.0 + ez)


def fisher_information(theta: float, difficulty_b: float,
                       discrimination_a: float = 1.0) -> float:
    p = probability_correct(theta, difficulty_b, discrimination_a)
    return discrimination_a ** 2 * p * (1.0 - p)


def estimate_theta_eap(responses, grid=None) -> tuple[float, float]:
    """EAP estimate with N(0,1) prior. responses: [(is_correct, b, a)].
    Returns (theta, posterior_sd as standard error)."""
    if grid is None:
        grid = [x / 10 for x in range(-40, 41)]
    log_post = []
    for theta in grid:
        lp = -0.5 * theta * theta  # standard-normal prior (constant dropped)
        for correct, b, a in responses:
            p = min(max(probability_correct(theta, b, a), 1e-9), 1 - 1e-9)
            lp += math.log(p) if correct else math.log(1 - p)
        log_post.append(lp)
    peak = max(log_post)
    weights = [math.exp(lp - peak) for lp in log_post]
    total = sum(weights) or 1.0
    theta_hat = sum(t * w for t, w in zip(grid, weights)) / total
    var = sum(w * (t - theta_hat) ** 2 for t, w in zip(grid, weights)) / total
    return round(theta_hat, 4), round(math.sqrt(max(var, 0.0)), 4)


def select_next_question(theta: float, candidates):
    """Max Fisher information at current theta; deterministic tie-break."""
    best, best_info = None, -1.0
    for q in sorted(candidates, key=lambda x: x.id):
        b, a, _ = item_params(q)
        info = fisher_information(theta, b, a)
        if info > best_info:
            best, best_info = q, info
    return best


def calibrate_items(response_matrix, min_responses: int = 20,
                    iterations: int = 25) -> dict:
    """Guarded Rasch (1PL) calibration utility from a response matrix
    (rows=people, cols=items, True/False/None). Alternating estimation:
    EAP theta per person, then Newton update of each b. Items/persons with
    too little data are flagged, not silently trusted. This is a utility
    for real collected data — it is not run automatically anywhere."""
    if not response_matrix or not response_matrix[0]:
        return {"status": "INSUFFICIENT_DATA", "items": [], "warnings": ["empty matrix"]}
    n_items = len(response_matrix[0])
    if any(len(row) != n_items for row in response_matrix):
        return {"status": "INSUFFICIENT_DATA", "items": [],
                "warnings": ["ragged response matrix: rows have differing lengths"]}
    if len(response_matrix) < 5 or iterations < 1:
        return {"status": "INSUFFICIENT_DATA", "items": [],
                "warnings": ["need at least 5 persons and 1 iteration to calibrate"]}
    warnings = []
    item_counts = [sum(1 for row in response_matrix if row[j] is not None)
                   for j in range(n_items)]
    if min(item_counts) < min_responses:
        warnings.append(
            f"some items have <{min_responses} responses; parameters are unstable")
    b = [0.0] * n_items
    thetas = [0.0] * len(response_matrix)
    for _ in range(iterations):
        for i, row in enumerate(response_matrix):
            resp = [(bool(row[j]), b[j], 1.0) for j in range(n_items)
                    if row[j] is not None]
            thetas[i] = estimate_theta_eap(resp)[0] if resp else 0.0
        for j in range(n_items):
            grad = info = 0.0
            for i, row in enumerate(response_matrix):
                if row[j] is None:
                    continue
                p = probability_correct(thetas[i], b[j], 1.0)
                grad += p - (1.0 if row[j] else 0.0)  # dLL/db = -(y-p) -> step below
                info += p * (1 - p)
            if info > 1e-6:
                b[j] = max(-4.0, min(4.0, b[j] + grad / info))
        # Centre for identifiability.
        mean_b = sum(b) / len(b)
        b = [x - mean_b for x in b]
    items = [{"item_index": j, "difficulty_b": round(b[j], 4),
              "discrimination_a": 1.0, "responses": item_counts[j],
              "stable": item_counts[j] >= min_responses}
             for j in range(n_items)]
    return {"status": "CALIBRATED_UTILITY_RESULT", "model": "1PL (Rasch)",
            "persons": len(response_matrix), "items": items,
            "warnings": warnings,
            "note": "Utility output only; review before writing parameters "
                    "to questions or marking sessions calibrated."}
