"""Offline evaluation on SYNTHETIC fixture profiles (simulated, in-memory;
no DB users, no real student data). Ranks the sample catalog for five
labelled profile types and reports Precision@5/@10, Recall@10, NDCG@10,
catalog coverage, intra-list diversity and cold-start behaviour.

Run: python -m app.modules.phase04.evaluation
"""
import json
import math

from app.modules.phase04 import hybrid
from app.modules.phase04.catalog import SAMPLE_CATALOG, _initials, _meta
from app.modules.phase04.embeddings import Phase04Embedder, similarity
from app.modules.phase04.profile_analysis import profile_text


def _fixture_items():
    items = []
    for spec in SAMPLE_CATALOG:
        kind = "course" if spec["item_type"] == "COURSE" else "resource"
        items.append({
            "kind": kind, "item_id": spec["slug"], "title": spec["title"],
            "subtitle": spec["subject"], "description": spec["description"],
            "initials": _initials(spec["title"]),
            "text": " ".join([spec["title"], spec["subject"],
                              spec["description"]] + spec["topics"]
                             + spec["required_skills"]),
            "topics": spec["topics"], "price": spec["price_pkr"],
            "price_kind": "course", "mode": spec["mode"], "availability": [],
            "meta": _meta(price_pkr=spec["price_pkr"], mode=spec["mode"],
                          difficulty=spec["difficulty"],
                          subject=spec["subject"], is_sample=True,
                          provider=spec["provider"], source="catalog"),
        })
    return items


def _profile(**overrides):
    profile = {"interests": [], "goals": [], "custom_goal": None,
               "budget": "MEDIUM", "learning_mode": "ONLINE",
               "available_days": ["Monday", "Wednesday"],
               "preferred_start": "18:00", "preferred_end": "20:00",
               "weekly_hours": 6, "research_mode": False,
               "research_domains": [], "technical_skills": {},
               "programming_languages": [], "weak_areas": [],
               "intermediate_areas": [], "strong_areas": [],
               "categories": [], "skill_level": "Intermediate",
               "degree_program": None, "completeness": 80, "missing": [],
               "cold_start": False}
    profile.update(overrides)
    profile["profile_text"] = profile_text(profile)
    return profile


FIXTURES = [
    {"name": "ai_goal_weak_data_structures",
     "profile": _profile(interests=["Artificial Intelligence", "Machine Learning"],
                         goals=["Become an AI Engineer"],
                         weak_areas=["Data Structures"],
                         programming_languages=["Python"]),
     "relevant": {"ml-fundamentals-course", "deep-learning-course",
                  "ai-math-resource", "nlp-course", "dsa-mastery-course",
                  "computer-vision-course", "data-science-course"}},
    {"name": "web_goal",
     "profile": _profile(interests=["Web Development"],
                         goals=["Become a Full-Stack Developer"],
                         weak_areas=["Web Development"],
                         programming_languages=["JavaScript"]),
     "relevant": {"web-frontend-course", "web-backend-course",
                  "fullstack-project-resource", "sql-database-course",
                  "devops-resource"}},
    {"name": "research_oriented",
     "profile": _profile(interests=["Artificial Intelligence"],
                         goals=["Explore research opportunities"],
                         research_mode=True,
                         research_domains=["Artificial Intelligence",
                                           "Natural Language Processing"]),
     "relevant": {"research-methods-resource", "ml-fundamentals-course",
                  "nlp-course", "ai-math-resource", "deep-learning-course"}},
    {"name": "cold_start",
     "profile": _profile(budget=None, learning_mode=None, available_days=[],
                         weekly_hours=None, completeness=0, cold_start=True,
                         skill_level=None),
     "relevant": {"python-foundations-course", "dsa-interview-resource",
                  "ai-math-resource", "research-methods-resource"}},
    {"name": "free_budget",
     "profile": _profile(interests=["Data Science", "Machine Learning"],
                         goals=["Become a Data Scientist"], budget="FREE",
                         weak_areas=["Database Management"]),
     "relevant": {"ai-math-resource", "dsa-interview-resource",
                  "research-methods-resource", "devops-resource",
                  "fullstack-project-resource"}},
]


def _metrics(ranked_ids, relevant):
    def precision(k):
        return sum(1 for i in ranked_ids[:k] if i in relevant) / k
    recall10 = (sum(1 for i in ranked_ids[:10] if i in relevant)
                / len(relevant)) if relevant else 0.0
    dcg = sum(1.0 / math.log2(rank + 2)
              for rank, i in enumerate(ranked_ids[:10]) if i in relevant)
    ideal = sum(1.0 / math.log2(rank + 2)
                for rank in range(min(10, len(relevant))))
    return {"precision_at_5": round(precision(5), 4),
            "precision_at_10": round(precision(10), 4),
            "recall_at_10": round(recall10, 4),
            "ndcg_at_10": round(dcg / ideal, 4) if ideal else 0.0}


def run_evaluation() -> dict:
    """Simulated evaluation over synthetic fixtures; not production data."""
    items = _fixture_items()
    embedder = Phase04Embedder()
    per_fixture, recommended = {}, set()
    diversities = []
    for fixture in FIXTURES:
        ranked, weights = hybrid.rank_items(
            fixture["profile"], items, embedder, {}, 0.0, {}, set())
        ranked_ids = [r["item_id"] for r in ranked]
        recommended |= set(ranked_ids[:10])
        top = ranked[:10]
        vecs = [embedder.embed(r["_internal"]["text"]) for r in top]
        pairs = [1 - similarity(vecs[i], vecs[j])
                 for i in range(len(vecs)) for j in range(i + 1, len(vecs))]
        diversity = round(sum(pairs) / len(pairs), 4) if pairs else 0.0
        diversities.append(diversity)
        per_fixture[fixture["name"]] = {
            **_metrics(ranked_ids, fixture["relevant"]),
            "diversity_at_10": diversity,
            "top_5": ranked_ids[:5],
            "cold_start": fixture["profile"]["cold_start"],
        }
    keys = ("precision_at_5", "precision_at_10", "recall_at_10", "ndcg_at_10")
    averages = {k: round(sum(f[k] for f in per_fixture.values())
                         / len(per_fixture), 4) for k in keys}
    return {
        "simulated": True,
        "note": ("Synthetic in-memory fixtures over the sample catalog; "
                 "not measured on real students."),
        "embedding_label": embedder.label,
        "catalog_size": len(items),
        "fixtures": per_fixture,
        "averages": averages,
        "coverage_at_10": round(len(recommended) / len(items), 4),
        "mean_diversity_at_10": round(sum(diversities) / len(diversities), 4),
        "cold_start_metrics": per_fixture["cold_start"],
    }


if __name__ == "__main__":
    result = run_evaluation()
    print(json.dumps(result, indent=2))
    print("\n| fixture | P@5 | P@10 | R@10 | NDCG@10 |")
    print("|---|---|---|---|---|")
    for name, m in result["fixtures"].items():
        print(f"| {name} | {m['precision_at_5']} | {m['precision_at_10']} "
              f"| {m['recall_at_10']} | {m['ndcg_at_10']} |")
