"""O RAG em si: indexar o material e responder perguntas citando a fonte."""

from dataclasses import dataclass
from pathlib import Path

from src.ingest.loader import load_chunks
from src.llm_client import LLMClient
from src.retrieval.store import SearchResult, VectorStore

PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "answer.md"
NOT_FOUND = "Não sei com base no material."
# Acima desta distância, o trecho é considerado sem relação com a pergunta.
# Valor inicial; vamos calibrar olhando distâncias reais (anotar em docs/journey.md).
MAX_DISTANCE = 0.5


@dataclass
class Answer:
    text: str
    sources: list[dict]  # metadados dos trechos usados (para citar)


def index_directory(data_dir: Path, llm: LLMClient, store: VectorStore) -> int:
    chunks = load_chunks(data_dir)
    embeddings = llm.embed_documents([c.text for c in chunks])
    store.upsert(chunks, embeddings)
    return len(chunks)


def format_context(results: list[SearchResult]) -> str:
    # cada trecho vai com sua referência, para o LLM saber o que citar
    return "\n\n".join(
        f'<trecho referencia="{r.metadata["reference"]}" arquivo="{r.metadata["source"]}">\n'
        f"{r.text}\n</trecho>"
        for r in results
    )


def answer(
    question: str,
    llm: LLMClient,
    store: VectorStore,
    k: int = 3,
    max_distance: float = MAX_DISTANCE,
) -> Answer:
    results = store.search(llm.embed_query(question), k=k)
    relevant = [r for r in results if r.distance <= max_distance]
    if not relevant:
        # nenhum trecho parecido: nem chama o LLM (economiza e evita resposta inventada)
        return Answer(NOT_FOUND, [])
    prompt = PROMPT_PATH.read_text(encoding="utf-8").format(
        context=format_context(relevant), question=question
    )
    return Answer(llm.generate(prompt), [r.metadata for r in relevant])
