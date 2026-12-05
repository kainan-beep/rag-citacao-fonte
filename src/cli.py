"""Linha de comando.

python -m src.cli index                          sincroniza assets/data/ (só o que mudou)
python -m src.cli watch                          observa assets/data/ e sincroniza a cada mudança
python -m src.cli ask "pergunta"                 responde citando as fontes (LangChain)
python -m src.cli ask "pergunta" --subject X     só busca na matéria X (nome da pasta)
python -m src.cli eval [--limit N] [--pause S]   LLM-as-a-Judge (config/eval/questions.jsonl)
python -m src.cli chat [--user nome]             conversa com memória e agentes
                                                 (explica, cria questão, corrige)
python -m src.cli poc [--limit 10]                mede latência, tokens e custo do RAG (Groq)
python -m src.cli calibrate                      mede o limite do "não sei" do modelo de embedding
python -m src.cli scale                          busca com e sem o material privado (só números)
python -m src.cli router-eval                    confere o roteador (config/eval/)
python -m src.cli serve [--host] [--port 8000]   sobe a API HTTP (documentação em /docs)
"""

import argparse
import logging
import os
from contextlib import closing

from src.embeddings import make_embedder, storage_paths
from src.ingest.incremental import sync_directory
from src.ingest.registry import Registry
from src.ingest.watcher import watch
from src.llm_client import GeminiClient, retry_on_quota
from src.paths import DATA_DIR, EVAL_DIR, REPORT_PATH, RESULTS_DIR
from src.retrieval.store import VectorStore


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    # bibliotecas barulhentas: só avisos
    for noisy in ("httpx", "google_genai", "langchain_google_genai"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    parser = argparse.ArgumentParser(description="RAG com citação de fonte")
    sub = parser.add_subparsers(dest="command", required=True)
    ix = sub.add_parser("index", help="sincroniza assets/data/ (incremental)")
    ix.add_argument(
        "--include-private",
        action="store_true",
        help="inclui assets/data/private/ (com Gemini, o texto vai para a API: veja os termos)",
    )
    sub.add_parser("watch", help="observa assets/data/ e sincroniza a cada mudança")
    ask = sub.add_parser("ask", help="faz uma pergunta")
    ask.add_argument("question")
    ask.add_argument("--subject", help="filtra por matéria (nome da pasta em assets/data/)")
    ev = sub.add_parser("eval", help="avalia o RAG com LLM-as-a-Judge")
    ev.add_argument("--limit", type=int, help="só as N primeiras perguntas (teste rápido)")
    ev.add_argument("--pause", type=float, default=2.0, help="segundos entre perguntas (cota)")
    pc = sub.add_parser("poc", help="mede latência, tokens e custo por pergunta")
    pc.add_argument("--limit", type=int, default=10)
    sub.add_parser("calibrate", help="mede o limite do 'não sei' para o modelo de embedding")
    sub.add_parser("scale", help="busca no índice público vs. no local completo (só números)")
    sub.add_parser("router-eval", help="confere o roteador em config/eval/router_cases.jsonl")
    sv = sub.add_parser("serve", help="sobe a API HTTP (documentação em /docs)")
    # padrão 127.0.0.1: só esta máquina. 0.0.0.0 só dentro do container (o -p limita o acesso)
    sv.add_argument("--host", default="127.0.0.1")
    sv.add_argument("--port", type=int, default=8000)
    sv.add_argument("--ssl-certfile", help="certificado (PEM) para servir em HTTPS")
    sv.add_argument("--ssl-keyfile", help="chave privada (PEM) do certificado")
    sv.add_argument(
        "--behind-tls-proxy",
        action="store_true",
        help="o HTTPS é feito por um proxy na frente (nginx, Caddy, balanceador da nuvem)",
    )
    ch = sub.add_parser("chat", help="conversa com memória por aluno")
    ch.add_argument("--user", default="aluno-demo", help="id do aluno (use nomes fictícios)")
    args = parser.parse_args()

    embedder = make_embedder()  # padrão: local (EMBED_PROVIDER=gemini usa a API do Google)
    vectors_path, registry_path = storage_paths()
    store = VectorStore.persistent(vectors_path)
    try:
        run_command(args, embedder, store, registry_path)
    finally:
        store.close()  # conexão SQLite sempre fechada, mesmo se o comando falhar


def run_command(args, embedder, store: VectorStore, registry_path: str) -> None:
    if args.command == "ask":
        from src.lc.chain import ask as lc_ask
        from src.lc.chain import rag_chat
        from src.lc.retriever import make_retriever

        retriever = make_retriever(store, embedder, subject=args.subject)
        chat, _ = rag_chat()
        # mesma retentativa do eval: espera em 429 (cota por minuto) e 503 (sobrecarga)
        result = retry_on_quota(lambda: lc_ask(args.question, retriever, chat))
        print(result.answer)
        print("\nCitações:")
        for c in result.citations:
            print(f"  - [{c['subject']}] {c['reference']} — {c['source']}")
        return

    if args.command in ("eval", "poc", "calibrate"):
        # números publicados: sempre sobre o índice só com material público
        # e com o limite calibrado para ele: vazio (não pop), senão um load_dotenv() posterior
        # recolocaria o valor do .env
        os.environ["RAG_DISTANCE_LIMIT"] = ""
        with closing(public_index(embedder)) as public:
            if args.command == "eval":
                run_eval_command(embedder, public, args.limit, args.pause)
            elif args.command == "poc":
                run_poc_command(embedder, public, args.limit)
            else:
                run_calibrate_command(embedder, public)
        return

    if args.command == "scale":
        with closing(public_index(embedder)) as public:
            run_scale_command(embedder, public, store)
        return

    if args.command == "serve":
        import uvicorn

        uvicorn.run("src.api.app:app", **serve_options(args))
        return

    if args.command == "router-eval":
        from src.eval.router_eval import accuracy, evaluate_router, load_cases, save_result
        from src.lc.chain import json_generator

        generate_json, model = json_generator()
        rows = evaluate_router(load_cases(EVAL_DIR / "router_cases.jsonl"), generate_json)
        for r in rows:
            mark = "OK" if r["ok"] else "XX"
            ctx = " [com contexto]" if r["context"] else ""
            print(f"{mark} {r['got']:14} | {r['message']}{ctx}")
            for issue in r["issues"]:
                print(f"     ↳ {issue}")
        ok, total = accuracy(rows)
        print(f"Roteador ({model}): {ok}/{total}")
        print(f"Resultado: {save_result(rows, model, RESULTS_DIR)}")
        return

    if args.command == "chat":
        run_chat(embedder, store, args.user)
        return

    registry = Registry(registry_path)
    try:
        private = getattr(args, "include_private", False)
        if private and not getattr(embedder, "runs_locally", False):
            print(
                "Atenção: incluindo assets/data/private/. O texto será enviado à API de "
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
    from src.lc.chain import rag_chat
    from src.lc.retriever import make_retriever
    from src.memory.session import RagSession
    from src.memory.store import MemoryStore

    retriever = make_retriever(store, embedder)
    chat, model = rag_chat()
    from src.memory.rewrite import rewrite_question

    session = RagSession(
        MemoryStore(),
        user_id,
        lambda q, student: retry_on_quota(lambda: lc_ask(q, retriever, chat, student)),
        rewrite_fn=lambda q, history: rewrite_question(q, history, chat),
    )
    from src.agents.orchestrator import RagAgent
    from src.lc.chain import json_generator

    generate_json, _ = json_generator()
    agent = RagAgent(session, retriever, generate_json)
    print(f"RAG ({model}) · aluno: {user_id}. {CHAT_HELP}")
    hello = session.start()
    if hello:
        print(f"\nRAG: {hello}")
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
            print("RAG: " + session.record_result(reference.strip(), command == "/acertei"))
            continue
        session.last_standalone = line
        reply = agent.handle(line)
        print(f"[{reply.agent} · rota: {reply.route_via}]")
        if reply.agent == "explicador" and session.last_standalone != line:
            print(f"(entendi como: {session.last_standalone})")
        print(f"RAG: {reply.text}")
        if reply.citations:
            print("Citações: " + ", ".join(reply.citations))


def run_eval_command(embedder, store: VectorStore, limit: int | None, pause: float):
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
    from src.lc.chain import PROMPT_PATH, rag_chat
    from src.lc.chain import ask as lc_ask
    from src.lc.retriever import make_retriever

    items = load_questions(EVAL_DIR / "questions.jsonl")[:limit]
    checkpoint = RESULTS_DIR / "partial.jsonl"
    checkpoint.parent.mkdir(parents=True, exist_ok=True)
    if checkpoint.exists():
        print(f"Retomando de {checkpoint} (apague o arquivo para recomeçar do zero)")
    retriever = make_retriever(store, embedder)
    chat, rag_model = rag_chat()

    # juiz: Groq (outra família de modelo, mais cota) se houver chave; senão, o Gemini
    from src.groq_client import GroqClient

    groq = GroqClient.from_env("GROQ_JUDGE_MODEL", "openai/gpt-oss-120b")
    if groq:
        judge_generate, judge_model = groq.generate_json, f"groq:{groq.model}"
    else:
        gemini = GeminiClient()  # sem Groq, o juiz é o Gemini (exige GEMINI_API_KEY)
        judge_generate = gemini.generate_json
        judge_model = os.environ.get("GEMINI_JUDGE_MODEL", gemini.chat_model)
    print(f"RAG: {rag_model} · Juiz: {judge_model}")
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
        "chat_model": rag_model,
        "judge_model": judge_model,
        "embed_model": embedder.embed_model,
        "prompts_hash": file_fingerprint(PROMPT_PATH, JUDGE_PROMPT),
    }
    json_path = save(rows, summary, meta, RESULTS_DIR)
    report = REPORT_PATH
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
    from src.lc.chain import build_answer_chain, format_docs, groq_default_model
    from src.lc.retriever import make_retriever

    groq = GroqClient.from_env("GROQ_RAG_MODEL", groq_default_model())
    if groq is None:
        raise SystemExit("poc precisa de GROQ_API_KEY no .env")
    # preços do site da Groq (mudam com o tempo): ficam no .env, não no código
    prices = Prices(
        float(os.environ.get("PRICE_INPUT_PER_M", "0.80")),
        float(os.environ.get("PRICE_OUTPUT_PER_M", "4.00")),
    )
    chain = build_answer_chain(groq.as_runnable())
    items = load_questions(EVAL_DIR / "questions.jsonl")[:limit]

    retriever = make_retriever(store, embedder)

    def retrieve(item):
        return retriever.invoke(item["question"])

    def answer(item, docs):
        ctx = format_docs(docs)
        return chain.invoke({"context": ctx, "question": item["question"], "student": ""})

    rows = measure(items, retrieve, answer, lambda: groq.last_usage)
    for r in rows:
        print(r)
    summary = summarize(rows, prices)
    from datetime import datetime

    result = {
        "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "rag_model": f"groq:{groq.model}",
        "embed_model": embedder.embed_model,
        "prices_usd_per_1m": {"input": prices.input_per_m, "output": prices.output_per_m},
        "rows": rows,
        "summary": {k: round(v, 3) for k, v in summary.items()},
    }
    out = RESULTS_DIR / f"poc-{datetime.now():%Y-%m-%d}.json"
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result["summary"], indent=2))
    print(f"Resultado salvo em {out}")


