"""Medição em escala, só com busca (sem LLM): nada do índice sai da máquina.

Pergunta respondida: as perguntas públicas do eval continuam achando o trecho certo quando o
índice ganha milhares de pedaços de outro material (os PDFs privados de estudo)? E o limite do
"não sei", calibrado com 28 pedaços, ainda barra as perguntas fora do tema?

O resultado guarda só números agregados: nenhum trecho, nome de arquivo ou referência privada.
"""

import time
from collections.abc import Callable

from src.eval.poc import percentile
from src.retrieval.store import SearchResult

PRIVATE_PREFIX = "private/"


def _rate(values: list[bool]) -> float:
    return round(sum(values) / len(values), 3) if values else 0.0


def measure_scale(
    items: list[dict],
    off_topic: list[dict],
    search: Callable[[str], list[SearchResult]],
    limit: float,
    k: int = 3,
    clock: Callable[[], float] | None = None,
) -> dict:
    clock = clock or time.perf_counter
    latencies: list[float] = []

    def timed(question: str) -> list[SearchResult]:
        start = clock()
        found = search(question)[:k]
        latencies.append(clock() - start)
        return found

    inside = [i for i in items if i["expected_reference"]]
    outside = [i for i in items if not i["expected_reference"]] + list(off_topic)

    hits, false_not_found, private_seen = [], 0, []
    for item in inside:
        found = timed(item["question"])
        accepted = [r for r in found if r.distance <= limit]
        if not accepted:
            false_not_found += 1
        hits.append(
            any(r.metadata.get("reference") == item["expected_reference"] for r in accepted)
        )
        private_seen.append(
            any(r.metadata.get("source", "").startswith(PRIVATE_PREFIX) for r in found)
        )

    rejected = []
    for item in outside:
        found = timed(item["question"])
        rejected.append(not found or found[0].distance > limit)

    return {
        "questions_in_material": len(inside),
        "hit_at_3": _rate(hits),
        "false_not_found": false_not_found,
        "off_topic_questions": len(outside),
        "off_topic_rejected": _rate(rejected),
        "private_in_top_3": _rate(private_seen),
        "p50_search_ms": round(percentile(latencies, 50) * 1000, 1),
        "p95_search_ms": round(percentile(latencies, 95) * 1000, 1),
    }
