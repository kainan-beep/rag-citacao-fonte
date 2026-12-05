"""Testes da API (etapa 7) com serviços falsos: sem rede, sem chave, sem cota."""

import json

import pytest
from fastapi.testclient import TestClient
from langchain_core.runnables import RunnableLambda

from src.agents.json_call import AgentError
from src.api.app import Services, create_app
from src.llm_client import DailyQuotaExceeded
from src.memory.store import MemoryStore
from tests.test_agents import ART5_XLII, QUIZ, FakeRetriever


def make_client(tmp_path, json_replies=(), rag_reply="Resposta [Art. 5º — cf.txt]", **over):
    queue = [json.dumps(r) if not isinstance(r, str) else r for r in json_replies]

    def generate_json(prompt):
        return queue.pop(0)

    services = Services(
        retriever=lambda subject: FakeRetriever(docs=[ART5_XLII]),
        rag=RunnableLambda(lambda prompt_value: rag_reply),
        rag_model="fake-model",
        generate_json=generate_json,
        rewrite=None,
        memory_path=str(tmp_path / "memory.db"),
        indexed_chunks=lambda: 28,
    )
    for key, value in over.items():
        setattr(services, key, value)
    return TestClient(create_app(services), raise_server_exceptions=False)


def test_health(tmp_path):
    r = make_client(tmp_path).get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "indexed_chunks": 28, "rag_model": "fake-model"}


def test_ask_returns_answer_and_citations(tmp_path):
    r = make_client(tmp_path).post("/ask", json={"question": "O racismo prescreve?"})
    assert r.status_code == 200
    body = r.json()
    assert body["agent"] == "explicador"
    assert [{k: c[k] for k in ("subject", "reference", "source")} for c in body["citations"]] == [
        {"subject": "direito-constitucional", "reference": "Art. 5º", "source": "cf.txt"}
    ]


@pytest.mark.parametrize(
    "payload",
    [
        {},  # campo obrigatório ausente
        {"question": "oi"},  # curta demais
        {"question": "x" * 501},  # longa demais
        {"question": "O racismo prescreve?", "user_id": "nome com espaço"},  # id inválido
    ],
)
def test_ask_rejects_invalid_input_with_clear_422(tmp_path, payload):
    r = make_client(tmp_path).post("/ask", json=payload)
    assert r.status_code == 422
    assert r.json()["detail"]  # o FastAPI diz qual campo e por quê


def test_quiz_hides_the_answer_and_grade_reveals_it_once(tmp_path):
    client = make_client(tmp_path, json_replies=[QUIZ])
    quiz = client.post("/quiz", json={"topic": "racismo", "user_id": "aluno-demo"}).json()
    assert set(quiz) == {"quiz_id", "statement", "options", "reference", "agent"}
    assert "correct" not in json.dumps(quiz)  # o gabarito não sai do servidor

    graded = client.post("/grade", json={"quiz_id": quiz["quiz_id"], "choice": "C"})
    assert graded.status_code == 200
    assert graded.json()["verdict"] == "errado"
    assert graded.json()["correct_choice"] == "B"

    again = client.post("/grade", json={"quiz_id": quiz["quiz_id"], "choice": "B"})
    assert again.status_code == 404  # cada questão é corrigida uma vez
    assert again.json()["error"] == "not_found"

    # o erro foi para a memória do aluno
    store = MemoryStore(str(tmp_path / "memory.db"))
    assert store.profile("aluno-demo").open_mistakes == ["Art. 5º"]


@pytest.mark.parametrize(
    "payload",
    [
        {"quiz_id": "abc"},  # falta a letra
        {"choice": "B"},  # falta a questão
        {"quiz_id": "abc", "choice": "B", "answer": "texto"},  # os dois modos juntos
        {"quiz_id": "abc", "choice": "F"},  # letra fora de A–E
        {},  # nenhum modo
    ],
)
def test_grade_requires_exactly_one_valid_mode(tmp_path, payload):
    assert make_client(tmp_path).post("/grade", json=payload).status_code == 422


def test_grade_open_answer(tmp_path):
    reply = {
        "verdict": "errado",
        "explanation": "É imprescritível.",
        "reference": "Art. 5º, incisos XXXII a XLII",
    }
    r = make_client(tmp_path, json_replies=[reply]).post(
        "/grade", json={"answer": "o racismo prescreve em 20 anos"}
    )
    assert r.status_code == 200 and r.json()["verdict"] == "errado"


