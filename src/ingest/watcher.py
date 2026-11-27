"""Monitor de pasta: quando algo muda em data/, roda a sincronização incremental.

Debounce: um "salvar" no editor costuma gerar vários eventos (criar temporário,
escrever, renomear). Em vez de sincronizar a cada evento, esperamos a pasta ficar
quieta por `delay` segundos e sincronizamos uma vez só.
"""

import logging
import time
from collections.abc import Callable
from pathlib import Path

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

log = logging.getLogger(__name__)
WATCHED_SUFFIXES = (".md", ".txt")


class DebouncedSync(FileSystemEventHandler):
    def __init__(
        self,
        on_change: Callable[[], None],
        delay: float = 1.0,
        clock: Callable[[], float] = time.monotonic,  # injetável para testar sem esperar
    ) -> None:
        self.on_change = on_change
        self.delay = delay
        self.clock = clock
        self.pending = False
        self.last_event = 0.0

    def on_any_event(self, event: FileSystemEvent) -> None:
        # roda na thread do watchdog: só marca que algo mudou, não faz o trabalho pesado aqui
        paths = [str(event.src_path), str(getattr(event, "dest_path", "") or "")]
        if event.is_directory or not any(p.endswith(WATCHED_SUFFIXES) for p in paths):
            return
        self.pending = True
        self.last_event = self.clock()

    def tick(self) -> None:
        """Chamado em loop: sincroniza se houve mudança e a pasta está quieta."""
        if self.pending and self.clock() - self.last_event >= self.delay:
            self.pending = False
            try:
                self.on_change()
            except Exception:
                # não derruba o monitor por um erro (ex.: API fora do ar), mas registra tudo
                log.exception("falha na sincronização; tentará de novo na próxima mudança")


def watch(data_dir: Path, on_change: Callable[[], None]) -> None:
    handler = DebouncedSync(on_change)
    observer = Observer()
    observer.schedule(handler, str(data_dir), recursive=True)
    observer.start()
    log.info("observando %s (Ctrl+C para sair)", data_dir)
    try:
        while True:
            handler.tick()
            time.sleep(0.2)
    except KeyboardInterrupt:
        pass
    finally:
        observer.stop()
        observer.join()
