"""Testes do embedder local, com um backend falso (sem baixar o modelo)."""

import pytest

from src.embeddings import LocalEmbedder, make_embedder, storage_paths


class FakeBackend:
    def __init__(self):
        self.seen = []

    def embed(self, texts, batch_size):
        self.seen.extend(texts)
        return [[float(len(t)), 1.0] for t in texts]


def test_e5_models_get_passage_and_query_prefixes():
    backend = FakeBackend()
    emb = LocalEmbedder("intfloat/multilingual-e5-large", backend=backend)
    docs = emb.embed_documents(["texto da aula"])
    query = emb.embed_query("pergunta")
    assert backend.seen == ["passage: texto da aula", "query: pergunta"]
    assert docs == [[float(len("passage: texto da aula")), 1.0]]
    assert isinstance(query[0], float)  # float do Python, não numpy (sqlite-vec serializa)


def test_other_models_get_text_unchanged():
    backend = FakeBackend()
    LocalEmbedder("outro/modelo", backend=backend).embed_documents(["a"])
    assert backend.seen == ["a"]


def test_provider_switch_picks_embedder_and_separate_files(monkeypatch):
    class FakeGemini:
        pass

    monkeypatch.setattr("src.llm_client.GeminiClient", FakeGemini)
    monkeypatch.setenv("EMBED_PROVIDER", "gemini")
    assert isinstance(make_embedder(), FakeGemini)
    assert storage_paths() == ("vectors.db", "index_registry.db")
    monkeypatch.setenv("EMBED_PROVIDER", "local")
    # cada modelo no seu arquivo: vetores de modelos diferentes não se comparam
    assert storage_paths() == ("vectors-local.db", "index_registry-local.db")


# --- Limite do "não sei" por modelo (bug encontrado na revisão de 2026-12-04) ---


def test_each_model_has_its_own_not_found_limit():
    from src.embeddings import max_distance_for

    assert max_distance_for("gemini-embedding-001") == 0.35
    assert max_distance_for("intfloat/multilingual-e5-large") == 0.184


def test_model_without_calibrated_limit_fails_loudly():
    from src.embeddings import UncalibratedModel, max_distance_for

    # sem isso, um limite de outro modelo seria usado e o "não sei" quebraria em silêncio
    with pytest.raises(UncalibratedModel, match="calibrate"):
        max_distance_for("modelo/novo")


def test_calibration_picks_midpoint_and_reports_margin():
    from src.embeddings import calibrate

    limit, margin = calibrate(inside=[0.08, 0.15, 0.182], outside=[0.187, 0.25])
    assert limit == pytest.approx(0.1845)
    assert margin == pytest.approx(0.005)
    with pytest.raises(ValueError, match="se misturam"):
        calibrate(inside=[0.1, 0.3], outside=[0.2])


def test_local_retriever_rejects_off_topic_that_old_limit_let_through():
    from src.ingest.chunkers import Chunk
    from src.lc.retriever import make_retriever
    from src.retrieval.store import SearchResult, VectorStore

    class OneHitStore(VectorStore):
        def search(self, query, k, subject=None):
            # "receita de bolo de cenoura" com o e5: 0,225 passava no limite antigo (0,35)
            chunk = Chunk("Art. 1º ...", {"source": "a.txt", "subject": "direito"})
            return [SearchResult(chunk.text, chunk.metadata, 0.225)]

    class E5:
        embed_model = "intfloat/multilingual-e5-large"

        def embed_query(self, text):
            return [0.0]

    assert make_retriever(OneHitStore(":memory:"), E5()).invoke("receita de bolo de cenoura") == []


def test_limit_can_be_overridden_for_a_bigger_corpus(monkeypatch):
    from src.embeddings import max_distance_for

    # o limite também depende do acervo: com os PDFs privados, 0,184 deixava passar 4 de 13
    monkeypatch.setenv("RAG_DISTANCE_LIMIT", "0.170")
    assert max_distance_for("intfloat/multilingual-e5-large") == 0.170
    assert max_distance_for("modelo/novo") == 0.170  # escolha explícita de quem roda


@pytest.mark.parametrize("bad", ["abc", "0", "-0.1", "2.5", "nan", "inf"])
def test_invalid_limit_override_fails_loudly(monkeypatch, bad):
    from src.embeddings import max_distance_for

    # nan faria toda comparação dar falso (tudo "não sei"); inf, nunca "não sei": em silêncio
    monkeypatch.setenv("RAG_DISTANCE_LIMIT", bad)
    with pytest.raises(ValueError, match="RAG_DISTANCE_LIMIT"):
        max_distance_for("intfloat/multilingual-e5-large")
