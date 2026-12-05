"""Testes da linha de comando: cada comando de ponta a ponta, com LLM e embedding falsos.

Roda numa pasta temporária (cópia de assets/data/), então nenhum banco real é tocado.
"""

import json
import shutil
import sys
from pathlib import Path

import pytest
from langchain_core.runnables import RunnableLambda

from src import cli
from src.retrieval.store import VectorStore
from tests.fakes import TOY_MAX_DISTANCE, FakeLLM

ROOT = Path(__file__).parent.parent


@pytest.fixture
def workdir(tmp_path, monkeypatch):
    data = ROOT / "assets" / "data"
    shutil.copytree(data, tmp_path / "assets" / "data", ignore=shutil.ignore_patterns("private"))
    (tmp_path / "document" / "results").mkdir(parents=True)
    (tmp_path / "config" / "eval").mkdir(parents=True)
    for name in ("questions.jsonl", "off_topic.jsonl"):
        shutil.copy(ROOT / "config" / "eval" / name, tmp_path / "config" / "eval" / name)
    (tmp_path / "assets" / "data" / "private" / "curso").mkdir(parents=True)
    (tmp_path / "assets" / "data" / "private" / "curso" / "aula.txt").write_text(
        "cabeçalho\n\n" + "Conteúdo privado da aula. " * 20, "utf-8"
    )
    monkeypatch.chdir(tmp_path)
    fake = FakeLLM()
    monkeypatch.setattr(cli, "make_embedder", lambda: fake)
    monkeypatch.setitem(
        __import__("src.embeddings").embeddings.DISTANCE_LIMITS, "fake-bow-v1", TOY_MAX_DISTANCE
    )
    return tmp_path


def run(monkeypatch, *argv):
    monkeypatch.setattr(sys, "argv", ["cli", *argv])
    cli.main()


def sources(path: str) -> set[str]:
    from src.ingest.registry import Registry

    registry = Registry(path)
    try:
        return registry.sources()
    finally:
        registry.close()


def test_index_skips_private_unless_asked(workdir, monkeypatch, capsys):
    run(monkeypatch, "index")
    assert not any(s.startswith("private/") for s in sources("index_registry-local.db"))

    run(monkeypatch, "index", "--include-private")
    assert "private/curso/aula.txt" in sources("index_registry-local.db")
    # embedder externo (não roda na máquina): o aviso de envio do texto aparece
    assert "Atenção" in capsys.readouterr().out


def test_ask_prints_answer_and_citations(workdir, monkeypatch, capsys):
    run(monkeypatch, "index")
    monkeypatch.setattr(
        "src.lc.chain.rag_chat", lambda: (RunnableLambda(lambda _: "resposta falsa"), "fake")
    )
    run(monkeypatch, "ask", "fundamentos soberania cidadania")
    out = capsys.readouterr().out
    assert "resposta falsa" in out
    assert "cf88-arts-1-6.txt" in out  # a citação sai da busca, não do modelo


def test_calibrate_refuses_model_that_cannot_separate_and_ignores_private(workdir, monkeypatch):
    run(monkeypatch, "index", "--include-private")
    # o embedding de brinquedo não separa "do material" de "fora": não inventa um limite
    with pytest.raises(ValueError, match="se misturam"):
        run(monkeypatch, "calibrate")
    assert not Path("document/results/threshold-fake-bow-v1.json").exists()
    # a calibração usa um índice público separado, sem o material privado
    assert not any(s.startswith("private/") for s in sources("index_registry-local-public.db"))


def test_calibrate_saves_limit_when_groups_separate(workdir, monkeypatch, capsys):
    monkeypatch.setattr("src.embeddings.calibrate", lambda inside, outside: (0.5, 0.1))
    run(monkeypatch, "calibrate")
    result = json.loads(Path("document/results/threshold-fake-bow-v1.json").read_text("utf-8"))
    assert (result["inside"]["count"], result["limit"], result["margin"]) == (27, 0.5, 0.1)
    assert "DISTANCE_LIMITS" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("argv", "host"),
    [((), "127.0.0.1"), (("--host", "10.0.0.5", "--behind-tls-proxy"), "10.0.0.5")],
)
def test_serve_is_local_by_default_and_host_is_explicit(workdir, monkeypatch, argv, host):
    monkeypatch.setenv("RAG_API_KEYS", "x" * 32)  # host exposto exige chave
    calls = []
    monkeypatch.setitem(sys.modules, "uvicorn", type(sys)("uvicorn"))
    sys.modules["uvicorn"].run = lambda app, **kw: calls.append(kw)
    run(monkeypatch, "serve", *argv)
    assert calls == [{"host": host, "port": 8000}]


def test_scale_saves_only_aggregates_and_hides_private_names(workdir, monkeypatch, capsys):
    monkeypatch.setattr("src.embeddings.max_distance_for", lambda model: 0.5)
    run(monkeypatch, "index", "--include-private")
    run(monkeypatch, "scale")
    out = next(Path("document/results").glob("scale-*.json"))
    text = out.read_text("utf-8")
    result = json.loads(text)
    assert result["full"]["chunks"] > result["public"]["chunks"] > 0
    assert result["full"]["private_chunks"] > 0 == result["public"]["private_chunks"]
    assert "private/" not in text  # nenhum nome de arquivo privado no resultado


