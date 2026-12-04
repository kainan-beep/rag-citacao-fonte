"""Configuração comum dos testes."""

import contextlib
import sqlite3

import pytest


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
