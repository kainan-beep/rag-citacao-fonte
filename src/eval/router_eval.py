"""Avaliação do roteador: cada frase de eval/router_cases.jsonl vai para o agente certo?

Não precisa de juiz: a resposta certa é uma das 3 intenções, então a comparação é exata.
"""

import json
from collections.abc import Callable
from pathlib import Path

from src.agents.router import route


def load_cases(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def evaluate_router(cases: list[dict], generate_json: Callable[[str], str]) -> list[dict]:
    rows = []
    for case in cases:
        decision = route(case["message"], generate_json)
        rows.append(
            {
                "message": case["message"],
                "expected": case["intent"],
                "got": decision.intent.value,
                "via": decision.via,
                "ok": decision.intent.value == case["intent"],
            }
        )
    return rows


def accuracy(rows: list[dict]) -> tuple[int, int]:
    return sum(r["ok"] for r in rows), len(rows)
