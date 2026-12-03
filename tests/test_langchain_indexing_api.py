"""Comparação executável: a Indexing API do LangChain nos mesmos cenários da nossa etapa 2.

Não testa o nosso código: documenta, com testes que rodam, como o index() se comporta.
Se uma versão nova do LangChain mudar esse comportamento, estes testes avisam.
"""

from langchain_core.documents import Document
from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_core.indexing import InMemoryRecordManager, index
from langchain_core.vectorstores import InMemoryVectorStore


def law(article2: str = "Segundo artigo original.", version: str = "2026-01-01"):
    texts = ["Art. 1º Primeiro artigo.", f"Art. 2º {article2}", "Art. 3º Terceiro artigo."]
    return [
        Document(page_content=t, metadata={"source": "lei.txt", "version_date": version})
        for t in texts
    ]


def run(docs, rm, vs):
    r = index(docs, rm, vs, cleanup="incremental", source_id_key="source")
    return (r["num_added"], r["num_updated"], r["num_skipped"], r["num_deleted"])


def setup():
    rm = InMemoryRecordManager(namespace="comparacao")
    rm.create_schema()
    vs = InMemoryVectorStore(DeterministicFakeEmbedding(size=8))
    return rm, vs


def test_first_run_and_unchanged_rerun_behave_like_ours():
    rm, vs = setup()
    assert run(law(), rm, vs) == (3, 0, 0, 0)
    assert run(law(), rm, vs) == (0, 0, 3, 0)  # igual ao nosso: nada muda, nada é gerado


def test_edit_is_delete_plus_add_not_update():
    # Diferença 1: no index(), o id do documento É o hash do conteúdo + metadados.
    # Editou o texto → id novo → "1 adicionado + 1 apagado".
    # No nosso, o id é estável (arquivo::Art. 2º) e o hash fica separado → "1 atualizado".
    rm, vs = setup()
    run(law(), rm, vs)
    assert run(law(article2="Segundo artigo ALTERADO."), rm, vs) == (1, 0, 2, 1)


def test_metadata_change_also_reindexes():
    # Igual ao nosso depois da revisão: version_date entra na comparação
    # (no index() porque o hash inclui os metadados).
    rm, vs = setup()
    run(law(), rm, vs)
    assert run(law(version="2026-06-01"), rm, vs) == (3, 0, 0, 3)


def test_changing_embedding_model_goes_unnoticed():
    # Diferença 3: o registro do index() não guarda o modelo de embedding.
    # Trocar de modelo → tudo "ignorado" → vetores do modelo velho ficam no banco.
    # O nosso guarda o modelo no registro e reindexa tudo.
    rm = InMemoryRecordManager(namespace="comparacao")
    rm.create_schema()
    vs_old = InMemoryVectorStore(DeterministicFakeEmbedding(size=8))
    run(law(), rm, vs_old)
    vs_new_model = InMemoryVectorStore(DeterministicFakeEmbedding(size=16))
    assert run(law(), rm, vs_new_model) == (0, 0, 3, 0)


def test_recreated_vector_store_goes_unnoticed():
    # Diferença 4: se o banco vetorial for apagado/recriado, o registro continua dizendo
    # "já indexado" → nada é reinserido → banco vazio. O nosso confere registro × banco.
    rm, vs = setup()
    run(law(), rm, vs)
    empty_store = InMemoryVectorStore(DeterministicFakeEmbedding(size=8))
    assert run(law(), rm, empty_store) == (0, 0, 3, 0)
    assert empty_store.similarity_search("artigo", k=5) == []


def test_file_deleted_needs_explicit_full_cleanup():
    # Diferença 2: com cleanup="incremental", só limpa fontes que aparecem no lote.
    # Arquivo apagado do disco não aparece no lote → seus documentos ficam no banco.
    # O nosso compara registro × disco e remove (sources() - seen).
    rm, vs = setup()
    run(law(), rm, vs)
    assert run([], rm, vs) == (0, 0, 0, 0)  # nada foi apagado
    r = index([], rm, vs, cleanup="full")  # só o modo "full" remove
    assert r["num_deleted"] == 3
