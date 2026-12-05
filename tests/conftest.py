"""Configuração comum dos testes."""

import contextlib
import sqlite3

import pytest


@pytest.fixture(autouse=True)
def ignore_local_distance_limit(monkeypatch):
    """O .env local pode ter RAG_DISTANCE_LIMIT (índice com PDFs privados): testes não o usam.

    Vazio em vez de apagado, porque o load_dotenv() não sobrescreve variável já definida.
    """
    monkeypatch.setenv("RAG_DISTANCE_LIMIT", "")
    monkeypatch.setenv("RAG_API_KEYS", "")  # idem para as chaves da API do .env local
    monkeypatch.setenv("RAG_PUBLIC_DEMO", "")
    monkeypatch.setenv("RAG_MEMORY_KEY", "")


@pytest.fixture(autouse=True)
def close_sqlite_connections(monkeypatch):
    """Fecha, no fim de cada teste, toda conexão SQLite aberta durante ele.

    Muitos testes criam um banco temporário e não fecham a conexão: o Python avisava
    ("Exception ignored in sqlite3.Connection") quando o coletor de lixo a recolhia.
    """
    opened = []
    real_connect = sqlite3.connect

    def tracking_connect(*args, **kwargs):
        conn = real_connect(*args, **kwargs)
        opened.append(conn)
        return conn

    monkeypatch.setattr(sqlite3, "connect", tracking_connect)
    yield
    for conn in opened:
        # conexão de outra thread (a API abre uma por requisição e já fecha sozinha):
        # o SQLite não deixa fechar de fora, e não precisa
        with contextlib.suppress(sqlite3.ProgrammingError):
            conn.close()
