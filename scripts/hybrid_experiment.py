"""Experimento (2026-12-04): busca híbrida (vetor + palavra-chave) melhora o hit@3?

Palavra-chave: FTS5 do SQLite (BM25), montado em memória a partir do índice. Fusão: RRF
(Reciprocal Rank Fusion, 1 / (60 + posição) somado nas duas listas). Roda só local e
imprime só contagens. Uso:
    python scripts/hybrid_experiment.py vectors-local-public.db
Resultado em document/results/hybrid-2026-12-04.json.
"""

import json
import re
import sqlite3
import sys

from src.embeddings import make_embedder
from src.eval.run_eval import load_questions
from src.paths import EVAL_DIR
from src.retrieval.store import VectorStore

STOPWORDS = set(
    "a o as os de da do das dos e é em um uma que com por para no na nos nas ao à se "
    "qual quais como pode ser são".split()
)


def keyword_index(store: VectorStore) -> tuple[sqlite3.Connection, dict, dict]:
    rows = store._conn.execute(  # noqa: SLF001 (experimento: lê a tabela direto)
        "SELECT chunk_id, document, metadata FROM study_material_v2"
    ).fetchall()
    fts = sqlite3.connect(":memory:")
    fts.execute(
        "CREATE VIRTUAL TABLE f USING fts5(cid UNINDEXED, body, "
        "tokenize='unicode61 remove_diacritics 2')"
    )
    fts.executemany("INSERT INTO f VALUES (?, ?)", [(r[0], r[1]) for r in rows])
    meta = {r[0]: json.loads(r[2]) for r in rows}
    id_by_text = {}
    for chunk_id, text, _ in rows:
        id_by_text.setdefault(text, chunk_id)
    return fts, meta, id_by_text


def keyword_search(fts: sqlite3.Connection, question: str, k: int = 10) -> list[str]:
    words = [w for w in re.findall(r"\w+", question.lower()) if w not in STOPWORDS and len(w) > 2]
    if not words:
        return []
    expr = " OR ".join(f'"{w}"' for w in words)
    sql = "SELECT cid FROM f WHERE f MATCH ? ORDER BY bm25(f) LIMIT ?"
    return [r[0] for r in fts.execute(sql, (expr, k))]


def rrf(*rankings: list[str]) -> list[str]:
    score: dict[str, float] = {}
    for ranking in rankings:
        for position, chunk_id in enumerate(ranking):
            score[chunk_id] = score.get(chunk_id, 0) + 1 / (60 + position)
    return sorted(score, key=lambda c: -score[c])


def main(db: str) -> None:
    embedder, store = make_embedder(), VectorStore(db)
    fts, meta, id_by_text = keyword_index(store)
    items = [q for q in load_questions(EVAL_DIR / "questions.jsonl") if q["expected_reference"]]
    for mode in ("vetor", "híbrida"):
        misses = []
        for q in items:
            found = store.search(embedder.embed_query(q["question"]), k=10)
            vector_ids = [id_by_text[r.text] for r in found]
            ranked = (
                vector_ids
                if mode == "vetor"
                else rrf(vector_ids, keyword_search(fts, q["question"]))
            )
            if not any(meta[c]["reference"] == q["expected_reference"] for c in ranked[:3]):
                misses.append(q["id"])
        print(f"{db} {mode}: hit@3 {len(items) - len(misses)}/{len(items)}, erros {misses}")


if __name__ == "__main__":
    main(sys.argv[1])
