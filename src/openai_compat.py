"""Cliente do formato /chat/completions da OpenAI, usado por vários provedores.

OpenAI, Azure OpenAI e Groq falam o mesmo formato: muda só a URL e o cabeçalho da chave.
Por isso um cliente só (httpx puro, sem SDK novo), configurado por provedor:

| Provedor | URL                                                            | Chave      |
|----------|----------------------------------------------------------------|------------|
| openai   | https://api.openai.com/v1/chat/completions                     | Bearer     |
| azure    | {endpoint}/openai/deployments/{deployment}/chat/completions?api-version=... | api-key |
| groq     | https://api.groq.com/openai/v1/chat/completions                | Bearer     |

Nome de modelo e versão de API nunca têm padrão inventado aqui: vêm do .env, e faltando,
o erro diz qual variável configurar.
"""

import os

import httpx
from langchain_core.prompt_values import PromptValue
from langchain_core.runnables import Runnable, RunnableLambda

from src.llm_client import retry_on_quota

OPENAI_URL = "https://api.openai.com/v1/chat/completions"


class ProviderError(RuntimeError):
    def __init__(self, provider: str, code: int, body: str) -> None:
        super().__init__(f"{provider} respondeu {code}: {body}")
        self.code = code  # retry_on_quota usa: 429/503 esperam, o resto falha na hora


class ChatCompletionsClient:
    def __init__(
        self,
        url: str,
        headers: dict[str, str],
        model: str,
        provider: str,
        transport: httpx.BaseTransport | None = None,  # nos testes: resposta simulada
    ) -> None:
        self.url = url
        self.model = model
        self.provider = provider
        # (tokens de entrada, tokens de saída) da última chamada: base do custo na PoC
        self.last_usage = (0, 0)
        self._http = httpx.Client(headers=headers, timeout=120, transport=transport)

    @property
    def name(self) -> str:
        return f"{self.provider}:{self.model}"

    def _post(self, prompt: str, json_mode: bool) -> str:
        body = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0,
        }
        if json_mode:
            # modo JSON: o modelo é obrigado a devolver um JSON válido
            body["response_format"] = {"type": "json_object"}
        response = self._http.post(self.url, json=body)
        if response.status_code >= 400:
            # o corpo diz quanto esperar ("try again in 7.5s"); retry_on_quota lê os dois
            raise ProviderError(self.provider, response.status_code, response.text[:500])
        data = response.json()
        usage = data.get("usage") or {}
        self.last_usage = (usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0))
        return data["choices"][0]["message"]["content"] or ""

    def generate(self, prompt: str) -> str:
        return retry_on_quota(lambda: self._post(prompt, json_mode=False))

    def generate_json(self, prompt: str) -> str:
        return retry_on_quota(lambda: self._post(prompt, json_mode=True))

    def as_runnable(self) -> Runnable:
        """Peça do LangChain: recebe o prompt do ChatPromptTemplate e devolve texto.
        A cadeia `prompt | llm | parser` funciona igual com qualquer provedor."""
        return RunnableLambda(lambda prompt_value: self.generate(_to_text(prompt_value)))


def _to_text(prompt_value: PromptValue | str) -> str:
    return prompt_value if isinstance(prompt_value, str) else prompt_value.to_string()


def _require(*names: str) -> list[str]:
    missing = [n for n in names if not os.environ.get(n)]
    if missing:
        raise RuntimeError(f"configure no .env: {', '.join(missing)}")
    return [os.environ[n] for n in names]


def client_from_env(
    provider: str, transport: httpx.BaseTransport | None = None
) -> ChatCompletionsClient:
    """RAG_PROVIDER=openai ou azure → cliente pronto, a partir do .env."""
    if provider == "openai":
        key, model = _require("OPENAI_API_KEY", "OPENAI_MODEL")
        return ChatCompletionsClient(
            OPENAI_URL, {"Authorization": f"Bearer {key}"}, model, "openai", transport
        )
    if provider == "azure":
        key, endpoint, deployment, version = _require(
            "AZURE_OPENAI_API_KEY",
            "AZURE_OPENAI_ENDPOINT",
            "AZURE_OPENAI_DEPLOYMENT",
            "AZURE_OPENAI_API_VERSION",
        )
        url = (
            f"{endpoint.rstrip('/')}/openai/deployments/{deployment}/chat/completions"
            f"?api-version={version}"
        )
        return ChatCompletionsClient(url, {"api-key": key}, deployment, "azure", transport)
    raise ValueError(f"provedor desconhecido: {provider}")
