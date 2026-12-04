"""Avaliação do roteador: cada frase de eval/router_cases.jsonl vai para o agente certo?

Não precisa de juiz: a resposta certa é conhecida, então a comparação é exata.

Cada caso pode trazer:
- "pending" / "last_topic": o contexto da conversa (questão pendente, último assunto);
- "intent": a intenção esperada, ou uma lista quando mais de uma é aceitável;
- "choice", "about_quiz", "topic_contains": o que mais precisa vir certo.
"""

import json
from collections.abc import Callable
from pathlib import Path

from src.agents.router import RouteDecision, route


def load_cases(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def problems(case: dict, d: RouteDecision) -> list[str]:
    expected = case["intent"] if isinstance(case["intent"], list) else [case["intent"]]
    found = []
    if d.intent.value not in expected:
        found.append(f"intenção {d.intent.value} (esperado {'/'.join(expected)})")
    if "choice" in case and d.choice != case["choice"]:
        found.append(f"letra {d.choice} (esperado {case['choice']})")
    if "about_quiz" in case and d.about_quiz != case["about_quiz"]:
        found.append(f"about_quiz {d.about_quiz}")
    if "topic_contains" in case and case["topic_contains"].lower() not in d.topic.lower():
        found.append(f"assunto {d.topic!r} (deveria conter {case['topic_contains']!r})")
    return found


def evaluate_router(cases: list[dict], generate_json: Callable[[str], str]) -> list[dict]:
    rows = []
    for case in cases:
        d = route(
            case["message"],
            generate_json,
            pending_quiz=case.get("pending"),
            last_topic=case.get("last_topic"),
        )
        issues = problems(case, d)
        rows.append(
            {
                "message": case["message"],
                "context": bool(case.get("pending") or case.get("last_topic")),
                "expected": case["intent"],
                "got": d.intent.value,
                "via": d.via,
                "ok": not issues,
                "issues": issues,
            }
        )
    return rows


def accuracy(rows: list[dict]) -> tuple[int, int]:
    return sum(r["ok"] for r in rows), len(rows)
