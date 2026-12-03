"""Roteador: decide qual agente atende cada mensagem.

Duas camadas, da mais barata para a mais cara:
1. Atalho sem LLM: se há questão pendente e o aluno manda só uma letra ("B", "letra c"),
   é resposta de questão. Regra simples, de graça, sem chance de erro de interpretação.
2. LLM com saída JSON validada para todo o resto.
"""

import re
from collections.abc import Callable
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, Field

from src.agents.json_call import AgentError, call_json

PROMPT_PATH = Path(__file__).parent.parent.parent / "prompts" / "router.md"
# "B", "b)", "letra C", "  (d)  ", "resposta: e"
LETTER_RE = re.compile(r"^\s*(?:resposta\s*:?\s*|letra\s+)?\(?([a-eA-E])\)?\s*[.)]?\s*$")


class Intent(StrEnum):
    EXPLAIN = "explicar"
    QUIZ = "gerar_questao"
    GRADE = "corrigir"


class RouteDecision(BaseModel):
    intent: Intent
    topic: str = Field(min_length=1)
    student_answer: str | None = None
    # resposta de múltipla escolha detectada pelo atalho (sem LLM)
    choice: str | None = None
    via: str = "llm"  # "atalho" ou "llm": transparência sobre como a decisão foi tomada


def quiz_choice(message: str) -> str | None:
    match = LETTER_RE.match(message)
    return match.group(1).upper() if match else None


def route(
    message: str, generate_json: Callable[[str], str], pending_quiz: bool = False
) -> RouteDecision:
    if pending_quiz and (letter := quiz_choice(message)):
        return RouteDecision(
            intent=Intent.GRADE, topic="questão pendente", choice=letter, via="atalho"
        )
    prompt = PROMPT_PATH.read_text(encoding="utf-8").format(message=message)
    try:
        return call_json(prompt, generate_json, RouteDecision)
    except AgentError:
        # roteador quebrado não pode derrubar o tutor: explicar é o caminho mais seguro
        return RouteDecision(intent=Intent.EXPLAIN, topic=message[:80], via="padrão")
