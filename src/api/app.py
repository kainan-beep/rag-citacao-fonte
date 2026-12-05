"""API HTTP do RAG (FastAPI). Documentação automática em /docs.

Rodar: python -m src.cli serve   (ou: uvicorn src.api.app:app)

Desenho:
- Services reúne tudo que a API usa (retriever, LLMs, memória). Em produção vem do .env;
  nos testes, versões falsas. A API não sabe a diferença.
- Banco vetorial e memória são abertos POR REQUISIÇÃO: o FastAPI atende cada requisição numa
  thread, e uma conexão SQLite só pode ser usada pela thread que a criou.
- Erros nunca são engolidos: cada tipo vira um status HTTP com um código estável, e o que é
  inesperado é registrado com o traceback completo no log.
"""

import ipaddress
import logging
import math
import os
import time
from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Depends, FastAPI, Header, HTTPException, Path, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from langchain_core.retrievers import BaseRetriever
from langchain_core.runnables import Runnable

from src.agents.catalog import answer_catalog, is_catalog_question
from src.agents.grader import GradeResult, grade_choice, grade_open
from src.agents.json_call import AgentError
from src.agents.quiz import generate_quiz
from src.api.auth import is_valid_key
from src.api.metrics import Metrics
from src.api.pending import PendingQuizzes, QuizNotFound, QuizOwnedByAnother
from src.api.ratelimit import DailyCap, RateLimiter
from src.api.schemas import (
    AskRequest,
    AskResponse,
    Citation,
    ErrorResponse,
    ForgetResponse,
    GradeRequest,
    GradeResponse,
    HealthResponse,
    QuizRequest,
    QuizResponse,
)
from src.lc.chain import NOT_FOUND
from src.lc.chain import ask as lc_ask
from src.llm_client import DailyQuotaExceeded
from src.memory.session import RagSession
from src.memory.store import MemoryStore
from src.paths import ROOT
from src.retrieval.store import CatalogEntry

log = logging.getLogger(__name__)
STATIC_DIR = ROOT / "src" / "api" / "static"
# só recursos do próprio servidor: nada de CDN e nenhum script inline (barra XSS e injeção)
CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
)
# o Hugging Face Spaces mostra a app num iframe da página do Space: só ele pode emoldurar
DEMO_CSP = CSP.replace("frame-ancestors 'none'", "frame-ancestors https://huggingface.co")
DEFAULT_RATE = "30/min"  # por chave; cada /ask chama o LLM, e a cota dele é finita
DEMO_RATE = "5/min"  # por IP, na demo pública
DEMO_DAILY_CAP = "200"  # perguntas por dia, somando todos os visitantes
MAX_PENDING_QUIZZES = 1000  # limite de questões guardadas: evita a memória crescer sem fim


@dataclass
class Services:
    retriever: Callable[[str | None], BaseRetriever]  # matéria (ou None) → retriever novo
    rag: Runnable  # LLM que escreve as respostas
    rag_model: str
    generate_json: Callable[[str], str]  # LLM em modo JSON (agentes)
    rewrite: Callable[[str, list], str] | None  # reescrita da pergunta (etapa 5)
    memory_path: str  # arquivo SQLite da memória
    indexed_chunks: Callable[[], int]
    # chaves aceitas no cabeçalho X-API-Key; vazio = API aberta (o serve só deixa subir local)
    api_keys: frozenset[str] = frozenset()
    # requisições por chave (sem chave configurada, todas contam juntas); None = sem limite
    rate_limiter: RateLimiter | None = None
    # demo pública (RAG_PUBLIC_DEMO=1): sem chave, limite por IP, teto diário e memória desligada
    public_demo: bool = False
    daily_cap: DailyCap | None = None
    # inventário do índice por SQL (matéria ou None → documentos); None = desligado
    catalog: Callable[[str | None], list[CatalogEntry]] | None = None


