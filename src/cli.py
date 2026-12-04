"""Linha de comando.

python -m src.cli index                          sincroniza data/ (só o que mudou)
python -m src.cli watch                          observa data/ e sincroniza a cada mudança
python -m src.cli ask "pergunta"                 responde citando as fontes (LangChain)
python -m src.cli ask "pergunta" --subject X     só busca na matéria X (nome da pasta)
python -m src.cli eval [--limit N] [--pause S]   roda o LLM-as-a-Judge em eval/questions.jsonl
python -m src.cli chat [--user nome]             conversa com memória e agentes
                                                 (explica, cria questão, corrige)
python -m src.cli poc [--limit 10]                mede latência, tokens e custo do tutor (Groq)
python -m src.cli router-eval                    confere o roteador em eval/router_cases.jsonl
python -m src.cli serve [--port 8000]            sobe a API HTTP (documentação em /docs)
"""

import argparse
import logging
from pathlib import Path

from src.embeddings import make_embedder, storage_paths
from src.ingest.incremental import sync_directory
from src.ingest.registry import Registry
from src.ingest.watcher import watch
from src.llm_client import GeminiClient, retry_on_quota
from src.retrieval.store import VectorStore

DATA_DIR = Path("data")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    # bibliotecas barulhentas: só avisos
    for noisy in ("httpx", "google_genai", "langchain_google_genai"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    parser = argparse.ArgumentParser(description="Tutor de estudos com RAG")
    sub = parser.add_subparsers(dest="command", required=True)
    ix = sub.add_parser("index", help="sincroniza data/ (incremental)")
    ix.add_argument(
        "--include-private",
        action="store_true",
        help="inclui data/private/ (o texto é enviado à API de embeddings: confira os termos)",
    )
    sub.add_parser("watch", help="observa data/ e sincroniza a cada mudança")
    ask = sub.add_parser("ask", help="faz uma pergunta")
    ask.add_argument("question")
    ask.add_argument("--subject", help="filtra por matéria (nome da pasta em data/)")
    ev = sub.add_parser("eval", help="avalia o tutor com LLM-as-a-Judge")
    ev.add_argument("--limit", type=int, help="só as N primeiras perguntas (teste rápido)")
    ev.add_argument("--pause", type=float, default=2.0, help="segundos entre perguntas (cota)")
    pc = sub.add_parser("poc", help="mede latência, tokens e custo por pergunta")
    pc.add_argument("--limit", type=int, default=10)
    sub.add_parser("router-eval", help="confere se o roteador acerta eval/router_cases.jsonl")
    sv = sub.add_parser("serve", help="sobe a API HTTP (documentação em /docs)")
    sv.add_argument("--port", type=int, default=8000)
    ch = sub.add_parser("chat", help="conversa com memória por aluno")
    ch.add_argument("--user", default="aluno-demo", help="id do aluno (use nomes fictícios)")
    args = parser.parse_args()

    llm = GeminiClient()
    embedder = make_embedder(llm)  # EMBED_PROVIDER=local: embeddings sem sair da máquina
    vectors_path, registry_path = storage_paths()
    store = VectorStore.persistent(vectors_path)

    if args.command == "ask":
        from src.lc.chain import ask as lc_ask
        from src.lc.chain import tutor_chat
        from src.lc.retriever import StudyRetriever

        retriever = StudyRetriever(
            store=store, embed_query=embedder.embed_query, subject=args.subject
        )
        chat, _ = tutor_chat()
        # mesma retentativa do eval: espera em 429 (cota por minuto) e 503 (sobrecarga)
        result = retry_on_quota(lambda: lc_ask(args.question, retriever, chat))
        print(result.answer)
        print("\nCitações:")
        for c in result.citations:
            print(f"  - [{c['subject']}] {c['reference']} — {c['source']}")
        return

    if args.command == "eval":
        run_eval_command(llm, embedder, store, args.limit, args.pause)
        return

    if args.command == "poc":
        run_poc_command(embedder, store, args.limit)
        return

    if args.command == "serve":
        import uvicorn

        # 127.0.0.1: só esta máquina acessa. Expor na rede exige autenticação (fora do escopo).
        uvicorn.run("src.api.app:app", host="127.0.0.1", port=args.port)
        return

    if args.command == "router-eval":
        from src.eval.router_eval import accuracy, evaluate_router, load_cases
        from src.lc.chain import json_generator

        generate_json, model = json_generator()
        rows = evaluate_router(load_cases(Path("eval/router_cases.jsonl")), generate_json)
        for r in rows:
            mark = "OK" if r["ok"] else "XX"
            ctx = " [com contexto]" if r["context"] else ""
            print(f"{mark} {r['got']:14} | {r['message']}{ctx}")
            for issue in r["issues"]:
                print(f"     ↳ {issue}")
        ok, total = accuracy(rows)
        print(f"Roteador ({model}): {ok}/{total}")
        return

    if args.command == "chat":
        run_chat(embedder, store, args.user)
        return

    registry = Registry(registry_path)
    try:
        private = getattr(args, "include_private", False)
        if private and embedder is llm:
            print(
                "Atenção: incluindo data/private/. O texto desses arquivos será enviado à API de "
                "embeddings (no plano gratuito, o provedor pode usar o conteúdo)."
            )
        sync_directory(DATA_DIR, embedder, store, registry, include_private=private)
        if args.command == "watch":
            watch(DATA_DIR, lambda: sync_directory(DATA_DIR, embedder, store, registry))
    finally:
        registry.close()


CHAT_HELP = (
    'Peça explicação, uma questão ("me faz uma questão sobre crase") ou correção. '
    "Atalhos: /errei <ref>, /acertei <ref>, /sair"
)


def run_chat(embedder, store: VectorStore, user_id: str) -> None:
    from src.lc.chain import ask as lc_ask
    from src.lc.chain import tutor_chat
    from src.lc.retriever import StudyRetriever
    from src.memory.session import TutorSession
    from src.memory.store import MemoryStore

    retriever = StudyRetriever(store=store, embed_query=embedder.embed_query)
    chat, model = tutor_chat()
    from src.memory.rewrite import rewrite_question

    session = TutorSession(
        MemoryStore(),
        user_id,
        lambda q, student: retry_on_quota(lambda: lc_ask(q, retriever, chat, student)),
        rewrite_fn=lambda q, history: rewrite_question(q, history, chat),
    )
    from src.agents.orchestrator import TutorAgent
    from src.lc.chain import json_generator

    generate_json, _ = json_generator()
    agent = TutorAgent(session, retriever, generate_json)
    print(f"Tutor ({model}) · aluno: {user_id}. {CHAT_HELP}")
    hello = session.start()
    if hello:
        print(f"\nTutor: {hello}")
    while True:
        try:
            line = input("\nVocê: ").strip()
        except EOFError:  # fim da entrada (ex.: roteiro de demonstração)
            break
        if not line:
            continue
        if line == "/sair":
            break
        if line.startswith(("/errei ", "/acertei ")):
            command, reference = line.split(" ", 1)
            print("Tutor: " + session.record_result(reference.strip(), command == "/acertei"))
            continue
        session.last_standalone = line
        reply = agent.handle(line)
        print(f"[{reply.agent} · rota: {reply.route_via}]")
        if reply.agent == "explicador" and session.last_standalone != line:
            print(f"(entendi como: {session.last_standalone})")
        print(f"Tutor: {reply.text}")
        if reply.citations:
            print("Citações: " + ", ".join(reply.citations))


def run_eval_command(
    llm: GeminiClient, embedder, store: VectorStore, limit: int | None, pause: float
):
    import os
    from datetime import datetime

    from src.eval.judge import JUDGE_PROMPT, judge
    from src.eval.run_eval import (
        evaluate,
        file_fingerprint,
        load_questions,
        render_markdown,
        save,
        summarize,
    )
    from src.lc.chain import PROMPT_PATH, tutor_chat
    from src.lc.chain import ask as lc_ask
    from src.lc.retriever import StudyRetriever

    items = load_questions(Path("eval/questions.jsonl"))[:limit]
    checkpoint = Path("eval/results/partial.jsonl")
    checkpoint.parent.mkdir(parents=True, exist_ok=True)
    if checkpoint.exists():
        print(f"Retomando de {checkpoint} (apague o arquivo para recomeçar do zero)")
    retriever = StudyRetriever(store=store, embed_query=embedder.embed_query)
    chat, tutor_model = tutor_chat()

    # juiz: Groq (outra família de modelo, mais cota) se houver chave; senão, o Gemini
    from src.groq_client import GroqClient

    groq = GroqClient.from_env("GROQ_JUDGE_MODEL", "openai/gpt-oss-120b")
    if groq:
        judge_generate, judge_model = groq.generate_json, f"groq:{groq.model}"
    else:
        judge_generate = llm.generate_json
        judge_model = os.environ.get("GEMINI_JUDGE_MODEL", llm.chat_model)
    print(f"Tutor: {tutor_model} · Juiz: {judge_model}")
    rows = evaluate(
        items,
        # a cadeia do LangChain também pode receber 429/503: mesma retentativa
        answer_fn=lambda q: retry_on_quota(lambda: lc_ask(q, retriever, chat)),
        judge_fn=lambda item, answer, ctx: judge(item, answer, ctx, judge_generate),
        pause=pause,
        on_progress=lambda n, total: print(f"  pergunta {n}/{total}", flush=True),
        checkpoint=checkpoint,
    )
    checkpoint.unlink()  # terminou: o resultado completo vai para o JSON final
    summary = summarize(rows)
    meta = {
        "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "chat_model": tutor_model,
        "judge_model": judge_model,
        "prompts_hash": file_fingerprint(PROMPT_PATH, JUDGE_PROMPT),
    }
    json_path = save(rows, summary, meta, Path("eval/results"))
    report = Path("docs/assets/eval-report.md")
    report.write_text(render_markdown(summary, rows, meta), encoding="utf-8")
    print()
    print(f"Notas médias: {summary['judge_avg']}")
    print(f"Citação objetiva: {summary['citation_hit_rate']:.0%} · resultados: {json_path}")
    print(f"Relatório: {report}")


def run_poc_command(embedder, store: VectorStore, limit: int) -> None:
    import json
    import os

    from src.eval.poc import Prices, measure, summarize
    from src.eval.run_eval import load_questions
    from src.groq_client import GroqClient
    from src.lc.chain import build_answer_chain, format_docs
    from src.lc.retriever import StudyRetriever

    groq = GroqClient.from_env("GROQ_TUTOR_MODEL", "qwen/qwen3.8-27b")
    if groq is None:
        raise SystemExit("poc precisa de GROQ_API_KEY no .env")
    # preços do site da Groq (mudam com o tempo): ficam no .env, não no código
    prices = Prices(
        float(os.environ.get("PRICE_INPUT_PER_M", "0.80")),
        float(os.environ.get("PRICE_OUTPUT_PER_M", "4.00")),
    )
    chain = build_answer_chain(groq.as_runnable())
    items = load_questions(Path("eval/questions.jsonl"))[:limit]

    def retrieve(item):
        # filtra pela matéria da pergunta: só material público vai para o LLM externo
        r = StudyRetriever(store=store, embed_query=embedder.embed_query, subject=item["subject"])
        return r.invoke(item["question"])

    def answer(item, docs):
        ctx = format_docs(docs)
        return chain.invoke({"context": ctx, "question": item["question"], "student": ""})

    rows = measure(items, retrieve, answer, lambda: groq.last_usage)
    for r in rows:
        print(r)
    summary = summarize(rows, prices)
    print(f"Modelo: groq:{groq.model} · preços US$/1M: {prices}")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
