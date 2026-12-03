"""Linha de comando.

python -m src.cli index                          sincroniza data/ (só o que mudou)
python -m src.cli watch                          observa data/ e sincroniza a cada mudança
python -m src.cli ask "pergunta"                 responde citando as fontes (LangChain)
python -m src.cli ask "pergunta" --subject X     só busca na matéria X (nome da pasta)
"""

import argparse
import logging
from pathlib import Path

from src.ingest.incremental import sync_directory
from src.ingest.registry import Registry
from src.ingest.watcher import watch
from src.llm_client import GeminiClient
from src.retrieval.store import VectorStore

DATA_DIR = Path("data")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    # bibliotecas barulhentas: só avisos
    for noisy in ("httpx", "google_genai", "langchain_google_genai"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    parser = argparse.ArgumentParser(description="Tutor de estudos com RAG")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("index", help="sincroniza data/ (incremental)")
    sub.add_parser("watch", help="observa data/ e sincroniza a cada mudança")
    ask = sub.add_parser("ask", help="faz uma pergunta")
    ask.add_argument("question")
    ask.add_argument("--subject", help="filtra por matéria (nome da pasta em data/)")
    args = parser.parse_args()

    llm = GeminiClient()
    store = VectorStore.persistent()

    if args.command == "ask":
        from src.lc.chain import ask as lc_ask
        from src.lc.chain import gemini_chat
        from src.lc.retriever import StudyRetriever

        retriever = StudyRetriever(store=store, embed_query=llm.embed_query, subject=args.subject)
        result = lc_ask(args.question, retriever, gemini_chat())
        print(result.answer)
        print("\nCitações:")
        for c in result.citations:
            print(f"  - [{c['subject']}] {c['reference']} — {c['source']}")
        return

    registry = Registry()
    try:
        sync_directory(DATA_DIR, llm, store, registry)  # alinha antes de qualquer coisa
        if args.command == "watch":
            watch(DATA_DIR, lambda: sync_directory(DATA_DIR, llm, store, registry))
    finally:
        registry.close()


if __name__ == "__main__":
    main()