def create_app(services: Services) -> FastAPI:
    app = FastAPI(
        title="RAG com citação de fonte",
        version="0.7.0",
        description=(
            "Responde sobre os documentos citando a fonte, cria questões de múltipla escolha "
            "e corrige respostas. Toda resposta vem com as citações usadas."
        ),
    )
    # quiz_id → (questão com o gabarito, dono). O gabarito nunca sai na resposta de /quiz, e
    # a questão lembra para quem foi criada: /grade registra o resultado na memória certa
    # mesmo que o cliente não repita o user_id.
    quizzes = PendingQuizzes(MAX_PENDING_QUIZZES)
    metrics = Metrics()

    @app.middleware("http")
    async def measure(request: Request, call_next):
        start = time.perf_counter()
        status = 500  # erro inesperado sobe como exceção daqui e vira 500 mais fora
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            route = metric_route(request.url.path)
            if route:
                seconds = time.perf_counter() - start
                not_found = getattr(request.state, "not_found", None)
                metrics.record(route, status, seconds, not_found)
                log.info("%s %s %d %.0f ms", request.method, route, status, seconds * 1000)

    # --- erros: cada tipo vira um status claro ---------------------------------------------

    @app.exception_handler(AgentError)
    async def agent_error(_: Request, exc: AgentError) -> JSONResponse:
        log.warning("saída inválida do LLM: %s", exc)
        return error(502, "llm_invalid_output", str(exc))

    @app.exception_handler(DailyQuotaExceeded)
    async def quota_error(_: Request, exc: DailyQuotaExceeded) -> JSONResponse:
        log.warning("cota diária esgotada: %s", exc)
        return error(503, "llm_quota_exceeded", str(exc))

    @app.exception_handler(Exception)
    async def unexpected(_: Request, exc: Exception) -> JSONResponse:
        if getattr(exc, "code", None) in (429, 503):  # LLM sobrecarregado após retentativas
            log.warning("LLM indisponível: %s", exc)
            return error(503, "llm_unavailable", "o modelo de linguagem está indisponível")
        log.exception("erro inesperado")  # traceback completo no log, nunca engolido
        return error(500, "internal_error", "erro inesperado; veja o log do servidor")

    # --- endpoints -------------------------------------------------------------------------

    def require_key(request: Request, x_api_key: str | None = Header(default=None)) -> None:
        has_key = bool(services.api_keys) and is_valid_key(x_api_key, services.api_keys)
        visitor = services.public_demo and not has_key
        request.state.visitor = visitor  # os endpoints desligam a memória para visitantes
        if services.api_keys and not has_key and not visitor:
            raise HTTPException(401, "chave de API ausente ou inválida")
        if has_key and services.public_demo:
            return  # na demo, o limite é por visitante; quem tem chave (o dono) passa direto
        if services.rate_limiter:
            # chave já validada: quem erra a chave leva 401 e não gasta a cota de ninguém
            bucket = f"ip:{client_ip(request)}" if visitor else (x_api_key or "local")
            wait = services.rate_limiter.check(bucket)
            if wait is not None:
                raise HTTPException(
                    429,
                    "limite de requisições atingido; tente de novo mais tarde",
                    headers={"Retry-After": str(math.ceil(wait))},
                )

    protected = [Depends(require_key)]

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    def demo_page() -> FileResponse:
        """Página de demonstração: sem dado nenhum, por isso sem chave (o /ask pede)."""
        return FileResponse(
            STATIC_DIR / "index.html",
            headers={
                "Content-Security-Policy": DEMO_CSP if services.public_demo else CSP,
                "X-Content-Type-Options": "nosniff",
            },
        )

    @app.get("/metrics", tags=["sistema"])
    def get_metrics() -> dict:
        """Por endpoint: requisições, status, latência (p50/p95/max, em ms, das últimas 1.000)
        e, no /ask, a taxa de "não encontrei". Sem dado de usuário, por isso aberto como /health.
        """
        return metrics.snapshot()

    @app.get("/metrics/prometheus", tags=["sistema"], response_class=PlainTextResponse)
    def get_prometheus() -> PlainTextResponse:
        """As mesmas métricas no formato que o Prometheus coleta (contadores e histograma
        cumulativos). Configure um scrape_config apontando para esta rota."""
        return PlainTextResponse(
            metrics.prometheus(), media_type="text/plain; version=0.0.4; charset=utf-8"
        )

    @app.get("/health", response_model=HealthResponse, tags=["sistema"])
    def health() -> HealthResponse:
        return HealthResponse(
            indexed_chunks=services.indexed_chunks(), rag_model=services.rag_model
        )

    @app.post(
        "/ask",
        response_model=AskResponse,
        responses=_docs(401, 403, 429, 502, 503),
        dependencies=protected,
        tags=["rag"],
    )
    def ask(body: AskRequest, request: Request) -> AskResponse:
        """Explica, citando a fonte. Com user_id, usa a memória (histórico e erros)."""
        admit_visitor(request, body.user_id, services.daily_cap)
        # "quantos artigos tem?": SQL nos metadados, sem LLM. A regex decide antes: a consulta
        # varre o índice todo e não pode rodar em toda pergunta
        if services.catalog and is_catalog_question(body.question):
            inventory = answer_catalog(body.question, services.catalog(body.subject))
            request.state.not_found = False
            return AskResponse(answer=inventory, citations=[], agent="catalogo")
        retriever = services.retriever(body.subject)
        if body.user_id is None:
            result = lc_ask(body.question, retriever, services.rag)
            return AskResponse(
                answer=result.answer,
                citations=_cites(result.citations),
                not_found=_mark_not_found(request, result.answer),
            )
        with _session(body.user_id, retriever) as session:
            result = session.ask(body.question)
            understood = (
                session.last_standalone if session.last_standalone != body.question else None
            )
            return AskResponse(
                answer=result.answer,
                citations=_cites(result.citations),
                not_found=_mark_not_found(request, result.answer),
                understood_as=understood,
            )

    @app.post(
        "/quiz",
        response_model=QuizResponse,
        responses=_docs(401, 403, 429, 502, 503),
        dependencies=protected,
        tags=["rag"],
    )
    def quiz(body: QuizRequest, request: Request) -> QuizResponse:
        """Cria uma questão de múltipla escolha. O gabarito fica no servidor."""
        admit_visitor(request, body.user_id, services.daily_cap)
        q = generate_quiz(body.topic, services.retriever(None), services.generate_json)
        quiz_id = quizzes.add(q, body.user_id)
        if body.user_id:
            _log(body.user_id, q.subject, q.base_reference, "asked")
        return QuizResponse(
            quiz_id=quiz_id, statement=q.statement, options=q.options, reference=q.reference
        )

    @app.post(
        "/grade",
        response_model=GradeResponse,
        responses=_docs(401, 403, 404, 429, 502, 503),
        dependencies=protected,
        tags=["rag"],
    )
    def grade(body: GradeRequest, request: Request) -> GradeResponse:
        """Corrige a resposta de uma questão (quiz_id + choice) ou uma afirmação (answer)."""
        admit_visitor(request, body.user_id, services.daily_cap)
        correct_choice = None
        user_id = body.user_id
        if body.quiz_id is not None:
            try:  # cada questão é corrigida uma vez, e só por quem a recebeu
                q, owner = quizzes.take(body.quiz_id, user_id)
            except QuizNotFound:
                raise HTTPException(
                    404, "questão não encontrada (já corrigida ou expirada)"
                ) from None
            except QuizOwnedByAnother:
                # senão o acerto de outra pessoa entraria na memória deste aluno
                raise HTTPException(403, "esta questão foi criada para outro aluno") from None
            user_id = user_id or owner  # a questão sabe para quem foi criada
            g: GradeResult = grade_choice(q, body.choice)
            correct_choice = q.correct
        else:
            g = grade_open(body.answer, services.retriever(None), services.generate_json)
        if user_id and g.outcome and g.base_reference:
            _log(user_id, g.subject, g.base_reference, g.outcome)
        return GradeResponse(
            verdict=g.verdict.value,
            explanation=g.explanation,
            reference=g.reference,
            correct_choice=correct_choice,
        )

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, exc: HTTPException) -> JSONResponse:
        codes = {
            401: "unauthorized",
            403: "forbidden",
            404: "not_found",
            429: "rate_limited",
            503: "demo_paused",
        }
        response = error(exc.status_code, codes.get(exc.status_code, "http_error"), str(exc.detail))
        response.headers.update(exc.headers or {})  # ex.: Retry-After no 429
        return response

    @app.delete(
        "/memory/{user_id}",
        response_model=ForgetResponse,
        responses=_docs(401, 403, 429),
        dependencies=protected,
        tags=["privacidade"],
    )
    def forget(
        request: Request,
        user_id: str = Path(max_length=64, pattern=r"^[a-zA-Z0-9_-]+$"),
    ) -> ForgetResponse:
        """Apaga a memória de um aluno: conversa e histórico de estudo (LGPD, art. 18, VI)."""
        if getattr(request.state, "visitor", False):
            raise HTTPException(403, "na demo pública não há memória; apagar exige chave")
        # a questão pendente lembra a dona: corrigida depois, gravaria de novo na memória
        quizzes.drop_owner(user_id)
        store = MemoryStore(services.memory_path)
        try:
            return ForgetResponse(user_id=user_id, deleted=store.forget(user_id))
        finally:
            store.close()

    # --- auxiliares ------------------------------------------------------------------------

    class _session:  # noqa: N801 (usado como "with _session(...) as s")
        def __init__(self, user_id: str, retriever: BaseRetriever) -> None:
            self.store = MemoryStore(services.memory_path)
            self.session = RagSession(
                self.store,
                user_id,
                lambda q, student: lc_ask(q, retriever, services.rag, student),
                rewrite_fn=services.rewrite,
            )

        def __enter__(self) -> RagSession:
            return self.session

        def __exit__(self, *_) -> None:
            self.store.close()

    def _log(user_id: str, subject: str, reference: str, outcome: str) -> None:
        store = MemoryStore(services.memory_path)
        try:
            store.log_study(user_id, subject, reference, outcome)
        finally:
            store.close()

    return app


