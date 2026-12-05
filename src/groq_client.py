"""Cliente da Groq: roda modelos abertos (gpt-oss, Qwen...) com cota grátis maior que o Gemini.

Usado em dois papéis, sempre com modelos de famílias DIFERENTES:
- juiz do eval (GROQ_JUDGE_MODEL, padrão openai/gpt-oss-120b);
- rag, quando RAG_PROVIDER=groq (GROQ_RAG_MODEL, padrão qwen/qwen3.8-27b).

Limites conferidos nesta conta em 2026-12: 1.000 requisições/dia e 8.000 tokens/min por modelo.
A API segue o formato da OpenAI: o cliente é o de src/openai_compat.py.
"""

import os

import httpx

from src.openai_compat import ChatCompletionsClient, ProviderError

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GroqError = ProviderError  # nome antigo, mantido para quem já importava


class GroqClient(ChatCompletionsClient):
    """O cliente genérico apontado para a Groq (a API segue o formato da OpenAI)."""

    def __init__(
        self, api_key: str, model: str, transport: httpx.BaseTransport | None = None
    ) -> None:
        super().__init__(GROQ_URL, {"Authorization": f"Bearer {api_key}"}, model, "groq", transport)

    @classmethod
    def from_env(cls, model_var: str, default_model: str) -> "GroqClient | None":
        """None se não houver GROQ_API_KEY: quem chama decide o que fazer sem a Groq."""
        key = os.environ.get("GROQ_API_KEY")
        if not key:
            return None
        return cls(key, os.environ.get(model_var, default_model))
