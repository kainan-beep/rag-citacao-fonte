"""Questões criadas em /quiz esperando correção em /grade, com o gabarito guardado no servidor.

O FastAPI atende cada requisição numa thread, e todas usam este mesmo objeto. Sem trava,
duas threads podiam descartar "a mais antiga" ao mesmo tempo (uma delas achava o dicionário
vazio), ou corrigir a mesma questão duas vezes. Cada operação aqui é atômica.
"""

import threading
import uuid
from collections import OrderedDict

from src.agents.quiz import QuizQuestion


class QuizNotFound(LookupError):
    """Questão inexistente, já corrigida ou descartada por excesso."""


class QuizOwnedByAnother(PermissionError):
    """Questão criada para outro aluno: o resultado iria para a memória errada."""


class PendingQuizzes:
    def __init__(self, max_pending: int) -> None:
        self._max = max_pending
        self._items: OrderedDict[str, tuple[QuizQuestion, str | None]] = OrderedDict()
        self._lock = threading.Lock()

    def __len__(self) -> int:
        with self._lock:
            return len(self._items)

    def add(self, quiz: QuizQuestion, owner: str | None) -> str:
        quiz_id = uuid.uuid4().hex
        with self._lock:
            self._items[quiz_id] = (quiz, owner)
            while len(self._items) > self._max:
                self._items.popitem(last=False)  # descarta a mais antiga
        return quiz_id

    def drop_owner(self, owner: str) -> int:
        """Descarta as questões pendentes de um aluno (exclusão de dados). Devolve quantas."""
        with self._lock:
            ids = [qid for qid, (_, o) in self._items.items() if o == owner]
            for qid in ids:
                del self._items[qid]
            return len(ids)

    def take(self, quiz_id: str, user_id: str | None) -> tuple[QuizQuestion, str | None]:
        """Entrega a questão uma única vez. Conferir o dono e retirar acontecem juntos."""
        with self._lock:
            entry = self._items.get(quiz_id)
            if entry is None:
                raise QuizNotFound(quiz_id)
            owner = entry[1]
            if owner and user_id and user_id != owner:
                raise QuizOwnedByAnother(quiz_id)  # continua guardada para a dona
            del self._items[quiz_id]
            return entry
