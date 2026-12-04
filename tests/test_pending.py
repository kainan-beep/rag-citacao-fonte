"""Questões pendentes: compartilhadas entre as threads do servidor."""

import sys
import threading

import pytest

from src.agents.quiz import QuizQuestion
from src.api.pending import PendingQuizzes, QuizNotFound, QuizOwnedByAnother
from tests.test_agents import QUIZ

QUESTION = QuizQuestion.model_validate(QUIZ)


def test_keeps_only_the_newest_and_takes_each_once():
    pending = PendingQuizzes(max_pending=2)
    first, second, third = (pending.add(QUESTION, None) for _ in range(3))
    assert len(pending) == 2
    with pytest.raises(QuizNotFound):
        pending.take(first, None)  # a mais antiga foi descartada
    pending.take(second, None)
    with pytest.raises(QuizNotFound):
        pending.take(second, None)  # corrigida uma vez só
    pending.take(third, None)


def test_other_student_cannot_take_and_quiz_stays_for_owner():
    pending = PendingQuizzes(max_pending=10)
    quiz_id = pending.add(QUESTION, "ana")
    with pytest.raises(QuizOwnedByAnother):
        pending.take(quiz_id, "bob")
    assert pending.take(quiz_id, "ana")[1] == "ana"


def test_concurrent_requests_never_break_the_limit_or_double_grade():
    # 8 threads criando e corrigindo ao mesmo tempo, com limite pequeno para forçar descarte.
    # Troca de thread a cada ~1 µs: sem isso, o GIL esconde a corrida e o teste passaria
    # mesmo sem a trava (conferido: sem trava e com este intervalo, ele falha).
    previous = sys.getswitchinterval()
    sys.setswitchinterval(1e-6)
    try:
        _hammer_and_check()
    finally:
        sys.setswitchinterval(previous)


def _hammer_and_check():
    pending = PendingQuizzes(max_pending=5)
    taken, errors = [], []

    def worker():
        for _ in range(300):
            quiz_id = pending.add(QUESTION, None)
            for _ in range(2):  # duas tentativas de corrigir a mesma questão
                try:
                    pending.take(quiz_id, None)
                    taken.append(quiz_id)
                except QuizNotFound:
                    pass
                except Exception as e:  # noqa: BLE001 (qualquer outro erro é o bug)
                    errors.append(e)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    assert len(taken) == len(set(taken))  # nenhuma questão corrigida duas vezes
    assert len(pending) <= 5
