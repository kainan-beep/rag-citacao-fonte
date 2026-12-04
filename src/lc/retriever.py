"""Retriever do LangChain em cima do NOSSO banco vetorial.

Por que não usar a integração pronta (langchain_community.vectorstores.SQLiteVec)?
Conferido em 2026-12 (langchain-community 0.4.2):
- o pacote langchain-community está sendo descontinuado (aviso do próprio pacote);
- a classe não implementa delete(): incompatível com a limpeza incremental do index();
- ignora os ids que passamos e não filtra por metadados.
Então implementamos a interface BaseRetriever (uma classe pequena) e mantemos o nosso
store, que já tem ids estáveis, delete e filtro por matéria.
"""

from collections.abc import Callable

from langchain_core.callbacks import CallbackManagerForRetrieverRun
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from pydantic import ConfigDict

from src.embeddings import max_distance_for
from src.retrieval.store import VectorStore


class StudyRetriever(BaseRetriever):
    """Recebe uma pergunta e devolve os trechos relevantes como Documents do LangChain."""

    model_config = ConfigDict(arbitrary_types_allowed=True)  # VectorStore não é pydantic

    store: VectorStore
    embed_query: Callable[[str], list[float]]
    k: int = 3
    subject: str | None = None  # None = todas as matérias
    # sem valor padrão de propósito: cada modelo de embedding tem a sua régua de distância.
    # Use make_retriever, que pega o limite certo para o modelo (ver embeddings.py).
    max_distance: float

    def _get_relevant_documents(
        self, query: str, *, run_manager: CallbackManagerForRetrieverRun
    ) -> list[Document]:
        results = self.store.search(self.embed_query(query), k=self.k, subject=self.subject)
        return [
            # a distância vai junto nos metadados: útil para depurar e calibrar
            Document(page_content=r.text, metadata={**r.metadata, "distance": r.distance})
            for r in results
            if r.distance <= self.max_distance
        ]


def make_retriever(store, embedder, subject: str | None = None, k: int = 3) -> StudyRetriever:
    """Retriever com o limite do "não sei" calibrado para o modelo que gerou os vetores."""
    return StudyRetriever(
        store=store,
        embed_query=embedder.embed_query,
        k=k,
        subject=subject,
        max_distance=max_distance_for(embedder.embed_model),
    )
