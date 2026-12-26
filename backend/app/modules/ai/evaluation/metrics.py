"""Honest evaluation metrics (pure Python). Metrics are computed only from
supplied judgements/holdout data — never fabricated."""


def recall_at_k(ranked_ids: list, relevant_ids, k: int) -> float:
    relevant = set(relevant_ids)
    if not relevant or k <= 0:
        return 0.0
    hits = len(set(ranked_ids[:k]) & relevant)
    return hits / len(relevant)


def reciprocal_rank(ranked_ids: list, relevant_ids) -> float:
    relevant = set(relevant_ids)
    for i, item in enumerate(ranked_ids, start=1):
        if item in relevant:
            return 1.0 / i
    return 0.0


def precision_at_k(ranked_ids: list, relevant_ids, k: int) -> float:
    if k <= 0:
        return 0.0
    relevant = set(relevant_ids)
    return len(set(ranked_ids[:k]) & relevant) / k


def retrieval_report(per_query: list[dict], k: int) -> dict:
    """per_query: [{ranked_ids, relevant_ids}] -> mean recall@k + MRR."""
    if not per_query:
        return {"queries": 0, "k": k, "recall_at_k": None, "mrr": None}
    judged = [q for q in per_query if q.get("relevant_ids")]
    if not judged:
        return {"queries": len(per_query), "judged_queries": 0, "k": k,
                "recall_at_k": None, "mrr": None}
    recalls = [recall_at_k(q["ranked_ids"], q["relevant_ids"], k) for q in judged]
    rrs = [reciprocal_rank(q["ranked_ids"], q["relevant_ids"]) for q in judged]
    return {"queries": len(per_query), "judged_queries": len(judged), "k": k,
            "recall_at_k": round(sum(recalls) / len(recalls), 4),
            "mrr": round(sum(rrs) / len(rrs), 4)}
