"""Content-based component: embedding cosine between the profile text
(interests/goals/weak areas/research domains) and the item text.
score = sqrt(max(0, cosine)) spreads the small hashing-cosine range."""
import math

from app.modules.phase04.embeddings import Phase04Embedder, similarity


def content_scores(profile: dict, items: list[dict],
                   embedder: Phase04Embedder) -> dict:
    # Cold-start prior: an empty profile ranks against generic beginner
    # learning terms instead of an all-zero vector (documented fallback).
    text = profile.get("profile_text") or \
        "beginner programming fundamentals learning basics python"
    profile_vec = embedder.embed(text)
    scores = {}
    for item in items:
        cos = similarity(profile_vec, embedder.embed(item.get("text", "")))
        scores[(item["kind"], item["item_id"])] = round(math.sqrt(max(0.0, cos)), 4)
    return scores