def test_scale_reports_recalibrated_limit_next_to_public_one(workdir, monkeypatch):
    monkeypatch.setattr("src.embeddings.DISTANCE_LIMITS", {"fake-bow-v1": 0.5})
    monkeypatch.setenv("RAG_DISTANCE_LIMIT", "0.3")
    run(monkeypatch, "scale")
    result = json.loads(next(Path("document/results").glob("scale-*.json")).read_text("utf-8"))
    assert (result["full"]["limit"], result["full_recalibrated"]["limit"]) == (0.5, 0.3)


def test_eval_ignores_local_limit_even_after_dotenv_reload(workdir, monkeypatch):
    from dotenv import load_dotenv

    from src.embeddings import max_distance_for

    Path(".env").write_text("RAG_DISTANCE_LIMIT=0.01\n", encoding="utf-8")
    monkeypatch.setattr("src.cli.public_index", lambda embedder: VectorStore(":memory:"))
    monkeypatch.setattr("src.embeddings.DISTANCE_LIMITS", {"fake-bow-v1": 0.5})
    seen = []

    def fake_calibrate(embedder, store):
        load_dotenv()  # como faz o rag_chat() no eval
        seen.append(max_distance_for(embedder.embed_model))

    monkeypatch.setattr("src.cli.run_calibrate_command", fake_calibrate)
    monkeypatch.setenv("RAG_DISTANCE_LIMIT", "0.01")
    run(monkeypatch, "calibrate")
    assert seen == [0.5]  # o valor do .env não volta


def test_serve_refuses_exposed_host_without_api_keys(workdir, monkeypatch):
    monkeypatch.setitem(sys.modules, "uvicorn", type(sys)("uvicorn"))
    sys.modules["uvicorn"].run = lambda app, **kw: pytest.fail("não devia subir")
    monkeypatch.setenv("RAG_API_KEYS", "")
    with pytest.raises(SystemExit, match="RAG_API_KEYS"):
        run(monkeypatch, "serve", "--host", "10.0.0.5")


def test_serve_accepts_exposed_host_with_api_keys(workdir, monkeypatch):
    calls = []
    monkeypatch.setitem(sys.modules, "uvicorn", type(sys)("uvicorn"))
    sys.modules["uvicorn"].run = lambda app, **kw: calls.append(kw)
    monkeypatch.setenv("RAG_API_KEYS", "x" * 32)
    run(monkeypatch, "serve", "--host", "10.0.0.5", "--behind-tls-proxy")
    assert calls == [{"host": "10.0.0.5", "port": 8000}]


def fake_uvicorn(monkeypatch):
    calls = []
    monkeypatch.setitem(sys.modules, "uvicorn", type(sys)("uvicorn"))
    sys.modules["uvicorn"].run = lambda app, **kw: calls.append(kw)
    return calls


def test_serve_exposed_with_key_still_needs_tls(workdir, monkeypatch):
    # chave sem HTTPS trafega em texto: quem escuta a rede a copia
    fake_uvicorn(monkeypatch)
    monkeypatch.setenv("RAG_API_KEYS", "x" * 32)
    with pytest.raises(SystemExit, match="HTTPS"):
        run(monkeypatch, "serve", "--host", "10.0.0.5")


def test_serve_passes_certificate_to_uvicorn(workdir, monkeypatch):
    calls = fake_uvicorn(monkeypatch)
    monkeypatch.setenv("RAG_API_KEYS", "x" * 32)
    Path("cert.pem").write_text("c", encoding="utf-8")
    Path("key.pem").write_text("k", encoding="utf-8")
    run(
        monkeypatch, "serve", "--host", "10.0.0.5",
        "--ssl-certfile", "cert.pem", "--ssl-keyfile", "key.pem",
    )  # fmt: skip
    assert calls == [
        {"host": "10.0.0.5", "port": 8000, "ssl_certfile": "cert.pem", "ssl_keyfile": "key.pem"}
    ]


@pytest.mark.parametrize(
    "argv",
    [
        ("--ssl-certfile", "cert.pem"),  # só um dos dois
        ("--ssl-certfile", "nao-existe.pem", "--ssl-keyfile", "key.pem"),  # arquivo ausente
    ],
)
def test_serve_rejects_incomplete_tls_config(workdir, monkeypatch, argv):
    fake_uvicorn(monkeypatch)
    Path("cert.pem").write_text("c", encoding="utf-8")
    Path("key.pem").write_text("k", encoding="utf-8")
    with pytest.raises(SystemExit, match="ssl"):
        run(monkeypatch, "serve", *argv)


def test_serve_behind_tls_proxy_is_explicit(workdir, monkeypatch):
    # HTTPS terminado num proxy (nginx, Caddy, balanceador da nuvem): o serve aceita sem certificado
    calls = fake_uvicorn(monkeypatch)
    monkeypatch.setenv("RAG_API_KEYS", "x" * 32)
    run(monkeypatch, "serve", "--host", "10.0.0.5", "--behind-tls-proxy")
    assert calls == [{"host": "10.0.0.5", "port": 8000}]


def test_serve_exposed_public_demo_needs_no_key(workdir, monkeypatch):
    calls = fake_uvicorn(monkeypatch)
    monkeypatch.setenv("RAG_API_KEYS", "")
    monkeypatch.setenv("RAG_PUBLIC_DEMO", "1")
    run(monkeypatch, "serve", "--host", "10.0.0.5", "--behind-tls-proxy")
    assert calls == [{"host": "10.0.0.5", "port": 8000}]
