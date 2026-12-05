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


# --- formato Prometheus -------------------------------------------------------------------


def test_prometheus_text_has_counters_and_histogram():
    m = Metrics()
    m.record("/ask", 200, 0.3, not_found=False)
    m.record("/ask", 200, 2.0, not_found=True)
    m.record("/ask", 429, 0.001)
    text = m.prometheus()
    assert "# TYPE rag_requests_total counter" in text
    assert 'rag_requests_total{route="/ask",status="200"} 2' in text
    assert 'rag_requests_total{route="/ask",status="429"} 1' in text
    assert "# TYPE rag_request_duration_seconds histogram" in text
    # buckets cumulativos: 0,001 ≤ 0,1; 0,3 ≤ 0,5; 2,0 ≤ 2,5; +Inf conta todos
    assert 'rag_request_duration_seconds_bucket{route="/ask",le="0.1"} 1' in text
    assert 'rag_request_duration_seconds_bucket{route="/ask",le="0.5"} 2' in text
    assert 'rag_request_duration_seconds_bucket{route="/ask",le="2.5"} 3' in text
    assert 'rag_request_duration_seconds_bucket{route="/ask",le="+Inf"} 3' in text
    assert 'rag_request_duration_seconds_count{route="/ask"} 3' in text
    assert 'rag_request_duration_seconds_sum{route="/ask"} 2.301' in text
    assert 'rag_answers_total{route="/ask",not_found="true"} 1' in text
    assert 'rag_answers_total{route="/ask",not_found="false"} 1' in text
    assert text.endswith("\n")


def test_histogram_is_cumulative_since_start_not_windowed():
    # o Prometheus calcula taxas e percentis pela diferença entre leituras: o contador não
    # pode "esquecer" como a janela de latência do JSON
    m = Metrics(window=1)
    for _ in range(3):
        m.record("/ask", 200, 0.2)
    assert 'rag_request_duration_seconds_count{route="/ask"} 3' in m.prometheus()


def test_api_serves_prometheus_text(tmp_path):
    client = make_client(tmp_path)
    client.post("/ask", json=ASK)
    r = client.get("/metrics/prometheus")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/plain; version=0.0.4")
    assert 'rag_requests_total{route="/ask",status="200"} 1' in r.text


def test_request_slower_than_every_bucket_counts_only_in_inf():
    m = Metrics()
    m.record("/ask", 200, 45.0)  # LLM travado
    text = m.prometheus()
    assert 'rag_request_duration_seconds_bucket{route="/ask",le="30"} 0' in text
    assert 'rag_request_duration_seconds_bucket{route="/ask",le="+Inf"} 1' in text