def test_invalid_llm_output_becomes_502_not_a_crash(tmp_path):
    client = make_client(tmp_path, json_replies=["lixo", "lixo"])
    r = client.post("/quiz", json={"topic": "racismo"})
    assert r.status_code == 502
    assert r.json()["error"] == "llm_invalid_output"


def test_daily_quota_becomes_503_with_clear_code(tmp_path):
    def quota(prompt_value):
        raise DailyQuotaExceeded("cota diária esgotada")

    r = make_client(tmp_path, rag=RunnableLambda(quota)).post(
        "/ask", json={"question": "O racismo prescreve?"}
    )
    assert r.status_code == 503 and r.json()["error"] == "llm_quota_exceeded"


def test_unexpected_error_is_500_and_logged_not_swallowed(tmp_path, caplog):
    def boom(prompt_value):
        raise ValueError("bug inesperado")

    r = make_client(tmp_path, rag=RunnableLambda(boom)).post(
        "/ask", json={"question": "O racismo prescreve?"}
    )
    assert r.status_code == 500 and r.json()["error"] == "internal_error"
    assert "bug inesperado" in caplog.text  # o traceback foi para o log


def test_docs_publish_the_contract(tmp_path):
    spec = make_client(tmp_path).get("/openapi.json").json()
    assert {"/ask", "/quiz", "/grade", "/health"} <= set(spec["paths"])
    assert "AskRequest" in spec["components"]["schemas"]
    assert "502" in spec["paths"]["/quiz"]["post"]["responses"]


def test_agent_error_class_is_the_one_the_api_maps():
    assert issubclass(AgentError, RuntimeError)


# --- casos difíceis (auditoria 2026-12-04) ------------------------------------------------


@pytest.mark.parametrize("blank", ["     ", "\n\n\t\t", "  a  "])
def test_blank_question_is_rejected_before_calling_the_llm(tmp_path, blank):
    # antes: "     " passava no min_length=3 e gastava uma chamada de LLM
    assert make_client(tmp_path).post("/ask", json={"question": blank}).status_code == 422


def test_quiz_cannot_be_graded_into_another_students_memory(tmp_path):
    client = make_client(tmp_path, json_replies=[QUIZ])
    quiz_id = client.post("/quiz", json={"topic": "racismo", "user_id": "ana"}).json()["quiz_id"]
    r = client.post("/grade", json={"quiz_id": quiz_id, "choice": "B", "user_id": "bob"})
    assert r.status_code == 403
    assert r.json()["error"] == "forbidden"
    # a questão continua valendo para a dona
    r = client.post("/grade", json={"quiz_id": quiz_id, "choice": "B", "user_id": "ana"})
    assert r.status_code == 200


# --- autenticação por chave ---------------------------------------------------------------

KEY = "k" * 40
OTHER_KEY = "o" * 40


@pytest.mark.parametrize(
    ("headers", "status"),
    [({}, 401), ({"X-API-Key": "errada"}, 401), ({"X-API-Key": KEY}, 200)],
)
def test_ask_requires_a_valid_key_when_keys_are_configured(tmp_path, headers, status):
    client = make_client(tmp_path, api_keys=frozenset({KEY, OTHER_KEY}))
    r = client.post("/ask", json={"question": "O racismo prescreve?"}, headers=headers)
    assert r.status_code == status
    if status == 401:
        # mesma resposta para chave ausente e errada: não ajuda quem está adivinhando
        assert r.json() == {"error": "unauthorized", "detail": "chave de API ausente ou inválida"}


def test_every_rag_endpoint_is_protected_but_health_is_open(tmp_path):
    client = make_client(tmp_path, api_keys=frozenset({KEY}))
    assert client.post("/quiz", json={"topic": "racismo"}).status_code == 401
    assert client.post("/grade", json={"answer": "racismo prescreve"}).status_code == 401
    assert client.get("/health").status_code == 200  # healthcheck do Docker


def test_without_keys_api_stays_open_for_local_use(tmp_path):
    r = make_client(tmp_path).post("/ask", json={"question": "O racismo prescreve?"})
    assert r.status_code == 200


