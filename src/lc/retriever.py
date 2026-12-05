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

from src.embeddings import max_distance_for, window_for
from src.retrieval.store import VectorStore

K_MAX = 5  # k dinâmico: teto de trechos por pergunta (o custo do prompt tem limite)
K_FIXED = 3  # modelo sem janela calibrada: os 3 mais próximos, como antes


class StudyRetriever(BaseRetriever):
    """Recebe uma pergunta e devolve os trechos relevantes como Documents do LangChain."""

    model_config = ConfigDict(arbitrary_types_allowed=True)  # VectorStore não é pydantic

    store: VectorStore
    embed_query: Callable[[str], list[float]]
    k: int = K_FIXED
    # k dinâmico: com janela, vão ao LLM os trechos a até `window` do melhor (até k). Sem
    # janela (None), o limite do "não sei" corta trecho por trecho, como antes.
    # e5: referência certa 26 → 27 de 27, resposta do Art. 5º no contexto 3/5 → 5/5, custo
    # igual (document/results/dynamic-k-2026-12-05.json).
    window: float | None = None
    subject: str | None = None  # None = todas as matérias
    # sem valor padrão de propósito: cada modelo de embedding tem a sua régua de distância.
    # Use make_retriever, que pega o limite certo para o modelo (ver embeddings.py).
    max_distance: float

    def _get_relevant_documents(
        self, query: str, *, run_manager: CallbackManagerForRetrieverRun
    ) -> list[Document]:
        results = self.store.search(self.embed_query(query), k=self.k, subject=self.subject)
        # o "não sei" é decidido pelo MELHOR trecho; os outros entram se estiverem a até
        # `window` dele. Antes, o limite absoluto cortava trecho por trecho e barrava a
        # resposta que estava em 5º lugar, a 0,014 do 1º (caso "casa à noite").
        if not results or results[0].distance > self.max_distance:
            return []
        if self.window is None:
            cutoff = self.max_distance
        else:
            cutoff = results[0].distance + self.window + 1e-9  # 1e-9: borda inclusiva
        return [
            # a distância vai junto nos metadados: útil para depurar e calibrar
            Document(page_content=r.text, metadata={**r.metadata, "distance": r.distance})
            for r in results
            if r.distance <= cutoff
        ]


def make_retriever(store, embedder, subject: str | None = None) -> StudyRetriever:
    """Retriever com o limite do "não sei" e a janela do k dinâmico do modelo dos vetores."""
    window = window_for(embedder.embed_model)
    return StudyRetriever(
        store=store,
        embed_query=embedder.embed_query,
        k=K_MAX if window is not None else K_FIXED,
        window=window,
        subject=subject,
        max_distance=max_distance_for(embedder.embed_model),
    )
