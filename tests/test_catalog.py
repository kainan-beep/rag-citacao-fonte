"""Perguntas sobre o acervo ("quantos artigos tem?"): respondidas com SQL nos metadados,
não com busca por semelhança (limitação 8 de document/rag-limitations.md)."""

import pytest

from src.agents.catalog import answer_catalog
from src.ingest.chunkers import Chunk
from src.retrieval.store import CatalogEntry, VectorStore


def chunk(source, subject, doc_type, reference, part=None):
    meta = {"source": source, "subject": subject, "doc_type": doc_type, "reference": reference}
    if part:
        meta["part"] = part
    return Chunk("texto", meta)


@pytest.fixture
def store(tmp_path):
    s = VectorStore(str(tmp_path / "v.db"))
    chunks = [
        chunk("dc/cf88.txt", "direito-constitucional", "law", "Art. 1º"),
        chunk("dc/cf88.txt", "direito-constitucional", "law", "Art. 5º", part="incisos I a X"),
        chunk("dc/cf88.txt", "direito-constitucional", "law", "Art. 5º", part="incisos XI a XX"),
        chunk("pt/resumo.md", "portugues", "notes", "## Crase"),
        chunk("rl/apostila.pdf", "raciocinio-logico", "pdf", "p. 1"),
        chunk("rl/apostila.pdf", "raciocinio-logico", "pdf", "p. 2"),
    ]
    s.upsert(chunks, [[1.0, 0.0]] * len(chunks))
    yield s
    s.close()


def test_store_catalog_groups_by_document_with_sql(store):
    entries = {e.source: e for e in store.catalog()}
    law = entries["dc/cf88.txt"]
    assert (law.doc_type, law.chunks) == ("law", 3)
    assert law.references == ["Art. 1º", "Art. 5º"]  # artigo dividido em partes conta 1 vez
    assert store.catalog(subject="portugues") == [
        CatalogEntry("pt/resumo.md", "portugues", "notes", 1, ["## Crase"])
    ]


@pytest.mark.parametrize(
    "question,expected",
    [
        ("Quantos artigos tem o material?", "2 artigos"),
        ("quantos documentos existem no acervo", "3 documentos"),
        ("Quantas páginas tem?", "2 páginas"),
        ("Quais são as matérias?", "3 matérias"),
        ("Liste os artigos", "Art. 1º, Art. 5º"),
        ("Quantos trechos estão indexados?", "6 trechos"),
    ],
)
def test_catalog_answers_inventory_questions(store, question, expected):
    answer = answer_catalog(question, store.catalog())
    assert answer is not None and expected in answer


@pytest.mark.parametrize(
    "question",
    [
        "Quantos artigos tratam de direitos sociais?",  # contar por assunto é busca, não SQL
        "Quantos anos de pena tem o crime de racismo?",
        "O crime de racismo prescreve?",
        "Quais são os Poderes da União?",
        "liste os direitos sociais do art. 6º",
    ],
)
def test_content_questions_are_not_catalog(store, question):
    assert answer_catalog(question, store.catalog()) is None


def test_empty_index_says_so(tmp_path):
    empty = VectorStore(str(tmp_path / "vazio.db"))
    assert "nenhum documento" in answer_catalog("quantos documentos tem?", empty.catalog())


def test_ask_answers_inventory_with_sql_without_calling_the_llm(tmp_path, store):
    from langchain_core.runnables import RunnableLambda

    from tests.test_api import make_client

    def llm_must_not_run(_):
        raise AssertionError("pergunta de inventário não deveria chamar o LLM")

    client = make_client(
        tmp_path, rag=RunnableLambda(llm_must_not_run), catalog=per_request(tmp_path)
    )
    r = client.post("/ask", json={"question": "Quantos artigos tem o material?"})
    body = r.json()
    assert r.status_code == 200 and body["agent"] == "catalogo"
    assert "2 artigos" in body["answer"] and body["citations"] == [] and not body["not_found"]
    # o filtro de matéria do /ask também vale para o inventário
    r = client.post("/ask", json={"question": "quantos documentos tem?", "subject": "portugues"})
    assert "1 documento:" in r.json()["answer"]  # singular certo


def test_ask_content_question_still_goes_to_rag(tmp_path, store):
    from tests.test_api import ASK, make_client

    body = make_client(tmp_path, catalog=per_request(tmp_path)).post("/ask", json=ASK).json()
    assert body["agent"] == "explicador" and body["citations"]


def per_request(tmp_path):
    # como em produção: conexão SQLite aberta por requisição (a API roda em outra thread)
    def catalog(subject):
        s = VectorStore(str(tmp_path / "v.db"))
        try:
            return s.catalog(subject)
        finally:
            s.close()

    return catalog


def test_content_question_does_not_scan_the_catalog(tmp_path):
    # achado na revisão do PR #4: o inventário (varredura do índice todo) rodava em toda
    # pergunta; só deve rodar quando a pergunta é sobre o acervo
    from tests.test_api import ASK, make_client

    calls = []
    client = make_client(tmp_path, catalog=lambda subject: calls.append(subject) or [])
    client.post("/ask", json=ASK)
    assert calls == []
