"""Testes do cliente da Groq (tutor e juiz) com respostas HTTP simuladas: sem rede, sem cota."""

import json

import httpx
import pytest
from langchain_core.prompts import ChatPromptTemplate

from src.groq_client import GroqClient, GroqError


def client_with(handler) -> GroqClient:
    return GroqClient("chave-falsa", "modelo-x", transport=httpx.MockTransport(handler))


def ok(content: str) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def test_sends_json_mode_and_returns_content():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        seen["auth"] = request.headers["Authorization"]
        return ok('{"fidelity": 5}')

    assert client_with(handler).generate_json("avalie") == '{"fidelity": 5}'
    assert seen["auth"] == "Bearer chave-falsa"
    assert seen["body"]["model"] == "modelo-x"
    assert seen["body"]["response_format"] == {"type": "json_object"}
    assert seen["body"]["temperature"] == 0


def test_429_waits_the_time_groq_asks_then_succeeds(monkeypatch):
    waits = []
    monkeypatch.setattr("src.llm_client.time.sleep", waits.append)
    replies = iter(
        [
            httpx.Response(429, text='{"error": {"message": "Please try again in 7.5s."}}'),
            ok("{}"),
        ]
    )
    assert client_with(lambda r: next(replies)).generate_json("x") == "{}"
    assert waits == [8.5]  # 7.5s pedidos pela Groq + 1s de folga


def test_other_http_errors_fail_loudly():
    with pytest.raises(GroqError, match="401"):
        client_with(lambda r: httpx.Response(401, text="invalid api key")).generate_json("x")


def test_from_env_returns_none_without_key(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert GroqClient.from_env("GROQ_JUDGE_MODEL", "m") is None


def test_tutor_mode_has_no_json_format_and_works_inside_a_langchain_chain():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        return ok("resposta do tutor")

    chain = ChatPromptTemplate.from_template("Pergunta: {q}") | client_with(handler).as_runnable()
    assert chain.invoke({"q": "crase?"}) == "resposta do tutor"
    assert "response_format" not in seen["body"]  # tutor responde texto livre
    assert "Pergunta: crase?" in seen["body"]["messages"][0]["content"]


def test_records_token_usage_of_last_call():
    def handler(request: httpx.Request) -> httpx.Response:
        body = {
            "choices": [{"message": {"content": "oi"}}],
            "usage": {"prompt_tokens": 120, "completion_tokens": 30},
        }
        return httpx.Response(200, json=body)

    client = client_with(handler)
    assert client.last_usage == (0, 0)
    client.generate("pergunta")
    assert client.last_usage == (120, 30)  # (entrada, saída): base do cálculo de custo
