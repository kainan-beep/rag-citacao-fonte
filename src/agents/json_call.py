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
    """Lê o primeiro objeto JSON do texto, ignorando o que vier em volta.

    Modelos embrulham em ```json (ou ```JSON), escrevem "Aqui está:" antes ou um comentário
    depois. Cada formato desses gastava uma retentativa. O raw_decode lê só o objeto e para.
    """
    start = raw.find("{")
    if start == -1:
        return json.loads(raw)  # sem objeto: deixa o erro do json explicar
    obj, _ = json.JSONDecoder().raw_decode(raw, start)
    return obj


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
