"""Testes do debounce com um relógio falso: nada de sleep, nada de flakiness."""

from watchdog.events import DirCreatedEvent, FileModifiedEvent

from src.ingest.watcher import DebouncedSync


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def make():
    calls = []
    clock = FakeClock()
    handler = DebouncedSync(lambda: calls.append(1), delay=1.0, clock=clock)
    return handler, clock, calls


def test_burst_of_events_triggers_a_single_sync_after_quiet_period():
    handler, clock, calls = make()
    for t in (0.0, 0.1, 0.3):  # editor salvando: 3 eventos seguidos
        clock.now = t
        handler.on_any_event(FileModifiedEvent("assets/data/portugues/resumo.md"))
        handler.tick()
    assert calls == []  # ainda não ficou quieto por 1s

    clock.now = 1.5
    handler.tick()
    handler.tick()
    assert calls == [1]  # uma sincronização só


def test_ignores_directories_and_other_file_types():
    handler, clock, calls = make()
    handler.on_any_event(DirCreatedEvent("assets/data/nova-materia"))
    handler.on_any_event(FileModifiedEvent("assets/data/portugues/.resumo.md.swp"))
    clock.now = 5.0
    handler.tick()
    assert calls == []


def test_failed_sync_is_retried_later_without_new_file_events():
    clock = FakeClock()
    attempts = []

    def flaky():
        attempts.append(clock.now)
        if len(attempts) == 1:
            raise ConnectionError("API fora do ar")

    handler = DebouncedSync(flaky, delay=1.0, retry_delay=30.0, clock=clock)
    handler.on_any_event(FileModifiedEvent("assets/data/x/a.txt"))
    clock.now = 2.0
    handler.tick()  # 1ª tentativa falha, mas não pode levantar exceção
    clock.now = 20.0
    handler.tick()  # ainda dentro dos 30s de espera: não tenta
    clock.now = 33.0
    handler.tick()  # tenta de novo sozinho, sem ninguém editar arquivo
    assert attempts == [2.0, 33.0]
    assert handler.pending is False
