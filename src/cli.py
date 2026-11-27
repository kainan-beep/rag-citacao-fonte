"""Linha de comando: `python -m src.cli index` e `python -m src.cli ask "pergunta"`."""

import argparse
from pathlib import Path

from src.llm_client import GeminiClient
from src.rag import answer, index_directory
from src.retrieval.store import VectorStore


def main() -> None:
    parser = argparse.ArgumentParser(description="Tutor de estudos com RAG")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("index", help="indexa tudo em data/")
    ask = sub.add_parser("ask", help="faz uma pergunta")
    ask.add_argument("question")
    args = parser.parse_args()

    llm = GeminiClient()
    store = VectorStore.persistent()

    if args.command == "index":
        total = index_directory(Path("data"), llm, store)
        print(f"Indexados {total} trechos. Total no banco: {store.count()}.")
    else:
        result = answer(args.question, llm, store)
        print(result.text)
        print("\nFontes recuperadas:")
        for s in result.sources:
            print(f"  - {s['reference']} — {s['source']}")


if __name__ == "__main__":
    main()
