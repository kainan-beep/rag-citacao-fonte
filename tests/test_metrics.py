from src.api.metrics import Metrics
from tests.test_api import ASK, demo_client, make_client


def test_metrics_percentiles_and_not_found_rate():
    m = Metrics(window=100)
    for ms in range(1, 101):  # 1..100 ms
        m.record("/ask", 200, ms / 1000, not_found=(ms % 4 == 0))
    snap = m.snapshot()["/ask"]
    assert snap["requests"] == 100
    assert snap["status"] == {"200": 100}
    assert snap["latency_ms"] == {"p50": 50, "p95": 95, "max": 100}
    assert snap["not_found_rate"] == 0.25


def test_metrics_window_keeps_only_recent_latencies():
    m = Metrics(window=2)
    for seconds in (9.0, 0.001, 0.002):
        m.record("/ask", 200, seconds)
    snap = m.snapshot()["/ask"]
    assert snap["requests"] == 3  # contagem é total
    assert snap["latency_ms"]["max"] == 2  # latência só da janela


def test_api_exposes_metrics_per_endpoint(tmp_path):
    client = make_client(tmp_path)
    client.post("/ask", json=ASK)
    client.post("/ask", json={"question": "x"})  # 422
    body = client.get("/metrics").json()
    assert body["/ask"]["requests"] == 2
    assert body["/ask"]["status"] == {"200": 1, "422": 1}
    assert body["/ask"]["not_found_rate"] == 0.0
    assert "/metrics" not in body  # quem lê as métricas não entra nelas


def test_metrics_counts_demo_blocks(tmp_path):
    client = demo_client(tmp_path, per_ip=1)
    for _ in range(2):
        client.post("/ask", json=ASK, headers={"X-Forwarded-For": "1.1.1.1"})
    assert client.get("/metrics").json()["/ask"]["status"] == {"200": 1, "429": 1}


def test_metrics_ignores_unknown_paths(tmp_path):
    # cada URL inventada viraria uma linha nova: memória crescendo por varredura de robôs
    client = make_client(tmp_path)
    client.get("/wp-admin/x")
    assert set(client.get("/metrics").json()) == set()


def test_metrics_counts_unexpected_errors(tmp_path):
    # o 500 é justamente o que mais importa medir; não pode sumir da métrica
    from langchain_core.runnables import RunnableLambda

    def boom(_):
        raise RuntimeError("falha inesperada")

    client = make_client(tmp_path, rag=RunnableLambda(boom))
    assert client.post("/ask", json=ASK).status_code == 500
    assert client.get("/metrics").json()["/ask"]["status"] == {"500": 1}
