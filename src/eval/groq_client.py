"""Juiz na Groq: um modelo de OUTRA família avalia as respostas do Gemini.

Por que outro provedor para o juiz?
- Viés: um modelo dando nota para as próprias respostas tende a ser generoso.
- Cota: a Groq tem um limite diário bem maior que o Gemini gratuito (conferido em 2026-12:
  1.000 requisições/dia e 8.000 tokens/min para o gpt-oss-120b nesta conta).

A API da Groq segue o formato da OpenAI (/chat/completions), então basta o httpx.
"""

import os

import httpx

from src.llm_client import retry_on_quota

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


class GroqError(RuntimeError):
    def __init__(self, code: int, body: str) -> None:
        super().__init__(f"Groq respondeu {code}: {body}")
        self.code = code


class GroqJudgeClient:
    def __init__(
        self,
        api_key: str,
        model: str = "openai/gpt-oss-120b",
        transport: httpx.BaseTransport | None = None,  # nos testes: resposta simulada
    ) -> None:
        self.model = model
        self._http = httpx.Client(
            headers={"Authorization": f"Bearer {api_key}"}, timeout=120, transport=transport
        )

    @classmethod
    def from_env(cls) -> "GroqJudgeClient | None":
        """None se não houver GROQ_API_KEY: aí o juiz volta a ser o Gemini."""
        key = os.environ.get("GROQ_API_KEY")
        if not key:
            return None
        return cls(key, os.environ.get("GROQ_JUDGE_MODEL", "openai/gpt-oss-120b"))

    def _post(self, prompt: str) -> str:
        response = self._http.post(
            GROQ_URL,
            json={
                "model": self.model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0,
                # modo JSON: o modelo é obrigado a devolver um JSON válido
                "response_format": {"type": "json_object"},
            },
        )
        if response.status_code >= 400:
            # leva o código e o corpo da resposta: é no corpo que a Groq diz quanto esperar
            # ("Please try again in 7.5s"), e retry_on_quota usa as duas informações
            raise GroqError(response.status_code, response.text[:500])
        return response.json()["choices"][0]["message"]["content"] or ""

    def generate_json(self, prompt: str) -> str:
        return retry_on_quota(lambda: self._post(prompt))