MEASURED = {"/ask", "/quiz", "/grade", "/health"}


def _mark_not_found(request: Request, answer: str) -> bool:
    """Calcula o not_found da resposta e o deixa no request para a métrica do middleware."""
    request.state.not_found = _not_found(answer)
    return request.state.not_found


def metric_route(path: str) -> str | None:
    """Rota "molde" para a métrica. URL desconhecida não conta: cada caminho inventado por
    robô viraria uma linha nova, e a memória cresceria sem fim. /metrics não mede a si mesmo."""
    if path in MEASURED:
        return path
    if path.startswith("/memory/"):
        return "/memory/{user_id}"  # sem o id: a métrica não guarda quem pediu
    return None


def client_ip(request: Request) -> str:
    """IP do visitante atrás do proxy do Space: o ÚLTIMO item do X-Forwarded-For.

    O proxy acrescenta o IP real no fim; o começo da lista vem do próprio visitante e pode ser
    inventado. Contar pelo primeiro deixaria cada requisição fugir do limite com um "IP" novo.
    """
    forwarded = request.headers.get("x-forwarded-for", "")
    hops = [h.strip() for h in forwarded.split(",") if h.strip()]
    ip = hops[-1] if hops else (request.client.host if request.client else "desconhecido")
    return ip_bucket(ip)


