"""Limite de requisições por chave de API: janela deslizante, em memória.

Cada chave pode fazer até N requisições em qualquer janela de T segundos. Passou disso, 429
com Retry-After (quantos segundos até a requisição mais antiga sair da janela). Protege a
cota do LLM: uma chave vazada ou um cliente com laço infinito não esgota a conta dos outros.

Em memória e por processo: com vários processos, o limite vale por processo. Para isso
existiria Redis; aqui é um processo só (uvicorn sem --workers).
"""

import re
import threading
import time
from collections import deque
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from datetime import time as dt_time

UNITS = {"s": 1, "min": 60, "h": 3600}
RATE_RE = re.compile(r"^\s*(\d+)\s*/\s*(s|min|h)\s*$")


def parse_rate(text: str) -> tuple[int, int]:
    """Ex.: "30/min" → (30, 60). Unidades: s, min, h."""
    match = RATE_RE.match(text)
    if not match or int(match.group(1)) == 0:
        raise ValueError(f"RAG_RATE_LIMIT={text!r} inválido: use N/s, N/min ou N/h (N > 0)")
    return int(match.group(1)), UNITS[match.group(2)]


class RateLimiter:
    def __init__(
        self, max_requests: int, window: float, clock: Callable[[], float] | None = None
    ) -> None:
        self.max_requests = max_requests
        self.window = window
        self._clock = clock or time.monotonic
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()  # o FastAPI atende cada requisição numa thread
        self._last_sweep = self._clock()

    def check(self, key: str) -> float | None:
        """None = pode passar (e conta). Senão, segundos até poder tentar de novo.

        Requisição barrada não conta: quem insiste durante o bloqueio não adia a liberação.
        """
        now = self._clock()
        with self._lock:
            self._sweep(now)
            hits = self._hits.setdefault(key, deque())
            while hits and hits[0] <= now - self.window:
                hits.popleft()
            if len(hits) >= self.max_requests:
                return hits[0] + self.window - now
            hits.append(now)
            return None

    def _sweep(self, now: float) -> None:
        # uma vez por janela, esquece quem não pediu nada nela: na demo cada IP vira uma
        # chave, e sem isso o dicionário cresceria para sempre
        if now - self._last_sweep < self.window:
            return
        self._last_sweep = now
        idle = [k for k, h in self._hits.items() if not h or h[-1] <= now - self.window]
        for key in idle:
            del self._hits[key]


class DailyCap:
    """Teto total de requisições por dia (UTC), somando todos os visitantes da demo pública.

    O limite por IP segura um visitante; este segura a soma: mesmo com muitos IPs, a cota do
    LLM gasta por dia tem um máximo conhecido. Passou, a demo pausa até a meia-noite UTC.
    """

    def __init__(self, limit: int, now: Callable[[], datetime] | None = None) -> None:
        self.limit = limit
        self._now = now or (lambda: datetime.now(UTC))
        self._day: date | None = None
        self._count = 0
        self._lock = threading.Lock()

    def check(self) -> float | None:
        """None = pode passar (e conta). Senão, segundos até a meia-noite UTC."""
        now = self._now()
        with self._lock:
            if now.date() != self._day:
                self._day, self._count = now.date(), 0
            if self._count >= self.limit:
                midnight = datetime.combine(now.date() + timedelta(days=1), dt_time(), UTC)
                return (midnight - now).total_seconds()
            self._count += 1
            return None
