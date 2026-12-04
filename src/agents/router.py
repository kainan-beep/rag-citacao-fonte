"""Roteador: decide qual agente atende cada mensagem.

Duas camadas, da mais barata para a mais cara:
1. Atalho sem LLM: se há questão pendente e o aluno manda só uma letra ("B", "letra c"),
   é resposta de questão. Regra simples, de graça, sem chance de erro de interpretação.
2. LLM com saída JSON validada para todo o resto, recebendo o CONTEXTO da conversa
   (a questão pendente e o último assunto). Sem contexto, "faz outra" não sabe outra do quê,
   e "acho que é a C, porque..." não era reconhecido como resposta da questão (revisão da
   etapa 6, ver docs/journey.md).
"""

import re
from collections.abc import Callable
from enum import StrEnum
from pathlib import Path
from typing import Literal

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
    # letra que responde a questão pendente (pelo atalho ou extraída pelo LLM)
    choice: Literal["A", "B", "C", "D", "E"] | None = None
    # dúvida sobre a questão pendente ("por que a B está errada?")
    about_quiz: bool = False
    via: str = "llm"  # "atalho", "llm" ou "padrão": como a decisão foi tomada


def quiz_choice(message: str) -> str | None:
    match = LETTER_RE.match(message)
    return match.group(1).upper() if match else None


def route(
    message: str,
    generate_json: Callable[[str], str],
    pending_quiz: str | None = None,
    last_topic: str | None = None,
) -> RouteDecision:
    """`pending_quiz`: enunciado da questão pendente (ou None). `last_topic`: último assunto."""
    if pending_quiz and (letter := quiz_choice(message)):
        return RouteDecision(
            intent=Intent.GRADE, topic="questão pendente", choice=letter, via="atalho"
        )
    prompt = PROMPT_PATH.read_text(encoding="utf-8").format(
        message=message,
        pending=pending_quiz[:300] if pending_quiz else "nenhuma",
        last_topic=last_topic or "nenhum",
    )
    try:
        decision = call_json(prompt, generate_json, RouteDecision)
    except AgentError:
        # roteador quebrado não pode derrubar o tutor: explicar é o caminho mais seguro
        return RouteDecision(intent=Intent.EXPLAIN, topic=message[:80], via="padrão")
    if not pending_quiz:
        # sem questão pendente, letra e "sobre a questão" não fazem sentido: o modelo errou
        decision.choice, decision.about_quiz = None, False
    return decision