def serve_options(args) -> dict:
    """Confere a configuração de rede antes de subir. Fora da máquina, a API exige:
    chave (senão fica aberta) e HTTPS (senão a chave trafega em texto e quem escuta a copia).
    """
    from pathlib import Path

    from src.api.auth import is_local_host, is_public_demo, load_api_keys

    tls_files = (args.ssl_certfile, args.ssl_keyfile)
    if any(tls_files) and not all(tls_files):
        raise SystemExit("HTTPS precisa de --ssl-certfile e --ssl-keyfile juntos")
    missing = [f for f in tls_files if f and not Path(f).is_file()]
    if missing:
        raise SystemExit(f"arquivo de ssl não encontrado: {missing[0]}")
    if not is_local_host(args.host):
        # demo pública: aberta de propósito, com limite por IP e teto diário (decisão 0008)
        if not load_api_keys() and not is_public_demo():
            raise SystemExit(
                f"--host {args.host} expõe a API na rede: configure RAG_API_KEYS no .env "
                "(ou use --host 127.0.0.1)"
            )
        if not all(tls_files) and not args.behind_tls_proxy:
            raise SystemExit(
                f"--host {args.host} sem HTTPS: a chave trafegaria em texto. Use "
                "--ssl-certfile/--ssl-keyfile, ou --behind-tls-proxy se um proxy faz o HTTPS"
            )
    options = {"host": args.host, "port": args.port}
    if all(tls_files):
        options |= {"ssl_certfile": args.ssl_certfile, "ssl_keyfile": args.ssl_keyfile}
    return options


