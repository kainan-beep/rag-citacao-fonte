"""Embeddings locais: o texto não sai da máquina (material com direito autoral).

Usa o fastembed (modelos ONNX, sem PyTorch). Modelo padrão: multilingual-e5-large,
que entende português e lê até 512 tokens, o bastante para uma página de PDF inteira
(os modelos menores cortam em 128 tokens e perderiam o fim da página).

Escolha pelo .env: EMBED_PROVIDER=local. Como vetores de modelos diferentes não se
comparam, o modo local usa arquivos próprios (vectors-local.db, index_registry-local.db).
"""

import os
from collections.abc import Iterable

DEFAULT_LOCAL_MODEL = "intfloat/multilingual-e5-large"


class LocalEmbedder:
    def __init__(self, model: str | None = None, backend=None) -> None:
        self.embed_model = model or os.environ.get("LOCAL_EMBED_MODEL", DEFAULT_LOCAL_MODEL)
        if backend is None:
            # import aqui dentro: os testes passam um backend falso e não baixam o modelo
            from fastembed import TextEmbedding

            backend = TextEmbedding(self.embed_model)  # baixa uma vez e guarda em cache
        self._backend = backend
        # a família e5 foi treinada com prefixos: "passage: " no documento, "query: " na pergunta
        self._e5 = "e5" in self.embed_model.lower()

    def _prefix(self, kind: str, texts: list[str]) -> list[str]:
        return [f"{kind}: {t}" for t in texts] if self._e5 else texts

    def _run(self, texts: list[str]) -> list[list[float]]:
        vectors: Iterable = self._backend.embed(texts, batch_size=16)
        return [[float(x) for x in v] for v in vectors]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._run(self._prefix("passage", texts))

    def embed_query(self, text: str) -> list[float]:
        return self._run(self._prefix("query", [text]))[0]


def use_local() -> bool:
    from dotenv import load_dotenv

    load_dotenv()
    return os.environ.get("EMBED_PROVIDER", "gemini").lower() == "local"


def storage_paths() -> tuple[str, str]:
    """(banco vetorial, registro) do provedor atual: cada modelo no seu arquivo."""
    if use_local():
        return "vectors-local.db", "index_registry-local.db"
    return "vectors.db", "index_registry.db"


def make_embedder(llm):
    """Quem gera os embeddings: o modelo local ou o próprio cliente do LLM (Gemini)."""
    return LocalEmbedder() if use_local() else llm
