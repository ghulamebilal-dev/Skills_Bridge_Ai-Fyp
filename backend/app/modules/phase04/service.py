"""Recommendation service: profile refresh -> candidates -> eligibility
rules -> hybrid ranking -> persisted run (top 12 per kind).

Caching: an 'auto' generate reuses the latest run when profile_hash,
feedback state and alternatives flag are unchanged and the run is <1h old
(records are rehydrated against current candidates; no new run row).
Feedback changes therefore bust the cache. The catalog is lazily seeded
if empty so the app works before seed_phase04 has run (documented).
"""
import hashlib
import json
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import User
from app.db.models_phase04 import (CatalogResource, RecommendationFeedback,
                                   RecommendationRecord, RecommendationRun,
                                   SavedRecommendation)
from app.modules.phase04 import catalog as catalog_mod
from app.modules.phase04 import hybrid, rules
from app.modules.phase04.collaborative import (collect_signals,
                                               collaborative_scores)
from app.modules.phase04.embeddings import Phase04Embedder
from app.modules.phase04.profile_analysis import refresh_profile

KINDS = ("teacher", "course", "mentor", "resource")
TOP_PER_KIND = 12


def ensure_catalog(db: Session) -> None:
    if not db.scalar(select(func.count()).select_from(CatalogResource)):
        catalog_mod.seed_catalog(db)


def _feedback_state(db: Session, user: User):
    feedback: dict = {}
    for row in db.scalars(select(RecommendationFeedback).where(
            RecommendationFeedback.user_id == user.id)):
        feedback.setdefault((row.kind, row.item_id), set()).add(row.action)
    saved = {(row.kind, row.item_id) for row in db.scalars(
        select(SavedRecommendation).where(
            SavedRecommendation.user_id == user.id))}
    digest = hashlib.sha256(json.dumps(
        {"feedback": sorted([list(k) + sorted(v) for k, v in feedback.items()]),
         "saved": sorted(saved)}, default=str).encode()).hexdigest()
    return feedback, saved, digest


def rank_all(db: Session, user: User, profile: dict,
             alternatives: bool = False,
             ignore_budget_hard: bool = False,
             ignore_not_interested: bool = False):
    """Full ranked list across kinds + ranking metadata."""
    ensure_catalog(db)
    candidates = catalog_mod.build_candidates(db, user)
    feedback, saved, feedback_hash = _feedback_state(db, user)
    suppressed = {k for k, actions in feedback.items()
                  if "NOT_INTERESTED" in actions}
    eligible = []
    for item in candidates:
        key = (item["kind"], item["item_id"])
        if key in suppressed and not ignore_not_interested:
            continue
        if not ignore_budget_hard and rules.hard_excluded_by_budget(profile, item):
            continue
        eligible.append(item)
    if alternatives:
        previous = db.scalar(select(RecommendationRun).where(
            RecommendationRun.user_id == user.id)
            .order_by(RecommendationRun.created_at.desc()))
        if previous:
            top = {}
            for record in previous.records:
                top.setdefault(record.kind, []).append(record)
            exclude = set()
            for kind, records in top.items():
                for record in sorted(records, key=lambda r: r.rank)[:3]:
                    exclude.add((kind, record.item_id))
            eligible = [i for i in eligible
                        if (i["kind"], i["item_id"]) not in exclude]
    signals = collect_signals(db)
    cf_scores, density, signal_users = collaborative_scores(
        signals, user.id, eligible)
    embedder = Phase04Embedder()
    ranked, weights = hybrid.rank_items(profile, eligible, embedder,
                                        cf_scores, density, feedback, saved)
    meta = {"weights": weights, "density": density,
            "signal_users": signal_users,
            "embedding_label": embedder.label,
            "feedback_hash": feedback_hash}
    return ranked, meta


def _by_kind(ranked: list[dict]) -> dict:
    grouped = {kind: [] for kind in KINDS}
    for item in ranked:
        grouped[item["kind"]].append(item)
    return grouped


def generate(db: Session, user: User, trigger: str = "auto",
             alternatives: bool = False) -> dict:
    started = time.perf_counter()
    profile, profile_row = refresh_profile(db, user)
    ranked, meta = rank_all(db, user, profile, alternatives=alternatives)
    grouped = _by_kind(ranked)
    weights_payload = {**meta["weights"],
                       "_feedback_hash": meta["feedback_hash"],
                       "_alternatives": alternatives,
                       "_density": meta["density"]}

    if trigger == "auto" and not alternatives:
        latest = db.scalar(select(RecommendationRun).where(
            RecommendationRun.user_id == user.id)
            .order_by(RecommendationRun.created_at.desc()))
        if latest and latest.profile_hash == profile["profile_hash"]:
            try:
                stored = json.loads(latest.weights_json)
            except ValueError:
                stored = {}
            created = latest.created_at
            if created.tzinfo is None:
                created = created.replace(tzinfo=timezone.utc)
            fresh = datetime.now(timezone.utc) - created < timedelta(hours=1)
            if fresh and stored.get("_feedback_hash") == meta["feedback_hash"] \
                    and not stored.get("_alternatives"):
                return {"profile": profile, "items": grouped, "run": latest,
                        "weights": meta["weights"], "meta": meta,
                        "cached": True,
                        "generated_at": created.isoformat()}

    run = RecommendationRun(
        user_id=user.id, profile_version=profile_row.version,
        profile_hash=profile["profile_hash"],
        trigger="alternatives" if alternatives else trigger,
        weights_json=json.dumps(weights_payload), item_count=0,
        duration_ms=0.0)
    db.add(run)
    db.flush()
    count = 0
    for kind, items in grouped.items():
        for rank, item in enumerate(items[:TOP_PER_KIND], start=1):
            db.add(RecommendationRecord(
                run_id=run.id, user_id=user.id, kind=kind,
                item_id=item["item_id"], rank=rank, score=item["match_score"],
                breakdown_json=json.dumps(item["breakdown"]),
                reasons_json=json.dumps(item["reasons"]),
                title_snapshot=item["title"][:300]))
            count += 1
    run.item_count = count
    run.duration_ms = round((time.perf_counter() - started) * 1000, 1)
    db.flush()
    created = run.created_at or datetime.now(timezone.utc)
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    return {"profile": profile, "items": grouped, "run": run,
            "weights": meta["weights"], "meta": meta, "cached": False,
            "generated_at": created.isoformat(),
            "duration_ms": run.duration_ms}