def public_index(embedder) -> VectorStore:
    """Índice só com o material público (sem assets/data/private/).

    Eval, PoC e calibração mandam trechos para LLMs externos e geram números publicados no
    README: precisam rodar sobre o material que está no repositório, igual para qualquer um.
    """
    vectors_path, registry_path = storage_paths()
    store = VectorStore(vectors_path.replace(".db", "-public.db"))
    registry = Registry(registry_path.replace(".db", "-public.db"))
    try:
        sync_directory(DATA_DIR, embedder, store, registry)  # incremental: só o que mudou
    finally:
        registry.close()
    return store


def run_calibrate_command(embedder, store: VectorStore) -> None:
    import json
    from datetime import date

    from src.embeddings import calibrate
    from src.eval.run_eval import load_questions

    def nearest(question: str) -> float:
        return store.search(embedder.embed_query(question), k=1)[0].distance

    items = load_questions(EVAL_DIR / "questions.jsonl")
    off_topic = load_questions(EVAL_DIR / "off_topic.jsonl")
    inside = [nearest(q["question"]) for q in items if q["subject"] != "fora-do-material"]
    outside = [nearest(q["question"]) for q in items if q["subject"] == "fora-do-material"]
    outside += [nearest(q["question"]) for q in off_topic]
    limit, margin = calibrate(inside, outside)
    result = {
        "date": date.today().isoformat(),
        "embed_model": embedder.embed_model,
        "inside": {"count": len(inside), "max": round(max(inside), 3)},
        "outside": {"count": len(outside), "min": round(min(outside), 3)},
        "limit": round(limit, 3),
        "margin": round(margin, 3),
    }
    slug = embedder.embed_model.replace("/", "_")
    out = RESULTS_DIR / f"threshold-{slug}.json"
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    print(f"Registre {limit:.3f} em DISTANCE_LIMITS (src/embeddings.py). Salvo em {out}")


