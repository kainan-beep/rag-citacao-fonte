"""Agente corretor: diz se a resposta do aluno está certa e por quê.

Dois modos:
- grade_choice: resposta de uma questão gerada ("B"). Comparação direta com o gabarito: sem
  LLM, sem custo e sem chance de o modelo "achar" que B também serve.
- grade_open: afirmação livre ("acho que o racismo prescreve em 20 anos"). Busca o trecho e
  pede um veredito em JSON validado.

O resultado diz se é acerto ou erro, para o orquestrador registrar na memória.
"""

from collections.abc import Callable
from enum import StrEnum
from pathlib import Path

from langchain_core.retrievers import BaseRetriever
from pydantic import BaseModel

from src.agents.json_call import call_json
from src.agents.quiz import QuizQuestion
from src.ingest.chunkers import display_reference
from src.lc.chain import format_docs

PROMPT_PATH = Path(__file__).parent.parent.parent / "prompts" / "grade.md"


class Verdict(StrEnum):
    CORRECT = "correto"
    PARTIAL = "parcial"
    WRONG = "errado"
    NO_BASIS = "sem_base"


class GradeResult(BaseModel):
    verdict: Verdict
    explanation: str
    reference: str | None = None
    # preenchidos por nós: para a memória e para a citação
    subject: str = ""
    base_reference: str = ""

    @property
    def outcome(self) -> str | None:
        """O que vai para a memória: acerto, erro, ou nada (sem base no material)."""
        if self.verdict == Verdict.CORRECT:
            return "correct"
        if self.verdict in (Verdict.WRONG, Verdict.PARTIAL):
            return "mistake"
        return None


def grade_choice(quiz: QuizQuestion, letter: str) -> GradeResult:
    right = letter.upper() == quiz.correct
    # o rótulo ✅/❌ vem do orquestrador; aqui só o que falta dizer
    head = "" if right else f"A correta é {quiz.correct}. "
    return GradeResult(
        verdict=Verdict.CORRECT if right else Verdict.WRONG,
        explanation=f"{head}{quiz.explanation}",
        reference=quiz.reference,
        subject=quiz.subject,
        base_reference=quiz.base_reference,
    )


def check_grade(g: GradeResult, allowed: dict[str, dict]) -> str | None:
    if g.verdict == Verdict.NO_BASIS:
        return None
    if g.reference not in allowed:
        return f"referência {g.reference!r} não está entre os trechos recuperados"
    return None


def grade_open(
    answer: str, retriever: BaseRetriever, generate_json: Callable[[str], str]
) -> GradeResult:
    docs = retriever.invoke(answer)
    if not docs:
        return GradeResult(
            verdict=Verdict.NO_BASIS,
            explanation="Não encontrei no material um trecho sobre isso para corrigir.",
        )
    allowed = {display_reference(d.metadata): d.metadata for d in docs}
    prompt = PROMPT_PATH.read_text(encoding="utf-8").format(
        answer=answer, context=format_docs(docs)
    )
    g = call_json(prompt, generate_json, GradeResult, check=lambda g: check_grade(g, allowed))
    if g.reference in allowed:
        g.subject = allowed[g.reference]["subject"]
        g.base_reference = allowed[g.reference]["reference"]
    return g
