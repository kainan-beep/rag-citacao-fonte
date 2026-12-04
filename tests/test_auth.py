"""Chaves de API: leitura do .env e recusa de subir exposto sem chave."""

import pytest

from src.api.auth import is_local_host, load_api_keys


def test_keys_are_read_from_env_trimmed_and_deduplicated(monkeypatch):
    monkeypatch.setenv("RAG_API_KEYS", f" {'a' * 32} ,{'b' * 40},{'a' * 32}, ")
    assert load_api_keys() == frozenset({"a" * 32, "b" * 40})


def test_no_keys_means_empty(monkeypatch):
    monkeypatch.setenv("RAG_API_KEYS", "")
    assert load_api_keys() == frozenset()


def test_short_key_is_refused(monkeypatch):
    # "123" seria adivinhada; o erro não repete a chave (não vai para o log)
    monkeypatch.setenv("RAG_API_KEYS", "123")
    with pytest.raises(ValueError, match="32 caracteres") as err:
        load_api_keys()
    assert "123" not in str(err.value)


@pytest.mark.parametrize(
    ("host", "local"),
    [("127.0.0.1", True), ("localhost", True), ("::1", True), ("0.0.0.0", False)],  # noqa: S104
)
def test_local_hosts(host, local):
    assert is_local_host(host) is local
