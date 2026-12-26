"""Labelled-fixture retrieval evaluation for Phase 07 (recall@k / MRR).

Runs the exact production ranking core (knowledge.rank_chunks: BM25 +
hashing-embedding cosine, RRF, relevance floor) over a small hand-labelled
corpus. This measures lexical retrieval on synthetic fixture text only —
it is NOT a semantic-quality claim. Run:
  python -m scripts.phase07_retrieval_eval
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/phase07-eval.db")
os.environ.setdefault("JWT_SECRET", "eval-only-secret-0123456789")

from app.modules.ai.embeddings.providers import HashingEmbeddingProvider  # noqa: E402
from app.modules.phase07.knowledge import rank_chunks  # noqa: E402

CORPUS = [
    ("variables", "A variable is a name bound to a value. Assignment uses a "
                  "single equals sign and Python infers the type of the value."),
    ("loops", "A for loop repeats over a sequence. range(5) produces the "
              "numbers 0 to 4 and indentation defines the loop body block."),
    ("functions", "A function groups reusable code with def. Parameters are "
                  "inputs and return sends a value back to the caller."),
    ("lists", "Lists hold ordered items in square brackets. Indexing starts "
              "at 0 and append adds an item to the end of the list."),
    ("conditionals", "An if statement runs a block only when its condition "
                     "is true. elif and else cover the other branches."),
    ("photosynthesis", "Photosynthesis is how plants convert sunlight, "
                       "water and carbon dioxide into glucose and oxygen."),
    ("gravity", "Gravity is the attraction between masses. On Earth it "
                "accelerates falling objects at about 9.8 metres per second "
                "squared."),
    ("fractions", "A fraction has a numerator above the line and a "
                  "denominator below it. Equivalent fractions name the same "
                  "amount."),
    ("essays", "An essay introduction states the thesis. Body paragraphs "
               "develop one argument each with evidence and analysis."),
    ("databases", "A database table stores rows and columns. A primary key "
                  "uniquely identifies each row in the table."),
    ("networks", "A network connects computers so they can share data. "
                 "Packets travel between hosts using IP addresses."),
    ("poetry", "A metaphor describes one thing as another. Rhyme scheme is "
               "the pattern of end sounds in a poem."),
]

QUERIES = [
    ("What is a variable and assignment?", {"variables"}),
    ("How does a for loop use range?", {"loops"}),
    ("How do functions return values?", {"functions"}),
    ("How does list indexing and append work?", {"lists"}),
    ("When does an if statement run its block?", {"conditionals"}),
    ("What is photosynthesis in plants?", {"photosynthesis"}),
    ("What is gravity and falling acceleration?", {"gravity"}),
    ("What are numerator and denominator in fractions?", {"fractions"}),
    ("What does an essay introduction contain?", {"essays"}),
    ("What is a primary key in a database table?", {"databases"}),
    ("How do packets travel in a network?", {"networks"}),
    ("What is a metaphor in poetry?", {"poetry"}),
    ("Explain loops and functions together", {"loops", "functions"}),
    ("quantum entanglement black holes", set()),  # insufficient material
]


def evaluate(k: int = 3) -> dict:
    embedder = HashingEmbeddingProvider()
    texts = [text for _label, text in CORPUS]
    labels = [label for label, _text in CORPUS]
    embeddings = [embedder.embed(t) for t in texts]
    recalls, reciprocal_ranks, rows = [], [], []
    for query, relevant in QUERIES:
        ranked = rank_chunks(query, texts, embeddings,
                             embedding_model=embedder.model, top_k=k)
        got = [labels[i] for i, _rel in ranked]
        if relevant:
            recalls.append(len(relevant & set(got)) / len(relevant))
            rr = 0.0
            for rank, label in enumerate(got, start=1):
                if label in relevant:
                    rr = 1.0 / rank
                    break
            reciprocal_ranks.append(rr)
        rows.append({"query": query, "relevant": sorted(relevant),
                     "retrieved": got})
    return {"k": k, "queries": len(QUERIES),
            "labelled_queries": len(recalls),
            "recall_at_k": round(sum(recalls) / len(recalls), 4),
            "mrr": round(sum(reciprocal_ranks) / len(reciprocal_ranks), 4),
            "rows": rows}


if __name__ == "__main__":
    result = evaluate()
    print(f"recall@{result['k']} = {result['recall_at_k']}  "
          f"MRR = {result['mrr']}  "
          f"({result['labelled_queries']} labelled queries, "
          f"{result['queries']} total incl. 1 insufficient-material case)")
    for row in result["rows"]:
        print(f"  {row['query']!r} -> {row['retrieved']} "
              f"(relevant: {row['relevant']})")
