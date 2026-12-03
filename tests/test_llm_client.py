"""Teste da retentativa por cota (429), sem chamar a API."""

import pytest

from src.llm_client import retry_on_quota


class ApiError(Exception):
    def __init__(self, code: int, message: str = "") -> None:
        super().__init__(message)
        self.code = code


def test_waits_the_time_the_api_asks_then_succeeds():
    calls, waits = [], []

    def flaky():
        calls.append(1)
        if len(calls) < 3:
            raise ApiError(429, "Quota exceeded. Please retry in 30.5s.")
        return "ok"

    assert retry_on_quota(flaky, sleep=waits.append) == "ok"
    assert waits == [31.5, 31.5]  # tempo pedido pela API + 1s de folga


def test_overloaded_model_503_is_retried_with_growing_wait():
    calls, waits = [], []

    def overloaded():
        calls.append(1)
        if len(calls) < 4:
            raise ApiError(503, "This model is currently experiencing high demand.")
        return "ok"

    assert retry_on_quota(overloaded, sleep=waits.append) == "ok"
    assert waits == [10.0, 20.0, 40.0]


def test_daily_quota_fails_fast_with_clear_error():
    from src.llm_client import DailyQuotaExceeded

    waits = []

    def daily():
        raise ApiError(429, "quotaId: GenerateRequestsPerDayPerProjectPerModel-FreeTier")

    with pytest.raises(DailyQuotaExceeded):
        retry_on_quota(daily, sleep=waits.append)
    assert waits == []  # não fica esperando 14 horas


def test_wrapped_langchain_error_without_code_is_recognized_by_message():
    calls, waits = [], []

    class GoogleRateLimitError(Exception):  # o LangChain embrulha e não tem .code
        pass

    def flaky():
        calls.append(1)
        if len(calls) == 1:
            raise GoogleRateLimitError("Error calling model: 429 RESOURCE_EXHAUSTED. retry in 5s")
        return "ok"

    assert retry_on_quota(flaky, sleep=waits.append) == "ok"
    assert waits == [6.0]


def test_other_errors_are_not_retried():
    waits = []

    def broken():
        raise ApiError(404, "model not found")

    with pytest.raises(ApiError):
        retry_on_quota(broken, sleep=waits.append)
    assert waits == []  # erro que não é de cota sobe na hora


def test_gives_up_after_max_tries():
    def always_429():
        raise ApiError(429, "no retry hint")

    with pytest.raises(ApiError):
        retry_on_quota(always_429, max_tries=3, sleep=lambda s: None)
