"""Testes da indexação incremental: os 5 cenários do plano da etapa 2."""

import pytest

from src.ingest.hashing import content_hash
from src.ingest.incremental import sync_directory
from src.ingest.registry import Registry
from src.retrieval.store import VectorStore
from tests.fakes import FakeLLM

LAW = """version_date: 2026-01-01

Art. 1º Primeiro artigo original.
Art. 2º Segundo artigo original.
Art. 3º Terceiro artigo original.
"""


@pytest.fixture
def env(tmp_path):
    data = tmp_path / "data"
    (data / "direito").mkdir(parents=True)
    (data / "direito" / "lei.txt").write_text(LAW, encoding="utf-8")
    llm = FakeLLM()
    store = VectorStore(str(tmp_path / "vectors.db"))
    registry = Registry(str(tmp_path / "reg.db"))
    yield data, llm, store, registry
    registry.close()


def sync(env):
    data, llm, store, registry = env
    return sync_directory(data, llm, store, registry)


def test_hash_ignores_whitespace_but_not_content():
    assert content_hash("Art. 1º  texto\r\n") == content_hash("Art. 1º texto")
    assert content_hash("Art. 1º texto") != content_hash("Art. 1º texto!")


def test_new_file_inserts_everything(env):
    report = sync(env)
    assert (report.inserted, report.updated, report.skipped, report.removed) == (3, 0, 0, 0)
    _, llm, store, registry = env
    assert store.count() == registry.count() == 3


def test_unchanged_file_makes_zero_embedding_calls(env):
    sync(env)
    llm = env[1]
    calls_before = llm.embedded
    report = sync(env)
    assert report.skipped == 3
    assert llm.embedded == calls_before  # nenhuma chamada nova de embedding


def test_edited_article_updates_only_that_one(env):
    data, llm, store, registry = env
    sync(env)
    path = data / "direito" / "lei.txt"
    path.write_text(LAW.replace("Segundo artigo original", "Segundo artigo ALTERADO"), "utf-8")
    calls_before = llm.embedded

    report = sync(env)

    assert (report.updated, report.skipped) == (1, 2)
    assert llm.embedded == calls_before + 1  # só o artigo editado foi para a API
    hit = store.search(llm.embed_query("Segundo artigo ALTERADO"), k=1)[0]
    assert "ALTERADO" in hit.text  # a busca já enxerga o texto novo


def test_removed_article_and_removed_file_are_deleted(env):
    data, _, store, registry = env
    sync(env)
    path = data / "direito" / "lei.txt"
    path.write_text(LAW.replace("Art. 3º Terceiro artigo original.\n", ""), "utf-8")
    assert sync(env).removed == 1
    assert store.count() == registry.count() == 2

    path.unlink()  # apagou o arquivo inteiro
    assert sync(env).removed == 2
    assert store.count() == registry.count() == 0


class ExplodingStore(VectorStore):
    """Store que cai no meio da gravação, simulando queda de energia ou disco cheio."""

    def upsert(self, chunks, embeddings):
        raise ConnectionError("banco vetorial caiu")


def test_failure_in_the_middle_is_safe_to_rerun(env, tmp_path):
    data, llm, store, registry = env
    broken = ExplodingStore(str(tmp_path / "vectors.db"))

    with pytest.raises(ConnectionError):
        sync_directory(data, llm, broken, registry)
    assert registry.count() == 0  # registro NÃO marcou nada como indexado

    report = sync(env)  # roda de novo, agora com o banco funcionando
    assert report.inserted == 3
    assert store.count() == registry.count() == 3


def test_running_twice_gives_same_result_as_once(env):
    data, _, store, registry = env
    sync(env)
    snapshot = (store.count(), registry.hashes_for("direito/lei.txt"))
    sync(env)
    assert (store.count(), registry.hashes_for("direito/lei.txt")) == snapshot
