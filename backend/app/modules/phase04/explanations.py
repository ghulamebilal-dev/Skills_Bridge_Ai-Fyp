"""Human-readable reasons derived only from the student's own profile
fields and the item's public fields. Never exposes other users' data or
sensitive attributes."""
from app.modules.phase04.rules import CATEGORY_KEYWORDS, keyword_hits


def build_reasons(profile: dict, item: dict, components: dict) -> list[str]:
    reasons = []
    text = item.get("text", "")
    matched_interests = [i for i in (profile.get("interests") or [])
                         if keyword_hits([i], text)]
    if matched_interests:
        reasons.append(f"Matches your interest in {matched_interests[0]}")
    weak_hits = [c for c in (profile.get("weak_areas") or [])
                 if keyword_hits(CATEGORY_KEYWORDS.get(c, [c]), text)]
    if weak_hits:
        reasons.append(f"Targets your weak area: {weak_hits[0]}")
    goals = profile.get("goals") or []
    if goals and components.get("goal", 0) >= 0.5:
        reasons.append(f"Aligned with your goal: {goals[0]}")
    if profile.get("research_mode") and item.get("kind") == "mentor":
        domains = [d for d in (profile.get("research_domains") or [])
                   if keyword_hits([d], text)]
        reasons.append("Research mentor"
                       + (f" in {domains[0]}" if domains else " for your research goals"))
    if components.get("budget", 0) >= 0.99 and profile.get("budget"):
        reasons.append("Within your budget preference")
    if components.get("availability", 0) >= 0.8 and profile.get("available_days"):
        reasons.append("Available on your preferred days")
    if components.get("collaborative", 0) >= 0.5:
        reasons.append("Students with similar interests engaged with this")
    difficulty = (item.get("meta") or {}).get("difficulty")
    level = profile.get("skill_level")
    if difficulty and level:
        reasons.append(f"{difficulty.title()} level for your current skill level")
    if not reasons:
        reasons.append("Relevant to your learning profile")
    return reasons[:4]