def test_each_key_has_its_own_request_limit(tmp_path):
    from src.api.ratelimit import RateLimiter

    limiter = RateLimiter(max_requests=2, window=60, clock=lambda: 0.0)
    client = make_client(tmp_path, api_keys=frozenset({KEY, OTHER_KEY}), rate_limiter=limiter)
    ask = {"question": "O racismo prescreve?"}
    codes = [
        client.post("/ask", json=ask, headers={"X-API-Key": KEY}).status_code for _ in range(3)
    ]
    assert codes == [200, 200, 429]
    r = client.post("/ask", json=ask, headers={"X-API-Key": KEY})
    assert r.json()["error"] == "rate_limited"
    assert r.headers["Retry-After"] == "60"
    # a outra chave não paga pelo excesso desta
    assert client.post("/ask", json=ask, headers={"X-API-Key": OTHER_KEY}).status_code == 200
    # chave errada continua 401 (não consome a cota de ninguém)
    assert client.post("/ask", json=ask, headers={"X-API-Key": "x" * 40}).status_code == 401


# --- página de demonstração e o que ela precisa da API -------------------------------------


def test_ask_returns_the_excerpt_behind_each_citation(tmp_path):
    # a página mostra o trecho original: quem lê confere que a resposta não foi inventada
    body = make_client(tmp_path).post("/ask", json={"question": "O racismo prescreve?"}).json()
    citation = body["citations"][0]
    assert "imprescritível" in citation["excerpt"]
    assert citation["label"] == "Art. 5º, incisos XXXII a XLII"
    assert body["not_found"] is False


def test_ask_flags_not_found_explicitly(tmp_path):
    client = make_client(tmp_path, retriever=lambda subject: FakeRetriever(docs=[]))
    body = client.post("/ask", json={"question": "Receita de bolo de cenoura?"}).json()
    assert body["not_found"] is True
    assert body["citations"] == []


def test_long_excerpt_is_trimmed(tmp_path):
    from langchain_core.documents import Document

    long_doc = Document(page_content="palavra " * 1000, metadata=dict(ART5_XLII.metadata))
    client = make_client(tmp_path, retriever=lambda subject: FakeRetriever(docs=[long_doc]))
    excerpt = client.post("/ask", json={"question": "O racismo prescreve?"}).json()
    assert len(excerpt["citations"][0]["excerpt"]) <= 4001  # 4000 + "…"


def test_demo_page_is_served_with_strict_csp(tmp_path):
    r = make_client(tmp_path, api_keys=frozenset({KEY})).get("/")
    assert r.status_code == 200  # a página em si não tem dado nenhum: não pede chave
    assert r.headers["content-type"].startswith("text/html")
    csp = r.headers["content-security-policy"]
    # só scripts e estilos do próprio servidor: nada de CDN, nada de script injetado
    assert "default-src 'self'" in csp and "unsafe-inline" not in csp
    assert "<form" in r.text


def test_demo_page_never_writes_api_text_as_html():
    # resposta do LLM e trechos são texto não confiável: innerHTML abriria XSS
    from src.api.app import STATIC_DIR

    script = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    assert "innerHTML" not in script and "insertAdjacentHTML" not in script


# --- demo pública (Hugging Face Spaces) ------------------------------------------------------


def demo_client(tmp_path, per_ip=2, daily=100, **over):
    from datetime import UTC, datetime

    from src.api.ratelimit import DailyCap, RateLimiter

    return make_client(
        tmp_path,
        public_demo=True,
        rate_limiter=RateLimiter(max_requests=per_ip, window=60, clock=lambda: 0.0),
        daily_cap=DailyCap(limit=daily, now=lambda: datetime(2026, 12, 5, 12, tzinfo=UTC)),
        **over,
    )


ASK = {"question": "O racismo prescreve?"}


