"""Avaliação de PoC: quanto custa, quanto demora e (com o juiz) quão bom é.

Para cada pergunta mede, separado:
  - busca (embedding da pergunta + banco vetorial): roda na máquina;
  - LLM (a chamada que escreve a resposta): é onde vai o tempo e o dinheiro;
  - tokens de entrada (prompt + trechos) e de saída (resposta), lidos da própria API.

Custo = tokens × preço por milhão. Os preços vêm do site do provedor e mudam com o tempo:
ficam no .env (PRICE_INPUT_PER_M / PRICE_OUTPUT_PER_M), nunca fixos no código.
"""

import math
import time
from collections.abc import Callable
from dataclasses import dataclass


@dataclass
class Prices:
    input_per_m: float  # US$ por 1 milhão de tokens de entrada
    output_per_m: float  # US$ por 1 milhão de tokens de saída


def percentile(values: list[float], p: float) -> float:
    """Percentil pelo "nearest rank": p95 = o valor abaixo do qual ficam 95% das medidas."""
    if not values:
        raise ValueError("sem medidas")
    ordered = sorted(values)
    return ordered[max(1, math.ceil(p / 100 * len(ordered))) - 1]


def measure(
    items: list[dict],
    retrieve: Callable[[dict], list],
    answer: Callable[[dict, list], str],
    last_usage: Callable[[], tuple[int, int]],
    clock: Callable[[], float] = time.perf_counter,
) -> list[dict]:
    rows = []
    for item in items:
        t0 = clock()
        docs = retrieve(item)
        t1 = clock()
        answer(item, docs)
        t2 = clock()
        tokens_in, tokens_out = last_usage()
        rows.append(
            {
                "id": item["id"],
                "retrieval_s": round(t1 - t0, 3),
                "llm_s": round(t2 - t1, 3),
                "tokens_in": tokens_in,
                "tokens_out": tokens_out,
            }
        )
    return rows


def summarize(rows: list[dict], prices: Prices) -> dict:
    totals = [r["retrieval_s"] + r["llm_s"] for r in rows]
    n = len(rows)
    avg_in = sum(r["tokens_in"] for r in rows) / n
    avg_out = sum(r["tokens_out"] for r in rows) / n
    per_question = (avg_in * prices.input_per_m + avg_out * prices.output_per_m) / 1_000_000
    return {
        "questions": n,
        "p50_total_s": percentile(totals, 50),
        "p95_total_s": percentile(totals, 95),
        "avg_retrieval_s": sum(r["retrieval_s"] for r in rows) / n,
        "avg_llm_s": sum(r["llm_s"] for r in rows) / n,
        "avg_tokens_in": avg_in,
        "avg_tokens_out": avg_out,
        "cost_per_1000_usd": per_question * 1000,
    }
