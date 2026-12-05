"""Métricas básicas da API, em memória: requisições, status, latência e taxa de "não sei".

Responde às perguntas de quem opera: está lento? (p50/p95), está falhando? (status 5xx),
está barrando muita gente? (429/503), o acervo cobre o que perguntam? (taxa de "não sei").

Latência guarda só as últimas `window` medidas por endpoint: memória fixa, e o p95 reflete o
agora, não a média desde que o servidor subiu. Contagens são totais. Zera ao reiniciar
(como o limite por IP): para histórico, exportar para um Prometheus seria o próximo passo.
"""

import math
import threading
from collections import Counter, deque


class Metrics:
    def __init__(self, window: int = 1000) -> None:
        self._window = window
        self._lock = threading.Lock()  # o FastAPI atende cada requisição numa thread
        self._status: dict[str, Counter[str]] = {}
        self._latency: dict[str, deque[float]] = {}
        self._answered: Counter[str] = Counter()  # respostas 200 com o campo not_found
        self._not_found: Counter[str] = Counter()

    def record(
        self, route: str, status: int, seconds: float, not_found: bool | None = None
    ) -> None:
        with self._lock:
            self._status.setdefault(route, Counter())[str(status)] += 1
            self._latency.setdefault(route, deque(maxlen=self._window)).append(seconds)
            if not_found is not None:
                self._answered[route] += 1
                self._not_found[route] += not_found

    def snapshot(self) -> dict:
        with self._lock:
            return {route: self._route(route) for route in sorted(self._status)}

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
