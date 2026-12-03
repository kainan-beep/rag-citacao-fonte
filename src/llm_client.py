"""Interface do LLM. O resto do código só conhece LLMClient, nunca o Gemini direto.

Assim, trocar por Claude depois é escrever outra classe com os mesmos 3 métodos.
"""

import logging
import os
import re
import time
from collections.abc import Callable
from typing import Protocol

from dotenv import load_dotenv

log = logging.getLogger(__name__)


class DailyQuotaExceeded(RuntimeError):
    """A cota DIÁRIA acabou: não adianta esperar segundos, só amanhã (ou outro modelo)."""


def _status_code(e: Exception) -> int | None:
    # o SDK do Google põe o código em e.code; o LangChain embrulha o erro e só deixa
    # o código no texto da mensagem ("429 RESOURCE_EXHAUSTED")
    code = getattr(e, "code", None)
    if isinstance(code, int):
        return code
    match = re.search(r"\b(429|503)\b", str(e))
    return int(match.group(1)) if match else None


def retry_on_quota[T](
    call: Callable[[], T], max_tries: int = 6, sleep: Callable[[float], None] | None = None
) -> T:
    """Repete a chamada quando a API falha por motivo passageiro.

    - 429 por minuto: o erro diz quanto esperar ("Please retry in 30.5s"); respeitamos.
    - 429 por dia: falha na hora com DailyQuotaExceeded (esperar horas não faz sentido).
    - 503 (modelo sobrecarregado): espera crescente, 10s, 20s, 40s...
    Qualquer outro erro sobe na hora: não escondemos falhas.
    """
    for attempt in range(1, max_tries + 1):
        try:
            return call()
        except Exception as e:
            code = _status_code(e)
            if code == 429 and "PerDay" in str(e):
                raise DailyQuotaExceeded(
                    "cota diária do Gemini esgotada para este modelo; tente amanhã "
                    "ou configure outro modelo no .env"
                ) from e
            if code not in (429, 503) or attempt == max_tries:
                raise
            if code == 429:
                # Gemini: "retry in 30.5s" · Groq: "try again in 7.5s"
                match = re.search(r"(?:retry|try again) in ([\d.]+)s", str(e))
                wait = float(match.group(1)) + 1 if match else 30.0
            else:
                wait = 10.0 * 2 ** (attempt - 1)
            log.warning(
                "API indisponível (%s); esperando %.0fs (tentativa %d)", code, wait, attempt
            )
            # time.sleep buscado aqui (e não como valor padrão) para os testes poderem trocá-lo
            (sleep or time.sleep)(wait)
    raise AssertionError("inalcançável")


class LLMClient(Protocol):
    # nome do modelo de embedding: se mudar, todos os vetores precisam ser refeitos,
    # porque vetores de modelos diferentes não são comparáveis entre si
    embed_model: str

    def generate(self, prompt: str) -> str: ...

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class GeminiClient:
    def __init__(self) -> None:
        # import aqui dentro: testes que usam um cliente falso não precisam do SDK
        from google import genai

        load_dotenv()
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY não definida. Copie .env.example para .env.")
        self._client = genai.Client(api_key=api_key)
        # nomes de modelo no .env: mudam com o tempo, confira na documentação do Gemini
        self.chat_model = os.environ.get("GEMINI_CHAT_MODEL", "gemini-3.5-flash")
        self.embed_model = os.environ.get("GEMINI_EMBED_MODEL", "gemini-embedding-001")

    def generate(self, prompt: str) -> str:
        from google.genai import types

        response = retry_on_quota(
            lambda: self._client.models.generate_content(
                model=self.chat_model,
                contents=prompt,
                # temperatura 0: resposta mais estável, bom para respostas com citação
                config=types.GenerateContentConfig(temperature=0),
            )
        )
        return response.text or ""

    def generate_json(self, prompt: str) -> str:
        """Como generate, mas pede ao modelo que responda em JSON (usado pelo juiz)."""
        from google.genai import types

        response = retry_on_quota(
            lambda: self._client.models.generate_content(
                model=os.environ.get("GEMINI_JUDGE_MODEL", self.chat_model),
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0, response_mime_type="application/json"
                ),
            )
        )
        return response.text or ""

    def _embed(self, texts: list[str], task_type: str) -> list[list[float]]:
        from google.genai import types

        response = retry_on_quota(
            lambda: self._client.models.embed_content(
                model=self.embed_model,
                contents=texts,
                config=types.EmbedContentConfig(task_type=task_type),
            )
        )
        return [e.values for e in response.embeddings]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        # task_type diferente para documento e para pergunta: o modelo otimiza cada lado
        vectors = []
        for i in range(0, len(texts), 50):  # lotes de 50 para não estourar limite da API
            vectors.extend(self._embed(texts[i : i + 50], "RETRIEVAL_DOCUMENT"))
        return vectors

    def embed_query(self, text: str) -> list[float]:
        return self._embed([text], "RETRIEVAL_QUERY")[0]
