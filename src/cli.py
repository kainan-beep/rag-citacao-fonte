"""Linha de comando.

python -m src.cli index            sincroniza data/ (só o que mudou)
python -m src.cli watch            fica observando data/ e sincroniza a cada mudança
python -m src.cli ask "pergunta"   responde citando a fonte
"""

import argparse
import logging
from pathlib import Path

from src.ingest.incremental import sync_directory
from src.ingest.registry import Registry
from src.ingest.watcher import watch
from src.llm_client import GeminiClient
from src.rag import answer
from src.retrieval.store import VectorStore

DATA_DIR = Path("data")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    # bibliotecas barulhentas: só avisos
    for noisy in ("httpx", "google_genai"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    parser = argparse.ArgumentParser(description="Tutor de estudos com RAG")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("index", help="sincroniza data/ (incremental)")
    sub.add_parser("watch", help="observa data/ e sincroniza a cada mudança")
    ask = sub.add_parser("ask", help="faz uma pergunta")
    ask.add_argument("question")
    args = parser.parse_args()

    llm = GeminiClient()
    store = VectorStore.persistent()

    if args.command == "ask":
        result = answer(args.question, llm, store)
        print(result.text)
        print("\nFontes recuperadas:")
        for s in result.sources:
            print(f"  - {s['reference']} — {s['source']}")
        return

    registry = Registry()
    try:
        if args.command == "index":
            sync_directory(DATA_DIR, llm, store, registry)
        else:
            sync_directory(DATA_DIR, llm, store, registry)  # alinha antes de começar a observar
            watch(DATA_DIR, lambda: sync_directory(DATA_DIR, llm, store, registry))
    finally:
        registry.close()


if __name__ == "__main__":
    main()
