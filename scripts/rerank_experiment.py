"""Experimento (2026-12-04): o reranker do fastembed separa "do material" de "fora do tema"?

Roda só local e imprime só notas (nenhum texto do índice). Uso:
    python scripts/rerank_experiment.py BAAI/bge-reranker-v2-m3-int8 vectors-local.db
Resultado em document/results/rerank-2026-12-04.json: não separou e custou ~9,7 s por pergunta.
"""

import sys
import time

from fastembed.rerank.cross_encoder import TextCrossEncoder

from src.embeddings import make_embedder
from src.eval.run_eval import load_questions
from src.paths import EVAL_DIR
from src.retrieval.store import VectorStore


def main(model: str, db: str) -> None:
    embedder, store, reranker = make_embedder(), VectorStore(db), TextCrossEncoder(model)
    items = load_questions(EVAL_DIR / "questions.jsonl")
    inside = [q for q in items if q["expected_reference"]]
    outside = [q for q in items if not q["expected_reference"]]
    outside += load_questions(EVAL_DIR / "off_topic.jsonl")

    def reranked(question: str) -> list:
        found = store.search(embedder.embed_query(question), k=10)
        scores = reranker.rerank(question, [r.text for r in found])
        return sorted(zip(scores, found, strict=True), key=lambda pair: -pair[0])

    start = time.perf_counter()
    inside_scores, hits = [], 0
    for q in inside:
        ranked = reranked(q["question"])
        inside_scores.append(ranked[0][0])
        hits += any(r.metadata["reference"] == q["expected_reference"] for _, r in ranked[:3])
    outside_scores = [reranked(q["question"])[0][0] for q in outside]
    per_question = (time.perf_counter() - start) / (len(inside) + len(outside))

    print(f"{model}: hit@3 {hits}/{len(inside)}, {per_question:.1f} s por pergunta")
    print("menores notas do material:", sorted(round(s, 2) for s in inside_scores)[:5])
    print("maiores notas de fora:", sorted(round(s, 2) for s in outside_scores)[-5:])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
