"""Métricas básicas da API, em memória: requisições, status, latência e taxa de "não sei".

Responde às perguntas de quem opera: está lento? (p50/p95), está falhando? (status 5xx),
está barrando muita gente? (429/503), o acervo cobre o que perguntam? (taxa de "não sei").

Latência guarda só as últimas `window` medidas por endpoint: memória fixa, e o p95 reflete o
agora, não a média desde que o servidor subiu. Contagens são totais. Zera ao reiniciar
(como o limite por IP). Para histórico: /metrics/prometheus, no formato de texto que o
Prometheus coleta; lá os contadores e o histograma são cumulativos desde a subida, e o
Prometheus calcula taxas e percentis pela diferença entre leituras.
"""

import math
import threading
from collections import Counter, deque

# limites do histograma de latência, em segundos: do /health (ms) ao /ask com LLM lento (s)
BUCKETS = (0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0)


class Metrics:
    def __init__(self, window: int = 1000) -> None:
        self._window = window
        self._lock = threading.Lock()  # o FastAPI atende cada requisição numa thread
        self._status: dict[str, Counter[str]] = {}
        self._latency: dict[str, deque[float]] = {}
        self._answered: Counter[str] = Counter()  # respostas 200 com o campo not_found
        self._not_found: Counter[str] = Counter()
        # histograma do Prometheus: cumulativo desde a subida (não usa a janela acima)
        self._buckets: dict[str, list[int]] = {}
        self._sum: Counter[str] = Counter()

    def record(
        self, route: str, status: int, seconds: float, not_found: bool | None = None
    ) -> None:
        with self._lock:
            self._status.setdefault(route, Counter())[str(status)] += 1
            self._latency.setdefault(route, deque(maxlen=self._window)).append(seconds)
            buckets = self._buckets.setdefault(route, [0] * len(BUCKETS))
            for i, limit in enumerate(BUCKETS):
                if seconds <= limit:
                    buckets[i] += 1
                    break  # guarda por faixa; o acumulado é montado na leitura
            self._sum[route] += seconds
            if not_found is not None:
                self._answered[route] += 1
                self._not_found[route] += not_found

    def snapshot(self) -> dict:
        with self._lock:
            return {route: self._route(route) for route in sorted(self._status)}

    def prometheus(self) -> str:
        """Formato de texto do Prometheus (exposition format 0.0.4), sem biblioteca nova."""
        with self._lock:
            lines = [
                "# HELP rag_requests_total Requisições por rota e status HTTP.",
                "# TYPE rag_requests_total counter",
            ]
            for route in sorted(self._status):
                for status, n in sorted(self._status[route].items()):
                    lines.append(f'rag_requests_total{{route="{route}",status="{status}"}} {n}')
            lines += [
                "# HELP rag_request_duration_seconds Tempo de resposta por rota.",
                "# TYPE rag_request_duration_seconds histogram",
            ]
            for route in sorted(self._buckets):
                running = 0
                for limit, n in zip(BUCKETS, self._buckets[route], strict=True):
                    running += n
                    lines.append(_bucket(route, format(limit, "g"), running))
                total = sum(self._status[route].values())
                lines.append(_bucket(route, "+Inf", total))
                lines.append(f'rag_request_duration_seconds_count{{route="{route}"}} {total}')
                lines.append(
                    f'rag_request_duration_seconds_sum{{route="{route}"}} '
                    f"{round(self._sum[route], 6)}"
                )
            lines += [
                '# HELP rag_answers_total Respostas por rota, separando "não encontrei".',
                "# TYPE rag_answers_total counter",
            ]
            for route in sorted(self._answered):
                found = self._answered[route] - self._not_found[route]
                lines.append(
                    f'rag_answers_total{{route="{route}",not_found="true"}} '
                    f"{self._not_found[route]}"
                )
                lines.append(f'rag_answers_total{{route="{route}",not_found="false"}} {found}')
            return "\n".join(lines) + "\n"

    def _route(self, route: str) -> dict:
        latencies = sorted(self._latency[route])
        status = self._status[route]
        data = {
            "requests": sum(status.values()),
            "status": dict(sorted(status.items())),
            "latency_ms": {
                "p50": _ms(_percentile(latencies, 50)),
                "p95": _ms(_percentile(latencies, 95)),
                "max": _ms(latencies[-1]),
            },
        }
        if self._answered[route]:
            data["not_found_rate"] = round(self._not_found[route] / self._answered[route], 3)
        return data


def _percentile(sorted_values: list[float], p: int) -> float:
    # "nearest rank": o valor na posição ceil(p% de n). Simples e sem interpolação
    rank = max(1, math.ceil(p / 100 * len(sorted_values)))
    return sorted_values[rank - 1]


def _ms(seconds: float) -> int:
    return round(seconds * 1000)


def _bucket(route: str, le: str, count: int) -> str:
    return f'rag_request_duration_seconds_bucket{{route="{route}",le="{le}"}} {count}'