def ip_bucket(ip: str) -> str:
    """IPv6 conta pelo prefixo /64: um único acesso recebe 2^64 endereços, e contar por
    endereço deixaria a mesma pessoa trocar de IP a cada pergunta. IPv4 conta por endereço."""
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    if addr.version == 6:
        return str(ipaddress.ip_network(f"{addr}/64", strict=False))
    return str(addr)


def admit_visitor(request: Request, user_id: str | None, cap: DailyCap | None) -> None:
    """Freios da demo que dependem do corpo do pedido, na ordem certa: primeiro recusa o que
    não vai rodar (memória), só depois gasta uma vaga do teto diário. Ao contrário, um 403
    consumiria vaga e pausaria a demo antes da hora.
    """
    if not getattr(request.state, "visitor", False):
        return
    if user_id:
        raise HTTPException(403, "memória por usuário desligada na demo pública")
    wait = cap.check() if cap else None
    if wait is not None:
        raise HTTPException(
            503,
            "a demo atingiu o limite de perguntas de hoje; volta à meia-noite (UTC)",
            headers={"Retry-After": str(math.ceil(wait))},
        )


def error(status: int, code: str, detail: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": code, "detail": detail})


# o trecho inteiro que o LLM recebeu (lei: até 2.000 + caput); o teto só barra exagero
MAX_EXCERPT = 4000


def _cites(citations: list[dict]) -> list[Citation]:
    return [Citation(**c | {"excerpt": _trim(c.get("excerpt", ""))}) for c in citations]


def _trim(text: str) -> str:
    return text if len(text) <= MAX_EXCERPT else text[:MAX_EXCERPT] + "…"


def _not_found(answer: str) -> bool:
    return NOT_FOUND in answer


def _docs(*statuses: int) -> dict:
    """Erros possíveis de cada endpoint, para aparecerem no /docs."""
    return {s: {"model": ErrorResponse} for s in statuses}


def build_services() -> Services:
    """Serviços reais, a partir do .env (os mesmos do comando chat)."""
    from src.api.auth import is_public_demo, load_api_keys
    from src.api.ratelimit import parse_rate
    from src.embeddings import make_embedder, storage_paths
    from src.lc.chain import json_generator, rag_chat
    from src.lc.retriever import make_retriever
    from src.memory.rewrite import rewrite_question
    from src.retrieval.store import VectorStore

    demo = is_public_demo()
    # na demo o limite vale por IP (RAG_DEMO_RATE); fora dela, por chave (RAG_RATE_LIMIT)
    rate_var, rate_default = (
        ("RAG_DEMO_RATE", DEMO_RATE) if demo else ("RAG_RATE_LIMIT", DEFAULT_RATE)
    )
    # confere a chave da memória na subida: chave errada falha agora, não na 1ª pergunta
    MemoryStore("memory.db").close()
    embedder = make_embedder()
    vectors_path, _ = storage_paths()
    rag, rag_model = rag_chat()
    generate_json, _ = json_generator()

    def retriever(subject: str | None) -> BaseRetriever:
        # banco aberto por requisição (ver a docstring do módulo)
        return make_retriever(VectorStore.persistent(vectors_path), embedder, subject=subject)

    def catalog(subject: str | None) -> list[CatalogEntry]:
        store = VectorStore.persistent(vectors_path)
        try:
            return store.catalog(subject)
        finally:
            store.close()

    def count() -> int:
        store = VectorStore.persistent(vectors_path)
        try:
            return store.count()
        finally:
            store.close()

    return Services(
        retriever=retriever,
        rag=rag,
        rag_model=rag_model,
        generate_json=generate_json,
        rewrite=lambda q, history: rewrite_question(q, history, rag),
        memory_path="memory.db",
        indexed_chunks=count,
        catalog=catalog,
        api_keys=load_api_keys(),
        rate_limiter=RateLimiter(*parse_rate(os.environ.get(rate_var, rate_default))),
        public_demo=demo,
        daily_cap=DailyCap(int(os.environ.get("RAG_DEMO_DAILY_CAP", DEMO_DAILY_CAP)))
        if demo
        else None,
    )


def __getattr__(name: str):
    # "uvicorn src.api.app:app" pede o atributo app: só então montamos os serviços reais
    # (importar o módulo nos testes não exige .env nem chave de API)
    if name == "app":
        return create_app(build_services())
    raise AttributeError(name)