def test_demo_needs_no_key_but_limits_each_ip(tmp_path):
    client = demo_client(tmp_path)
    ana = {"X-Forwarded-For": "1.1.1.1"}
    codes = [client.post("/ask", json=ASK, headers=ana).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    # outro visitante não paga pelo excesso do primeiro
    assert client.post("/ask", json=ASK, headers={"X-Forwarded-For": "2.2.2.2"}).status_code == 200


def test_demo_uses_ip_added_by_the_proxy_not_the_one_sent_by_the_client(tmp_path):
    # o visitante manda "X-Forwarded-For: 9.9.9.9" para fugir do limite; o proxy acrescenta o
    # IP real no fim. Contar pelo primeiro deixaria cada requisição com um "IP" novo.
    client = demo_client(tmp_path, per_ip=1)
    fake = [f"9.9.9.{i}, 1.1.1.1" for i in range(3)]
    codes = [
        client.post("/ask", json=ASK, headers={"X-Forwarded-For": f}).status_code for f in fake
    ]
    assert codes == [200, 429, 429]


def test_demo_pauses_after_daily_cap(tmp_path):
    client = demo_client(tmp_path, per_ip=100, daily=2)
    codes = [
        client.post("/ask", json=ASK, headers={"X-Forwarded-For": f"1.1.1.{i}"}).status_code
        for i in range(3)
    ]
    assert codes == [200, 200, 503]
    r = client.post("/ask", json=ASK, headers={"X-Forwarded-For": "1.1.1.9"})
    assert r.json()["error"] == "demo_paused"
    assert int(r.headers["Retry-After"]) == 12 * 3600  # meio-dia → meia-noite UTC


def test_demo_turns_memory_off_for_visitors(tmp_path):
    # nada de visitante gravado no disco do servidor público
    client = demo_client(tmp_path)
    r = client.post(
        "/ask", json=ASK | {"user_id": "visitante"}, headers={"X-Forwarded-For": "1.1.1.1"}
    )
    assert r.status_code == 403
    assert not (tmp_path / "memory.db").exists()


def test_demo_still_accepts_a_key_and_skips_demo_limits(tmp_path):
    client = demo_client(tmp_path, per_ip=1, daily=1, api_keys=frozenset({KEY}))
    headers = {"X-API-Key": KEY, "X-Forwarded-For": "1.1.1.1"}
    codes = [client.post("/ask", json=ASK, headers=headers).status_code for _ in range(3)]
    assert codes == [200, 200, 200]


def test_demo_refused_request_does_not_spend_daily_cap(tmp_path):
    # achado no teste real: um 403 (memória) gastava vaga do teto e pausava a demo antes da hora
    client = demo_client(tmp_path, daily=1)
    headers = {"X-Forwarded-For": "1.1.1.1"}
    client.post("/ask", json=ASK | {"user_id": "visitante"}, headers=headers)
    assert client.post("/ask", json=ASK, headers=headers).status_code == 200


def test_demo_groups_ipv6_by_64_prefix(tmp_path):
    # um único acesso IPv6 recebe 2^64 endereços: contar por endereço não limitaria ninguém
    client = demo_client(tmp_path, per_ip=1)
    first = client.post("/ask", json=ASK, headers={"X-Forwarded-For": "2001:db8:1:2::1"})
    other = client.post("/ask", json=ASK, headers={"X-Forwarded-For": "2001:db8:1:2::ffff"})
    assert (first.status_code, other.status_code) == (200, 429)


def test_demo_page_can_be_embedded_by_hugging_face(tmp_path):
    # o Space mostra a app num iframe em huggingface.co; frame-ancestors 'none' a deixaria em branco
    csp = demo_client(tmp_path).get("/").headers["content-security-policy"]
    assert "frame-ancestors https://huggingface.co" in csp
    assert (
        "frame-ancestors 'none'"
        in make_client(tmp_path).get("/").headers["content-security-policy"]
    )


def test_delete_memory_erases_the_user_data(tmp_path):
    client = make_client(tmp_path)
    client.post("/ask", json=ASK | {"user_id": "ana"})
    r = client.delete("/memory/ana")
    assert r.status_code == 200 and r.json()["deleted"] >= 2
    assert client.delete("/memory/ana").json()["deleted"] == 0


def test_delete_memory_is_closed_to_demo_visitors(tmp_path):
    # visitante não tem memória, e sem chave não pode apagar a de ninguém
    r = demo_client(tmp_path).delete("/memory/ana", headers={"X-Forwarded-For": "1.1.1.1"})
    assert r.status_code == 403


def test_delete_memory_also_drops_pending_quizzes_so_nothing_comes_back(tmp_path):
    # achado na revisão do PR #1: a questão pendente lembrava a dona; corrigida depois da
    # exclusão, gravaria de novo um acerto/erro de quem pediu para ser esquecida
    client = make_client(tmp_path, json_replies=[QUIZ])
    quiz_id = client.post("/quiz", json={"topic": "racismo", "user_id": "ana"}).json()["quiz_id"]
    client.delete("/memory/ana")
    assert client.post("/grade", json={"quiz_id": quiz_id, "choice": "A"}).status_code == 404
    assert client.delete("/memory/ana").json()["deleted"] == 0


def test_forget_overwrites_deleted_rows_on_disk(tmp_path):
    # DELETE comum só marca a página como livre: o texto continuaria legível no arquivo
    path = tmp_path / "m.db"
    store = MemoryStore(str(path))
    store.add_message("ana", "human", "segredo-da-ana-123")
    store.forget("ana")
    store.close()
    assert b"segredo-da-ana-123" not in path.read_bytes()
