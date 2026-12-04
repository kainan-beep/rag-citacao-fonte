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
    snapshot = (store.count(), registry.indexed_for("direito/lei.txt"))
    sync(env)
    assert (store.count(), registry.indexed_for("direito/lei.txt")) == snapshot


# --- Pontos fracos encontrados na revisão (um teste por ponto) ---


def test_hash_treats_both_unicode_forms_of_accents_as_equal():
    composed = "Constituição, Art. 1º"  # "ç" e "ã" como um caractere só
    decomposed = "Constituição, Art. 1º"  # letra + acento separado
    assert composed != decomposed  # bytes diferentes...
    assert content_hash(composed) == content_hash(decomposed)  # ...mesmo conteúdo


def test_changing_only_version_date_reindexes(env):
    data, llm, _, _ = env
    sync(env)
    path = data / "direito" / "lei.txt"
    path.write_text(LAW.replace("2026-01-01", "2026-06-01"), "utf-8")
    report = sync(env)
    assert report.updated == 3  # texto igual, mas a data da redação mudou


def test_changing_embedding_model_reindexes_everything(env):
    data, _, store, registry = env
    sync(env)
    # vetores de modelos diferentes não são comparáveis: tudo precisa ser refeito
    report = sync_directory(data, FakeLLM(embed_model="fake-bow-v2"), store, registry)
    assert (report.updated, report.skipped) == (3, 0)


def test_duplicate_section_titles_do_not_overwrite_each_other(tmp_path):
    data = tmp_path / "data"
    (data / "portugues").mkdir(parents=True)
    (data / "portugues" / "r.md").write_text(
        "## Exemplos\nExemplo de crase.\n\n## Exemplos\nExemplo de regência.\n", "utf-8"
    )
    store = VectorStore(str(tmp_path / "vectors.db"))
    report = sync_directory(data, FakeLLM(), store, Registry(str(tmp_path / "reg.db")))
    assert report.inserted == 2
    assert store.count() == 2  # sem a correção, um sobrescrevia o outro: count == 1


def test_unreadable_file_keeps_its_indexed_chunks(env):
    data, _, store, _ = env
    sync(env)
    # arquivo salvo em outra codificação (ex.: Latin-1): não é UTF-8 válido
    (data / "direito" / "lei.txt").write_bytes("Art. 1º Ação".encode("latin-1"))
    report = sync(env)
    assert report.failed == 1
    assert report.removed == 0  # não confundiu "não consegui ler" com "arquivo apagado"
    assert store.count() == 3


def test_old_registry_without_model_column_is_migrated(tmp_path):
    import sqlite3

    path = str(tmp_path / "old.db")
    conn = sqlite3.connect(path)
    conn.execute(
        "CREATE TABLE chunks (chunk_id TEXT PRIMARY KEY, source TEXT NOT NULL, "
        "content_hash TEXT NOT NULL, version_date TEXT NOT NULL, indexed_at TEXT NOT NULL)"
    )
    conn.execute("INSERT INTO chunks VALUES ('a.txt::Art. 1º', 'a.txt', 'h', 'd', 'now')")
    conn.commit()
    conn.close()

    state = Registry(path).indexed_for("a.txt")["a.txt::Art. 1º"]
    assert state.embed_model == ""  # vazio ≠ modelo atual → será reindexado uma vez


def test_deleted_vector_db_is_detected_and_rebuilt(env, tmp_path):
    data, llm, _, registry = env
    sync(env)
    # alguém apagou o vectors.db: banco novo e vazio, registro antigo intacto
    fresh_store = VectorStore(str(tmp_path / "novo-vectors.db"))
    report = sync_directory(data, llm, fresh_store, registry)
    assert report.inserted == 3  # sem a conferência, seriam 3 "ignorados" e busca vazia
    assert fresh_store.count() == 3


def test_search_can_be_filtered_by_subject(tmp_path):
    data = tmp_path / "data"
    for subject in ("direito", "logica"):
        (data / subject).mkdir(parents=True)
    (data / "direito" / "lei.txt").write_text("Art. 1º Soberania e cidadania.\n", "utf-8")
    (data / "logica" / "resumo.md").write_text("## Conectivos\nSoberania lógica.\n", "utf-8")
    llm = FakeLLM()
    store = VectorStore(str(tmp_path / "vectors.db"))
    sync_directory(data, llm, store, Registry(str(tmp_path / "reg.db")))

    query = llm.embed_query("soberania")
    assert {r.metadata["subject"] for r in store.search(query, k=5)} == {"direito", "logica"}
    only = store.search(query, k=5, subject="logica")
    assert [r.metadata["subject"] for r in only] == ["logica"]


def test_pdf_is_chunked_by_page_and_corrupt_pdf_is_skipped(tmp_path):
    from pathlib import Path

    from src.ingest.loader import load_file

    real = Path(__file__).parent.parent / "assets" / "data"
    chunks = load_file(real / "raciocinio-logico" / "apostila-logica.pdf", real)
    assert [c.metadata["reference"] for c in chunks] == ["p. 1", "p. 2", "p. 3"]
    assert chunks[0].metadata["version_date"] == "2026-12-03"
    assert "Proposição" in chunks[0].text

    data = tmp_path / "data"
    (data / "logica").mkdir(parents=True)
    (data / "logica" / "quebrado.pdf").write_bytes(b"isto nao e um pdf")
    store = VectorStore(str(tmp_path / "vectors.db"))
    report = sync_directory(data, FakeLLM(), store, Registry(str(tmp_path / "reg.db")))
    assert report.failed == 1


def test_private_material_is_not_indexed_unless_explicitly_included(tmp_path):
    data = tmp_path / "data"
    (data / "direito").mkdir(parents=True)
    (data / "direito" / "lei.txt").write_text("Art. 1º Texto público.\n", "utf-8")
    (data / "private" / "ia").mkdir(parents=True)
    (data / "private" / "ia" / "aula.txt").write_text(
        "cabeçalho\n\n" + "Conteúdo da aula. " * 20, "utf-8"
    )
    llm, registry = FakeLLM(), Registry(str(tmp_path / "reg.db"))
    store = VectorStore(str(tmp_path / "vectors.db"))

    sync_directory(data, llm, store, registry)  # padrão: privado fica de fora
    assert registry.sources() == {"direito/lei.txt"}

    sync_directory(data, llm, store, registry, include_private=True)  # decisão consciente
    assert "private/ia/aula.txt" in registry.sources()
    hit = store.search(llm.embed_query("Conteúdo da aula"), k=1)[0]
    assert hit.metadata["subject"] == "ia"  # matéria = pasta dentro de private/

    report = sync_directory(data, llm, store, registry)  # index comum depois
    assert report.removed == 0  # não apaga o privado achando que sumiu
