# Phase 07 retrieval evaluation

## What was measured

Labelled-fixture evaluation of the **production ranking core**
(`backend/app/modules/phase07/knowledge.py:rank_chunks` — BM25 with light
stemming + signed-hashing embedding cosine, reciprocal-rank fusion,
coverage relevance floor), run by
`backend/scripts/phase07_retrieval_eval.py` and asserted in
`backend/tests/test_phase07_ai_assistant.py::test_retrieval_evaluation_fixture`.

Corpus: 12 hand-written chunks (variables, loops, functions, lists,
conditionals, photosynthesis, gravity, fractions, essays, databases,
networks, poetry). Queries: 13 labelled questions with known relevant
chunk(s), plus 1 deliberately unanswerable query ("quantum entanglement
black holes") that must retrieve nothing (insufficient-material behaviour).

## Results (run 2026-12-23, hashing embeddings, no provider configured)

```text
recall@3 = 1.0  MRR = 1.0  (13 labelled queries, 14 total incl. 1 insufficient-material case)
```

Every labelled query ranked a relevant chunk first; the unanswerable
query returned an empty result, so chat answers it with the honest
insufficient-material response and zero citations.

Reproduce:

```bash
cd backend && python -m scripts.phase07_retrieval_eval
```

## Honest limits

- This is a **small synthetic fixture** (12 chunks, 13 queries) with
  vocabulary closely matching the corpus. Recall@3/MRR of 1.0 here does
  **not** imply production retrieval quality on real course material.
- Default embeddings are lexical hashing, **not semantic**: paraphrases
  with no shared vocabulary will miss. The relevance floor deliberately
  trades recall for citation honesty (no stopword/collision citations).
- During development the fixture caught two real defects, both fixed in
  the ranking core: plural/stem mismatch ("functions" vs "function"
  retrieved nothing) and hashing-cosine collisions passing a 0.25 floor
  (floor raised to 0.35; coverage floor set to 0.3 so multi-topic
  questions can cite each topic's chunk).
- With an embedding API configured (`EMBEDDING_*`), cosine becomes
  semantic and this fixture should be re-run plus expanded with real,
  teacher-labelled course questions before any quality claim is made.
- No LLM answer-quality evaluation is claimed: no provider is configured
  in this deployment, and provider paths are verified only with mocked
  transports (success, error, timeout, invented-citation stripping,
  token/latency usage recording).
