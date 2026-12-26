"""Pure-Python linear/ridge regression + dataset handling.

Why not scikit-learn in the base image: it drags numpy/scipy (hundreds of
MB, slower builds, wheel lag on new Python — Docker targets 3.14) for what
is currently a small tabular problem. Normal equations with Gaussian
elimination (partial pivoting) are exact here and fully tested against
known values. Swap path: backend/requirements-ai.txt pins scikit-learn as
an optional extra; an sklearn trainer can implement this same artifact
contract (fit -> JSON artifact -> predict_row) when data volume justifies.

Leakage discipline: the train/test split is deterministic (seeded) and
feature standardisation statistics come from the TRAIN split only.
"""
import csv
import hashlib
import io
import json
import math
import random

# Performance-prediction feature schema (must match features_available).
FEATURES = ["assessment_attempts", "average_percent", "enrollments",
            "lessons_completed", "activity_events", "total_xp"]
TARGET = "target_percent"
# Columns that would leak the future into features if used as inputs.
LEAKAGE_HINTS = ("future", "target", "next_", "outcome", "final_")


def solve_linear_system(matrix, vector):
    """Gaussian elimination with partial pivoting. Raises ValueError if
    (near-)singular — callers should use ridge alpha > 0 then."""
    n = len(vector)
    aug = [list(matrix[i]) + [vector[i]] for i in range(n)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot][col]) < 1e-12:
            raise ValueError("singular matrix; use ridge regression (alpha > 0)")
        aug[col], aug[pivot] = aug[pivot], aug[col]
        for row in range(col + 1, n):
            factor = aug[row][col] / aug[col][col]
            for k in range(col, n + 1):
                aug[row][k] -= factor * aug[col][k]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        residual = aug[i][n] - sum(aug[i][k] * x[k] for k in range(i + 1, n))
        x[i] = residual / aug[i][i]
    return x


def fit_linear(rows, feature_names=FEATURES, target=TARGET,
               alpha: float = 0.0) -> dict:
    """Fit OLS (alpha=0) or ridge (alpha>0) on standardised features.
    Intercept is unpenalised. Returns a JSON-serialisable artifact."""
    if len(rows) < 3:
        raise ValueError("need at least 3 training rows")
    means, stds = {}, {}
    for name in feature_names:
        values = [float(r[name]) for r in rows]
        means[name] = sum(values) / len(values)
        var = sum((v - means[name]) ** 2 for v in values) / len(values)
        stds[name] = math.sqrt(var) or 1.0
    # Design matrix with intercept column first.
    X = [[1.0] + [(float(r[name]) - means[name]) / stds[name]
                  for name in feature_names] for r in rows]
    y = [float(r[target]) for r in rows]
    p = len(feature_names) + 1
    xtx = [[sum(X[k][i] * X[k][j] for k in range(len(X))) for j in range(p)]
           for i in range(p)]
    xty = [sum(X[k][i] * y[k] for k in range(len(X))) for i in range(p)]
    for i in range(1, p):  # penalise slopes only
        xtx[i][i] += alpha
    coef = solve_linear_system(xtx, xty)
    return {
        "algorithm": "ridge" if alpha > 0 else "linear",
        "alpha": alpha, "feature_names": list(feature_names), "target": target,
        "means": means, "stds": stds, "intercept": coef[0],
        "coefficients": {name: coef[i + 1] for i, name in enumerate(feature_names)},
        "trained_rows": len(rows),
    }


def predict_row(artifact: dict, features: dict) -> float:
    total = float(artifact["intercept"])
    for name in artifact["feature_names"]:
        value = features.get(name)
        if value is None:
            value = artifact["means"][name]  # train-mean imputation, documented
        z = (float(value) - artifact["means"][name]) / artifact["stds"][name]
        total += artifact["coefficients"][name] * z
    return total


def regression_metrics(actual, predicted) -> dict:
    n = len(actual)
    if not n:
        return {"n": 0, "mae": None, "rmse": None, "r2": None}
    errors = [a - p for a, p in zip(actual, predicted)]
    mae = sum(abs(e) for e in errors) / n
    rmse = math.sqrt(sum(e * e for e in errors) / n)
    mean_y = sum(actual) / n
    ss_tot = sum((a - mean_y) ** 2 for a in actual)
    ss_res = sum(e * e for e in errors)
    r2 = 1 - ss_res / ss_tot if ss_tot > 0 else None
    return {"n": n, "mae": round(mae, 4), "rmse": round(rmse, 4),
            "r2": round(r2, 4) if r2 is not None else None}