def run_scale_command(embedder, public: VectorStore, full: VectorStore) -> None:
    """Mesmas perguntas públicas em dois índices: só o público e o local completo.

    Só busca (sem LLM): os PDFs privados nunca saem da máquina. O JSON guarda só números.
    """
    import json
    from datetime import date

    from src import embeddings
    from src.eval.run_eval import load_questions
    from src.eval.scale import PRIVATE_PREFIX, measure_scale

    items = load_questions(EVAL_DIR / "questions.jsonl")
    off_topic = load_questions(EVAL_DIR / "off_topic.jsonl")
    # limite do índice completo (pode vir de RAG_DISTANCE_LIMIT) e o calibrado no público
    full_limit = embeddings.max_distance_for(embedder.embed_model)
    override = os.environ.get("RAG_DISTANCE_LIMIT", "")
    os.environ["RAG_DISTANCE_LIMIT"] = ""
    try:
        public_limit = embeddings.max_distance_for(embedder.embed_model)
    finally:
        if override:
            os.environ["RAG_DISTANCE_LIMIT"] = override
    queries = {q["question"]: embedder.embed_query(q["question"]) for q in items + off_topic}

    def measure(store: VectorStore, limit: float) -> dict:
        summary = measure_scale(items, off_topic, lambda q: store.search(queries[q], k=3), limit)
        private = store.count_source_prefix(PRIVATE_PREFIX)
        return {"limit": limit, "chunks": store.count(), "private_chunks": private} | summary

    result = {
        "date": date.today().isoformat(),
        "embed_model": embedder.embed_model,
        "public": measure(public, public_limit),
        "full": measure(full, public_limit),
    }
    if full_limit != public_limit:
        result["full_recalibrated"] = measure(full, full_limit)
    out = RESULTS_DIR / f"scale-{result['date']}.json"
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    print(f"Resultado salvo em {out}")


if __name__ == "__main__":
    main()
