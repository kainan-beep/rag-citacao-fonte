"""Testes da medição da PoC: latência, tokens e custo, com relógio e LLM falsos."""

import pytest

from src.eval.poc import Prices, measure, percentile, summarize


def test_percentile_uses_nearest_rank():
    assert percentile([5.0, 1.0, 3.0, 2.0, 4.0], 50) == 3.0
    assert percentile([1.0, 2.0, 3.0, 10.0], 95) == 10.0
    with pytest.raises(ValueError):
        percentile([], 50)


def test_measure_splits_retrieval_and_llm_time_and_reads_tokens():
    ticks = iter([0.0, 0.2, 1.7])  # busca: 0,2 s · LLM: 1,5 s
    usage = {"value": (0, 0)}

    def retrieve(item):
        return ["trecho"]

    def answer(item, docs):
        usage["value"] = (1000, 200)
        return "resposta"

    rows = measure(
        [{"id": 1, "question": "q"}],
        retrieve,
        answer,
        lambda: usage["value"],
        clock=lambda: next(ticks),
    )
    assert rows == [
        {"id": 1, "retrieval_s": 0.2, "llm_s": 1.5, "tokens_in": 1000, "tokens_out": 200}
    ]


def test_summary_estimates_cost_of_a_thousand_questions():
    rows = [
        {"id": i, "retrieval_s": 0.1, "llm_s": s, "tokens_in": 1000, "tokens_out": 200}
        for i, s in enumerate([1.0, 2.0, 3.0, 4.0])
    ]
    # US$ por 1 milhão de tokens: entrada 0,10, saída 0,40
    summary = summarize(rows, Prices(input_per_m=0.10, output_per_m=0.40))
    # por pergunta: 1000*0,10/1e6 + 200*0,40/1e6 = 0,0001 + 0,00008 = 0,00018
    assert summary["cost_per_1000_usd"] == pytest.approx(0.18)
    assert summary["avg_tokens_in"] == 1000
    assert summary["p50_total_s"] == pytest.approx(2.1)
    assert summary["p95_total_s"] == pytest.approx(4.1)
