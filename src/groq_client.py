"""Cliente da Groq: roda modelos abertos (gpt-oss, Qwen...) com cota grátis maior que o Gemini.

Usado em dois papéis, sempre com modelos de famílias DIFERENTES:
- juiz do eval (GROQ_JUDGE_MODEL, padrão openai/gpt-oss-120b);
- tutor, quando TUTOR_PROVIDER=groq (GROQ_TUTOR_MODEL, padrão qwen/qwen3.8-27b).

Limites conferidos nesta conta em 2026-12: 1.000 requisições/dia e 8.000 tokens/min por modelo.
A API segue o formato da OpenAI (/chat/completions), então basta o httpx.
"""

import os

import httpx
from langchain_core.prompt_values import PromptValue
from langchain_core.runnables import Runnable, RunnableLambda

from src.llm_client import retry_on_quota

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


class GroqError(RuntimeError):
    def __init__(self, code: int, body: str) -> None:
        super().__init__(f"Groq respondeu {code}: {body}")
        self.code = code


class GroqClient:
    def __init__(
        self,
        api_key: str,
        model: str,
        transport: httpx.BaseTransport | None = None,  # nos testes: resposta simulada
    ) -> None:
        self.model = model
        # (tokens de entrada, tokens de saída) da última chamada: base do custo na PoC
        self.last_usage = (0, 0)
        self._http = httpx.Client(
            headers={"Authorization": f"Bearer {api_key}"}, timeout=120, transport=transport
        )

    @classmethod
    def from_env(cls, model_var: str, default_model: str) -> "GroqClient | None":
        """None se não houver GROQ_API_KEY: quem chama decide o que fazer sem a Groq."""
        key = os.environ.get("GROQ_API_KEY")
        if not key:
            return None
        return cls(key, os.environ.get(model_var, default_model))

    def _post(self, prompt: str, json_mode: bool) -> str:
        body = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0,
        }
        if json_mode:
            # modo JSON: o modelo é obrigado a devolver um JSON válido
            body["response_format"] = {"type": "json_object"}
        response = self._http.post(GROQ_URL, json=body)
        if response.status_code >= 400:
            # leva o código e o corpo da resposta: é no corpo que a Groq diz quanto esperar
            # ("Please try again in 7.5s"), e retry_on_quota usa as duas informações
            raise GroqError(response.status_code, response.text[:500])
        data = response.json()
        usage = data.get("usage") or {}
        self.last_usage = (usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0))
        return data["choices"][0]["message"]["content"] or ""

    def generate(self, prompt: str) -> str:
        return retry_on_quota(lambda: self._post(prompt, json_mode=False))

    def generate_json(self, prompt: str) -> str:
        return retry_on_quota(lambda: self._post(prompt, json_mode=True))

    def as_runnable(self) -> Runnable:
        """Peça do LangChain: recebe o prompt montado pelo ChatPromptTemplate e devolve texto.
        Assim a cadeia `prompt | llm | parser` funciona igual com Gemini ou Groq."""
        return RunnableLambda(lambda prompt_value: self.generate(_to_text(prompt_value)))


def _to_text(prompt_value: PromptValue | str) -> str:
    return prompt_value if isinstance(prompt_value, str) else prompt_value.to_string()