def split_rows(rows, test_fraction: float = 0.2, seed: int = 42):
    idx = list(range(len(rows)))
    random.Random(seed).shuffle(idx)
    cut = max(1, int(len(rows) * (1 - test_fraction))) if len(rows) > 4 else len(rows) - 1
    train = [rows[i] for i in idx[:cut]]
    test = [rows[i] for i in idx[cut:]] or train[-1:]
    return train, test


def parse_and_validate_csv(data: bytes, feature_names=FEATURES,
                           target=TARGET) -> tuple[list[dict], dict]:
    """Validate a performance dataset CSV. Returns (clean_rows, report).
    Rows with missing/non-numeric required values are dropped and counted;
    unexpected columns are reported (leakage hints flagged), never used."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return [], {"valid": False, "errors": ["file is not valid UTF-8 text"]}
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        return [], {"valid": False, "errors": ["CSV has no header row"]}
    headers = [h.strip() for h in reader.fieldnames if h]
    if len(headers) != len(set(headers)):
        return [], {"valid": False, "errors": ["duplicate column names in CSV header"]}
    reader.fieldnames = headers  # normalise spaced headers for row access
    required = list(feature_names) + [target]
    missing_cols = [c for c in required if c not in headers]
    extra = [h for h in headers if h not in required]
    leakage = [h for h in extra if any(hint in h.lower() for hint in LEAKAGE_HINTS)]
    rows, dropped, range_warnings = [], 0, 0
    for raw in reader:
        try:
            row = {c: float(str(raw[c]).strip()) for c in required}
        except (KeyError, TypeError, ValueError, AttributeError):
            dropped += 1
            continue
        # Non-finite (nan/inf) and out-of-range values are dropped, never
        # trained on: NaN coefficients/metrics must not reach the registry.
        if not all(math.isfinite(v) for v in row.values()):
            dropped += 1
            continue
        if (not (0 <= row[target] <= 100)
                or not (0 <= row.get("average_percent", 0) <= 100)
                or any(row[c] < 0 for c in required if c != target)
                or any(abs(row[c]) > 1_000_000 for c in required)):
            range_warnings += 1
            dropped += 1
            continue
        rows.append(row)
    errors = []
    if missing_cols:
        errors.append(f"missing required columns: {', '.join(missing_cols)}")
    if len(rows) < 10:
        errors.append(f"need at least 10 valid rows to train/evaluate, got {len(rows)}")
    report = {
        "valid": not errors, "errors": errors, "columns": headers,
        "required_columns": required, "extra_columns_ignored": extra,
        "leakage_suspect_columns": leakage, "valid_rows": len(rows),
        "dropped_rows": dropped, "range_warnings": range_warnings,
        "note": "Only the documented feature columns + target are used; "
                "extra columns are ignored to prevent target leakage.",
    }
    return rows, report


def synthetic_smoke_rows(n: int = 120, seed: int = 7) -> list[dict]:
    """SYNTHETIC smoke data for pipeline verification ONLY. Generated from
    a known formula + noise; any model trained on it is flagged synthetic
    and can never be approved/deployed. Never present as real data."""
    rng = random.Random(seed)
    rows = []
    for _ in range(n):
        attempts = rng.randint(0, 20)
        avg = min(98.0, max(25.0, rng.gauss(65, 14)))
        enrollments = rng.randint(0, 6)
        lessons = rng.randint(0, 60)
        activity = rng.randint(0, 200)
        xp = lessons * 20 + attempts * 30 + rng.randint(0, 300)
        target = (0.55 * avg + 0.8 * attempts + 0.15 * lessons
                  + 1.2 * enrollments + rng.gauss(0, 5))
        rows.append({
            "assessment_attempts": attempts, "average_percent": round(avg, 2),
            "enrollments": enrollments, "lessons_completed": lessons,
            "activity_events": activity, "total_xp": xp,
            TARGET: round(min(100.0, max(0.0, target)), 2)})
    return rows


def rows_to_csv(rows, feature_names=FEATURES, target=TARGET) -> bytes:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(feature_names) + [target])
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode("utf-8")


def artifact_bytes(artifact: dict) -> bytes:
    return json.dumps(artifact, sort_keys=True).encode("utf-8")


def checksum(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
