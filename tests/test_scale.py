"""Medição em escala: a busca continua acertando quando o índice cresce com material privado?

Só busca, sem LLM: nada sai da máquina. O resultado guarda só números agregados.
"""

from src.eval.scale import measure_scale
from src.retrieval.store import SearchResult

ITEMS = [
    {"question": "poderes", "subject": "direito", "expected_reference": "Art. 2º"},
    {"question": "crase", "subject": "portugues", "expected_reference": "## Crase"},
    {"question": "copa", "subject": "fora-do-material", "expected_reference": None},
]
OFF_TOPIC = [{"question": "bolo"}]


def hit(ref, dist, source="cf.txt"):
    return SearchResult("texto", {"reference": ref, "source": source}, dist)


RESULTS = {
    # acerta, mas um pedaço privado aparece em 1º lugar
    "poderes": [hit("p. 3", 0.10, "private/a.pdf"), hit("Art. 2º", 0.12)],
    # a referência certa existe, mas está acima do limite: vira "não sei" indevido
    "crase": [hit("## Crase", 0.30)],
    "copa": [hit("p. 9", 0.25, "private/b.pdf")],
    # pergunta fora do tema que caiu perto de um PDF privado: passaria como "do material"
    "bolo": [hit("p. 1", 0.15, "private/c.pdf")],
}


def test_measure_scale_counts_hits_false_not_found_and_leaks():
    ticks = iter(range(100))
    summary = measure_scale(
        ITEMS, OFF_TOPIC, lambda q: RESULTS[q], limit=0.2, clock=lambda: next(ticks) / 1000
    )

    assert summary["questions_in_material"] == 2
    assert summary["hit_at_3"] == 0.5  # "poderes" acerta; "crase" fica acima do limite
    assert summary["false_not_found"] == 1
    assert summary["off_topic_questions"] == 2  # "copa" (sem referência) + "bolo"
    assert summary["off_topic_rejected"] == 0.5  # "copa" a 0,25 é barrada; "bolo" a 0,15 passa
    assert summary["private_in_top_3"] == 0.5  # 1 das 2 perguntas do material viu um PDF privado
    assert summary["p50_search_ms"] == 1.0
