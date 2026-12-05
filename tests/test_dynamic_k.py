"""k dinâmico: quantos trechos vão ao LLM depende de quão perto estão do melhor.

Caso real que motivou (document/rag-limitations.md, seção 3): "a polícia pode entrar numa
casa à noite com ordem judicial?". O inciso XI está em 5º lugar, a 0,196; o 1º está a 0,182.
Com k=3 e o limite do "não sei" (0,184) cortando trecho por trecho, só o 1º passava, e o
LLM recebia os incisos errados do Art. 5º.
"""

from src.lc.retriever import K_FIXED, K_MAX, StudyRetriever, make_retriever
from src.retrieval.store import SearchResult, VectorStore


class FakeStore(VectorStore):  # herda só para o tipo; não abre banco nenhum
    def __init__(self, distances):
        self.distances = distances
        self.asked_k = None

    def search(self, embedding, k=3, subject=None):
        self.asked_k = k
        return [
            SearchResult(f"trecho {i}", {"reference": f"R{i}"}, d)
            for i, d in enumerate(self.distances[:k], 1)
        ]


def retrieve(distances, max_distance=0.184):
    store = FakeStore(distances)
    r = StudyRetriever(
        store=store,
        embed_query=lambda q: [0.0],
        max_distance=max_distance,
        k=K_MAX,
        window=0.03,
    )
    return [d.metadata["reference"] for d in r.invoke("pergunta")], store


def test_the_casa_a_noite_case_reaches_the_fifth_chunk():
    refs, store = retrieve([0.182, 0.191, 0.191, 0.192, 0.196, 0.198, 0.202])
    assert refs == ["R1", "R2", "R3", "R4", "R5"]  # o 5º (inciso XI) agora vai ao LLM
    assert store.asked_k == 5  # teto de trechos: custo limitado


def test_clear_winner_sends_fewer_chunks():
    # "fundamentos da República": o Art. 1º a 0,111 e o resto longe → só ele (mais barato)
    refs, _ = retrieve([0.111, 0.143, 0.156, 0.181])
    assert refs == ["R1"]


def test_not_found_gate_still_uses_the_best_chunk():
    # o "não sei" continua decidido pelo melhor trecho: fora do tema não passa nada
    refs, _ = retrieve([0.187, 0.190, 0.195])
    assert refs == []


def test_window_is_inclusive_at_the_edge():
    refs, _ = retrieve([0.150, 0.180, 0.1801])
    assert refs == ["R1", "R2"]


class Embedder:
    def __init__(self, model):
        self.embed_model = model

    def embed_query(self, q):
        return [0.0]


def test_window_is_per_embedding_model():
    # cada modelo tem a sua escala de distância: janela só onde foi calibrada
    e5 = make_retriever(FakeStore([]), Embedder("intfloat/multilingual-e5-large"))
    gemini = make_retriever(FakeStore([]), Embedder("gemini-embedding-001"))
    assert (e5.k, e5.window) == (K_MAX, 0.03)
    assert (gemini.k, gemini.window) == (K_FIXED, None)  # comportamento antigo


def test_each_part_of_a_split_article_is_its_own_citation():
    # achado no teste de ponta a ponta: a resposta citava "Art. 5º, incisos I a XI", mas a
    # lista de citações juntava as partes pela referência e mostrava só a 1ª (LXVII a LXXII):
    # o trecho para conferir era o errado
    from langchain_core.documents import Document

    from src.lc.chain import citations_of

    def part(p):
        meta = {"subject": "dc", "source": "cf.txt", "reference": "Art. 5º", "part": p}
        return Document(page_content=f"texto {p}", metadata=meta)

    docs = [part("incisos LXVII a LXXII"), part("incisos I a XI"), part("incisos I a XI")]
    cites = citations_of(docs)
    assert [c["label"] for c in cites] == [
        "Art. 5º, incisos LXVII a LXXII",
        "Art. 5º, incisos I a XI",
    ]
    assert cites[1]["excerpt"] == "texto incisos I a XI"
