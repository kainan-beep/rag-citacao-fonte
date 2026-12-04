"""Monitor de pasta: quando algo muda em assets/data/, roda a sincronização incremental.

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
WATCHED_SUFFIXES = (".md", ".txt", ".pdf")


class DebouncedSync(FileSystemEventHandler):
    def __init__(
        self,
        on_change: Callable[[], None],
        delay: float = 1.0,
        retry_delay: float = 30.0,
        clock: Callable[[], float] = time.monotonic,  # injetável para testar sem esperar
    ) -> None:
        self.on_change = on_change
        self.delay = delay
        self.retry_delay = retry_delay
        self.clock = clock
        self.pending = False
        self.next_run = 0.0  # momento a partir do qual pode sincronizar

    def on_any_event(self, event: FileSystemEvent) -> None:
        # roda na thread do watchdog: só marca que algo mudou, não faz o trabalho pesado aqui
        paths = [str(event.src_path), str(getattr(event, "dest_path", "") or "")]
        if event.is_directory or not any(p.endswith(WATCHED_SUFFIXES) for p in paths):
            return
        self.pending = True
        self.next_run = self.clock() + self.delay  # cada evento novo empurra a espera

    def tick(self) -> None:
        """Chamado em loop: sincroniza se houve mudança e a pasta está quieta."""
        if self.pending and self.clock() >= self.next_run:
            self.pending = False
            try:
                self.on_change()
            except Exception:
                # Não derruba o monitor por um erro (ex.: API fora do ar), mas registra tudo
                # e agenda nova tentativa. Sem isso, o banco ficaria desatualizado até a
                # próxima edição de arquivo, que pode demorar dias.
                log.exception("falha na sincronização; nova tentativa em %ss", self.retry_delay)
                self.pending = True
                self.next_run = self.clock() + self.retry_delay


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
