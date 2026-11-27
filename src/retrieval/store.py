"""Banco vetorial: guarda (id, vetor, texto, metadados) no Chroma e busca por similaridade."""

from dataclasses import dataclass

import chromadb

from src.ingest.chunkers import Chunk

COLLECTION = "study_material"


@dataclass
class SearchResult:
    text: str
    metadata: dict
    distance: float  # distância de cosseno: 0 = idêntico, quanto maior, menos parecido


class VectorStore:
    def __init__(self, client: chromadb.ClientAPI) -> None:
        self._collection = client.get_or_create_collection(
            name=COLLECTION,
            configuration={"hnsw": {"space": "cosine"}},
            # nós mesmos geramos os embeddings (Gemini); o Chroma não precisa do modelo padrão
            embedding_function=None,
        )

    @classmethod
    def persistent(cls, path: str = "chroma") -> "VectorStore":
        return cls(chromadb.PersistentClient(path=path))

    def upsert(self, chunks: list[Chunk], embeddings: list[list[float]]) -> None:
        # upsert = insere ou substitui pelo id. Rodar duas vezes não duplica.
        self._collection.upsert(
            ids=[c.id for c in chunks],
            embeddings=embeddings,
            documents=[c.text for c in chunks],
            metadatas=[c.metadata for c in chunks],
        )

    def search(self, query_embedding: list[float], k: int = 3) -> list[SearchResult]:
        result = self._collection.query(query_embeddings=[query_embedding], n_results=k)
        # o Chroma devolve listas de listas (uma lista por pergunta); temos 1 pergunta → [0]
        return [
            SearchResult(text, meta, dist)
            for text, meta, dist in zip(
                result["documents"][0], result["metadatas"][0], result["distances"][0], strict=True
            )
        ]

    def count(self) -> int:
        return self._collection.count()
