import json

import httpx
import pytest

from src.lc import chain
from src.openai_compat import ChatCompletionsClient, ProviderError, client_from_env

REPLY = {"choices": [{"message": {"content": "ok"}}], "usage": {"prompt_tokens": 3}}


def recorder(seen):
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=REPLY)

    return httpx.MockTransport(handler)


def test_openai_uses_bearer_and_model_in_body(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-falsa")
    monkeypatch.setenv("OPENAI_MODEL", "modelo-x")
    seen = []
    client = client_from_env("openai", transport=recorder(seen))
    assert client.generate_json("oi") == "ok"
    req = seen[0]
    assert str(req.url) == "https://api.openai.com/v1/chat/completions"
    assert req.headers["authorization"] == "Bearer sk-falsa"
    body = json.loads(req.content)
    assert body["model"] == "modelo-x" and body["response_format"] == {"type": "json_object"}
    assert client.name == "openai:modelo-x"


def test_azure_uses_deployment_url_and_api_key_header(monkeypatch):
    # Azure: o modelo é o "deployment" na URL, a versão vai na query e a chave em "api-key"
    monkeypatch.setenv("AZURE_OPENAI_API_KEY", "az-falsa")
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://meu-recurso.openai.azure.com/")
    monkeypatch.setenv("AZURE_OPENAI_DEPLOYMENT", "rag-dep")
    monkeypatch.setenv("AZURE_OPENAI_API_VERSION", "2024-10-21")
    seen = []
    client = client_from_env("azure", transport=recorder(seen))
    client.generate("oi")
    req = seen[0]
    assert str(req.url) == (
        "https://meu-recurso.openai.azure.com/openai/deployments/rag-dep/chat/completions"
        "?api-version=2024-10-21"
    )
    assert req.headers["api-key"] == "az-falsa" and "authorization" not in req.headers
    assert client.name == "azure:rag-dep"


@pytest.mark.parametrize(
    "provider,missing", [("openai", "OPENAI_MODEL"), ("azure", "AZURE_OPENAI_API_VERSION")]
)
def test_missing_config_names_the_variable(monkeypatch, provider, missing):
    # sem nome de modelo padrão inventado: o .env diz qual usar, e o erro diz o que falta
    for var in (
        "OPENAI_API_KEY",
        "OPENAI_MODEL",
        "AZURE_OPENAI_API_KEY",
        "AZURE_OPENAI_ENDPOINT",
        "AZURE_OPENAI_DEPLOYMENT",
    ):
        monkeypatch.setenv(var, "x")
    monkeypatch.delenv(missing, raising=False)
    with pytest.raises(RuntimeError, match=missing):
        client_from_env(provider)


def test_http_error_keeps_status_for_retry():
    # retry_on_quota olha exc.code: 429/503 esperam e tentam de novo, 401 falha na hora
    transport = httpx.MockTransport(lambda r: httpx.Response(401, text="chave inválida"))
    client = ChatCompletionsClient("https://x/v1/chat/completions", {}, "m", "openai", transport)
    with pytest.raises(ProviderError) as err:
        client.generate("oi")
    assert err.value.code == 401


def test_rag_chain_picks_openai_provider(monkeypatch):
    monkeypatch.setenv("RAG_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-falsa")
    monkeypatch.setenv("OPENAI_MODEL", "modelo-x")
    _, name = chain.rag_chat()
    _, json_name = chain.json_generator()
    assert name == json_name == "openai:modelo-x"
