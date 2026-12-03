"""LLM-as-a-Judge: um LLM dá nota às respostas do tutor, comparando com o gabarito.

O juiz também erra (inclusive no formato da resposta). Por isso:
- a saída é validada com Pydantic (notas inteiras de 1 a 5, campos obrigatórios);
- se vier JSON inválido, tentamos de novo uma vez; depois disso, erro explícito.
"""

import json
from collections.abc import Callable
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError

JUDGE_PROMPT = Path(__file__).parent.parent.parent / "prompts" / "judge.md"


class JudgeScore(BaseModel):
    fidelity: int = Field(ge=1, le=5)
    correctness: int = Field(ge=1, le=5)
    citation: int = Field(ge=1, le=5)
    justification: str

    @property
    def total(self) -> int:
        return self.fidelity + self.correctness + self.citation


class JudgeError(RuntimeError):
    pass


def build_judge_prompt(item: dict, answer: str, context: str) -> str:
    return JUDGE_PROMPT.read_text(encoding="utf-8").format(
        question=item["question"],
        expected_answer=item["expected_answer"],
        expected_reference=item["expected_reference"] or "nenhuma",
        context=context or "(nenhum trecho recuperado)",
        answer=answer,
    )


def parse_score(raw: str) -> JudgeScore:
    text = raw.strip()
    # alguns modelos embrulham o JSON em ```json ... ```; tiramos a moldura
    if text.startswith("```"):
        text = text.strip("`").removeprefix("json").strip()
    return JudgeScore.model_validate(json.loads(text))


def judge(
    item: dict, answer: str, context: str, generate_json: Callable[[str], str], attempts: int = 2
) -> JudgeScore:
    prompt = build_judge_prompt(item, answer, context)
    last_error: Exception | None = None
    for _ in range(attempts):
        raw = generate_json(prompt)
        try:
            return parse_score(raw)
        except (json.JSONDecodeError, ValidationError) as e:
            last_error = e
    raise JudgeError(f"juiz devolveu saída inválida para a pergunta {item['id']}") from last_error
