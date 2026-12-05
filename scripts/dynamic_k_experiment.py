"""Calibração do k dinâmico: quantos trechos mandar ao LLM (janela relativa ao melhor).

Só busca, sem LLM. Usa as perguntas do eval que têm resposta no material e mede, para cada
(teto de trechos, janela): referência certa no contexto, a resposta das perguntas do Art. 5º
no contexto (o artigo é dividido em partes, e acertar o artigo não basta) e trechos por
pergunta (custo). Grava só números agregados.

Rodar:  python -I scripts/dynamic_k_experiment.py vectors-local-public.db 0.184 <saida.json>
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.embeddings import make_embedder  # noqa: E402
from src.retrieval.store import VectorStore  # noqa: E402

# trecho da resposta esperada que só existe na parte certa do Art. 5º
ART5_NEEDLES = {
    5: "durante o dia",
    6: "imprescritível",
    7: "prisão civil",
    9: "coletivo",
    10: "proteção dos dados",
}


def measure(cache, items, limit, kmax=None, window=None):
    hit = answer = chunks = 0
    for item in items:
        results = cache[item["id"]]
        if not results or results[0].distance > limit:
            continue
        if window is None:  # comportamento antigo: k=3 e corte absoluto
            accepted = [r for r in results[:3] if r.distance <= limit]
        else:
            cutoff = results[0].distance + window + 1e-9
            accepted = [r for r in results[:kmax] if r.distance <= cutoff]
        chunks += len(accepted)
        hit += any(r.metadata["reference"] == item["expected_reference"] for r in accepted)
        needle = ART5_NEEDLES.get(item["id"])
        if needle:
            answer += any(needle.lower() in r.text.lower() for r in accepted)
    return {"hit": hit, "art5_answer": answer, "chunks_per_question": round(chunks / len(items), 2)}


def main(db: str, limit: float, out: str) -> None:
    lines = (ROOT / "config/eval/questions.jsonl").read_text(encoding="utf-8").splitlines()
    items = [i for i in map(json.loads, lines) if i["expected_reference"]]
    embedder, store = make_embedder(), VectorStore(db)
    cache = {i["id"]: store.search(embedder.embed_query(i["question"]), k=10) for i in items}
    report = {
        "questions": len(items),
        "art5_questions": len(ART5_NEEDLES),
        "limit": limit,
        "baseline_k3": measure(cache, items, limit),
        "grid": [
            {"kmax": kmax, "window": w, **measure(cache, items, limit, kmax, w)}
            for kmax in (4, 5, 6, 8)
            for w in (0.005, 0.01, 0.015, 0.02, 0.03)
        ],
    }
    Path(out).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report["baseline_k3"]), [g for g in report["grid"] if g["kmax"] == 5])


if __name__ == "__main__":
    main(sys.argv[1], float(sys.argv[2]), sys.argv[3])
