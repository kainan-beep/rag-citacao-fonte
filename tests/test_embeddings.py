"""Testes do embedder local, com um backend falso (sem baixar o modelo)."""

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
    llm = object()
    monkeypatch.setenv("EMBED_PROVIDER", "gemini")
    assert make_embedder(llm) is llm
    assert storage_paths() == ("vectors.db", "index_registry.db")
    monkeypatch.setenv("EMBED_PROVIDER", "local")
    # cada modelo no seu arquivo: vetores de modelos diferentes não se comparam
    assert storage_paths() == ("vectors-local.db", "index_registry-local.db")
