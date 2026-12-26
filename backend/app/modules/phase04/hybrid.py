"""Hybrid combination: normalized configured weights, collaborative share
scaled by signal density with the remainder redistributed to content.
Final match_score is 0..100 plus a feedback adjustment in points
(LIKE/RELEVANT/SAVE +5 each capped +10; DISLIKE -15; -5 for items sharing
topics with a disliked item; NOT_INTERESTED is excluded upstream).
Match score is a normalized ranking score, not a success probability.
"""
from app.core.config import get_settings
from app.modules.phase04 import rules
from app.modules.phase04.content_based import content_scores
from app.modules.phase04.explanations import build_reasons

COMPONENTS = ("content", "collaborative", "skill_gap", "goal", "budget",
              "availability")


def base_weights() -> dict:
    s = get_settings()
    return {"content": s.phase04_weight_content,
            "collaborative": s.phase04_weight_collaborative,
            "skill_gap": s.phase04_weight_skill_gap,
            "goal": s.phase04_weight_goal,
            "budget": s.phase04_weight_budget,
            "availability": s.phase04_weight_availability}


def effective_weights(density: float) -> dict:
    weights = base_weights()
    total = sum(weights.values()) or 1.0
    weights = {k: v / total for k, v in weights.items()}
    unused_cf = weights["collaborative"] * (1.0 - max(0.0, min(1.0, density)))
    weights["collaborative"] -= unused_cf
    weights["content"] += unused_cf
    return {k: round(v, 4) for k, v in weights.items()}


def feedback_adjustment(item: dict, feedback: dict, saved: set,
                        disliked_topics: set) -> float:
    key = (item["kind"], item["item_id"])
    actions = feedback.get(key, set())
    points = 0.0
    positive = 5.0 * len(actions & {"LIKE", "RELEVANT"})
    if key in saved:
        positive += 5.0
    points += min(10.0, positive)
    if "DISLIKE" in actions:
        points -= 15.0
    elif disliked_topics and (set(t.lower() for t in item.get("topics") or [])
                              & disliked_topics):
        points -= 5.0
    return points


def rank_items(profile: dict, items: list[dict], embedder,
               cf_scores: dict, density: float, feedback: dict,
               saved: set) -> tuple[list[dict], dict]:
    """Score + sort candidate dicts; returns (ranked public items, weights).
    Public items carry an '_internal' key (stripped by the router) with the
    raw candidate for filtering."""
    weights = effective_weights(density)
    content = content_scores(profile, items, embedder)
    disliked_topics = set()
    by_key = {(i["kind"], i["item_id"]): i for i in items}
    for key, actions in feedback.items():
        if "DISLIKE" in actions and key in by_key:
            disliked_topics |= {t.lower() for t in by_key[key].get("topics") or []}
    ranked = []
    for item in items:
        key = (item["kind"], item["item_id"])
        components = {
            "content": content.get(key, 0.0),
            "collaborative": cf_scores.get(key, 0.0),
            "skill_gap": rules.skill_gap_score(profile, item),
            "goal": rules.goal_score(profile, item),
            "budget": rules.budget_score(profile, item),
            "availability": rules.availability_score(profile, item),
        }
        adjustment = feedback_adjustment(item, feedback, saved, disliked_topics)
        score = 100.0 * sum(components[c] * weights[c] for c in COMPONENTS)
        # Budget gate: a FREE-budget student should not see paid items at
        # the top on content strength alone; far-over-cap items are also
        # pushed down beyond the budget component's smooth decay.
        price, cap = item.get("price"), rules.budget_cap(profile, item)
        budget_gate = 1.0
        if price and cap == 0:
            budget_gate = 0.5
        elif price and cap and price > 2 * cap:
            budget_gate = 0.75
        score = max(0.0, min(100.0, score * budget_gate + adjustment))
        breakdown = {c: {"score": round(components[c], 4),
                         "weight": weights[c]} for c in COMPONENTS}
        breakdown["feedback_adjustment"] = adjustment
        breakdown["budget_gate"] = budget_gate
        ranked.append({
            "kind": item["kind"], "item_id": item["item_id"],
            "title": item["title"], "subtitle": item.get("subtitle"),
            "description": item.get("description"),
            "initials": item.get("initials"),
            "match_score": round(score, 1),
            "breakdown": breakdown,
            "reasons": build_reasons(profile, item, components),
            "saved": key in saved,
            "feedback_actions": sorted(
                list(feedback.get(key, set()))
                + (["SAVE"] if key in saved else [])),
            "meta": item["meta"],
            "_internal": item,
            "_components": components,
        })
    ranked.sort(key=lambda r: (-r["match_score"], r["title"].lower()))
    return ranked, weights


def strip_internal(item: dict) -> dict:
    return {k: v for k, v in item.items() if not k.startswith("_")}
