"""Limite de requisições por chave (janela deslizante)."""

import pytest

from src.api.ratelimit import RateLimiter, parse_rate


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def test_allows_up_to_limit_then_says_how_long_to_wait():
    clock = Clock()
    limiter = RateLimiter(max_requests=3, window=60, clock=clock)
    assert [limiter.check("a") for _ in range(3)] == [None, None, None]
    clock.now = 20
    assert limiter.check("a") == pytest.approx(40)  # a 1ª sai da janela em t=60


def test_window_slides_and_keys_are_independent():
    clock = Clock()
    limiter = RateLimiter(max_requests=1, window=10, clock=clock)
    assert limiter.check("a") is None
    assert limiter.check("b") is None  # outra chave, outra conta
    assert limiter.check("a") is not None
    clock.now = 10.01
    assert limiter.check("a") is None


def test_blocked_request_does_not_extend_the_wait():
    # quem insiste durante o bloqueio não empurra a liberação para frente
    clock = Clock()
    limiter = RateLimiter(max_requests=1, window=10, clock=clock)
    limiter.check("a")
    for t in (1, 2, 3):
        clock.now = t
        limiter.check("a")
    clock.now = 10.01
    assert limiter.check("a") is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [("30/min", (30, 60)), ("5/s", (5, 1)), ("1000/h", (1000, 3600)), (" 60 / min ", (60, 60))],
)
def test_parse_rate(text, expected):
    assert parse_rate(text) == expected


@pytest.mark.parametrize("bad", ["abc", "0/min", "-1/min", "10/dia", "10"])
def test_parse_rate_rejects_nonsense(bad):
    with pytest.raises(ValueError, match="RAG_RATE_LIMIT"):
        parse_rate(bad)


# --- teto diário da demo pública -----------------------------------------------------------


def test_daily_cap_pauses_until_next_utc_midnight():
    from datetime import UTC, datetime

    from src.api.ratelimit import DailyCap

    now = {"t": datetime(2026, 12, 5, 23, 59, 0, tzinfo=UTC)}
    cap = DailyCap(limit=2, now=lambda: now["t"])
    assert [cap.check(), cap.check()] == [None, None]
    assert cap.check() == 60  # 1 min até a meia-noite UTC
    now["t"] = datetime(2026, 12, 6, 0, 0, 1, tzinfo=UTC)  # dia novo: zera
    assert cap.check() is None


def test_rate_limiter_forgets_idle_keys():
    # demo pública: cada IP novo vira uma chave; sem limpeza, a memória cresce para sempre
    now = [0.0]
    limiter = RateLimiter(max_requests=1, window=60, clock=lambda: now[0])
    for i in range(100):
        limiter.check(f"ip:{i}")
    now[0] = 61.0
    limiter.check("ip:novo")
    assert len(limiter._hits) == 1
