"""Agente gerador de questões: uma questão de múltipla escolha, com gabarito, a partir do material.

Usa o mesmo retriever do explicador: a questão nasce dos trechos recuperados, não do
conhecimento do modelo. A validação recusa questões fora do formato e com fonte inventada.
"""

from collections.abc import Callable
from pathlib import Path

from langchain_core.retrievers import BaseRetriever
from pydantic import BaseModel, Field

from src.agents.json_call import AgentError, call_json
from src.ingest.chunkers import display_reference
from src.lc.chain import format_docs

PROMPT_PATH = Path(__file__).parent.parent.parent / "prompts" / "quiz.md"
LETTERS = ("A", "B", "C", "D", "E")


class QuizQuestion(BaseModel):
    statement: str = Field(min_length=10)
    options: dict[str, str]
    correct: str
    explanation: str = Field(min_length=5)
    reference: str
    # preenchidos por nós (não pelo LLM), a partir do trecho que a questão citou
    subject: str = ""
    base_reference: str = ""  # "Art. 5º" (sem o trecho): é o que vai para a memória
    source: str = ""

    def render(self) -> str:
        lines = [self.statement, ""]
        lines += [f"{letter}) {self.options[letter]}" for letter in LETTERS]
        return "\n".join(lines)


def check_question(q: QuizQuestion, allowed: dict[str, dict]) -> str | None:
    if sorted(q.options) != list(LETTERS):
        return f"alternativas devem ser A–E, vieram {sorted(q.options)}"
    if q.correct not in LETTERS:
        return f"gabarito inválido: {q.correct!r}"
    if len({v.strip().lower() for v in q.options.values()}) < 5:
        return "alternativas repetidas"
    if q.reference not in allowed:
        return f"referência {q.reference!r} não está entre os trechos recuperados"
    return None


def generate_quiz(
    topic: str,
    retriever: BaseRetriever,
    generate_json: Callable[[str], str],
    avoid: list[str] | None = None,
) -> QuizQuestion:
    """`avoid`: enunciados já feitos nesta conversa. Sem isso, com temperatura 0 e os mesmos
    trechos, "faz outra" devolvia a mesma questão (achado na revisão do roteador)."""
    docs = retriever.invoke(topic)
    if not docs:
        raise AgentError(f"não encontrei material sobre {topic!r} para criar uma questão")
    allowed = {display_reference(d.metadata): d.metadata for d in docs}
    prompt = PROMPT_PATH.read_text(encoding="utf-8").format(
        topic=topic,
        context=format_docs(docs),
        avoid="\n".join(f"- {s}" for s in avoid) if avoid else "(nenhuma)",
    )
    q = call_json(prompt, generate_json, QuizQuestion, check=lambda q: check_question(q, allowed))
    meta = allowed[q.reference]
    q.subject, q.base_reference, q.source = meta["subject"], meta["reference"], meta["source"]
    return q
