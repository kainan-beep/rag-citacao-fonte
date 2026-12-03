"""Chamar um LLM e receber um objeto validado, não um texto qualquer.

"Modo JSON" garante JSON bem formado, não JSON certo: o modelo pode esquecer um campo,
inventar um valor fora da lista ou mandar 4 alternativas em vez de 5. Por isso toda saída
passa por um modelo Pydantic. Se falhar, tenta mais uma vez; depois disso, erro explícito.
"""

import json
from collections.abc import Callable

from pydantic import BaseModel, ValidationError


class AgentError(RuntimeError):
    pass


def parse_json(raw: str) -> dict:
    text = raw.strip()
    if text.startswith("```"):  # alguns modelos embrulham em ```json ... ```
        text = text.strip("`").removeprefix("json").strip()
    return json.loads(text)


def call_json[M: BaseModel](
    prompt: str,
    generate_json: Callable[[str], str],
    model: type[M],
    attempts: int = 2,
    check: Callable[[M], str | None] | None = None,
) -> M:
    """`check` faz validações que dependem do contexto (ex.: a referência citada foi mesmo
    recuperada?). Devolve uma mensagem de erro, ou None se estiver tudo certo."""
    last_error = ""
    for _ in range(attempts):
        try:
            result = model.model_validate(parse_json(generate_json(prompt)))
        except (json.JSONDecodeError, ValidationError) as e:
            last_error = str(e)[:300]
            continue
        problem = check(result) if check else None
        if problem is None:
            return result
        last_error = problem
    raise AgentError(f"{model.__name__}: saída inválida do LLM ({last_error})")
