"""Testes da memória (etapa 5) com RAG falso: sem API, sem cota."""

from langchain_core.chat_history import BaseChatMessageHistory
from langchain_core.messages import AIMessage, HumanMessage

from src.lc.chain import RagAnswer, build_answer_chain
from src.memory.history import SQLiteChatHistory
from src.memory.personalize import greeting, student_context
from src.memory.session import RagSession
from src.memory.store import MemoryStore

ART5 = {"subject": "direito-constitucional", "reference": "Art. 5º", "source": "cf.txt"}


def fake_rag(calls: list):
    def answer(question: str, student: str) -> RagAnswer:
        calls.append(student)  # guarda o bloco <aluno> que o RAG recebeu
        return RagAnswer(f"resposta para: {question}", [ART5], "ctx")

    return answer


def test_history_follows_langchain_interface_and_keeps_order(tmp_path):
    history = SQLiteChatHistory(MemoryStore(str(tmp_path / "m.db")), "aluno-1", window=4)
    assert isinstance(history, BaseChatMessageHistory)
    history.add_messages([HumanMessage("oi"), AIMessage("olá"), HumanMessage("crase?")])
    assert [m.content for m in history.messages] == ["oi", "olá", "crase?"]
    history.clear()
    assert history.messages == []


def test_history_window_keeps_only_recent_messages(tmp_path):
    history = SQLiteChatHistory(MemoryStore(str(tmp_path / "m.db")), "aluno-1", window=2)
    history.add_messages([HumanMessage(str(i)) for i in range(5)])
    assert [m.content for m in history.messages] == ["3", "4"]


def test_users_do_not_see_each_other(tmp_path):
    store = MemoryStore(str(tmp_path / "m.db"))
    SQLiteChatHistory(store, "ana").add_messages([HumanMessage("segredo da ana")])
    assert SQLiteChatHistory(store, "bia").messages == []


def test_mistake_stays_open_until_a_later_correct_answer(tmp_path):
    store = MemoryStore(str(tmp_path / "m.db"))
    store.log_study("ana", "direito", "Art. 5º", "mistake")
    assert store.profile("ana").open_mistakes == ["Art. 5º"]
    store.log_study("ana", "direito", "Art. 5º", "correct")
    assert store.profile("ana").open_mistakes == []  # revisou e acertou: sai da lista


def test_new_session_remembers_previous_mistake(tmp_path):
    """Critério de pronto da etapa 5: numa sessão nova, o RAG lembra do erro anterior."""
    path = str(tmp_path / "m.db")
    calls: list = []

    # sessão 1: pergunta sobre o Art. 5º e o aluno erra o exercício
    first = RagSession(MemoryStore(path), "aluno-demo", fake_rag(calls))
    assert first.start() is None  # aluno novo: sem saudação
    first.ask("A polícia pode entrar numa casa à noite?")
    first.record_result("Art. 5º", correct=False)
    first.store.close()

    # sessão 2: outro objeto, mesmo arquivo (como abrir o programa no dia seguinte)
    second = RagSession(MemoryStore(path), "aluno-demo", fake_rag(calls))
    assert second.start() == "Da última vez você errou: Art. 5º. Quer revisar antes de seguir?"
    second.ask("E o direito de resposta?")
    student_block = calls[-1]
    assert "errou e ainda não revisou: Art. 5º" in student_block
    assert "Aluno: A polícia pode entrar numa casa à noite?" in student_block


def test_greeting_for_returning_student_without_mistakes():
    from src.memory.store import StudentProfile

    profile = StudentProfile("ana", studied=[("## Crase", 3)])
    assert (
        greeting(profile) == "Bem-vindo de volta! O que você mais estudou até agora foi ## Crase."
    )
    assert student_context(StudentProfile("bia"), []) == "(aluno novo, sem histórico)"


def test_prompt_marks_student_block_as_context_not_source():
    captured = []
    chain = build_answer_chain(
        lambda prompt_value: captured.append(prompt_value.to_string()) or "ok"
    )
    chain.invoke({"context": "<trecho/>", "question": "q", "student": "errou Art. 5º"})
    prompt = captured[0]
    assert "<aluno>\nerrou Art. 5º\n</aluno>" in prompt
    assert "não é fonte" in prompt
    assert prompt.index("<aluno>") < prompt.index("<trechos>")


def test_forget_erases_everything_about_one_user_only(tmp_path):
    # LGPD, art. 18, VI: o titular pode pedir a eliminação dos seus dados
    store = MemoryStore(str(tmp_path / "m.db"))
    store.add_message("ana", "human", "oi")
    store.log_study("ana", "constitucional", "Art. 5º", "mistake")
    store.add_message("bia", "human", "olá")
    assert store.forget("ana") == 2
    assert store.recent_messages("ana") == [] and store.profile("ana").is_empty()
    assert store.recent_messages("bia") == [("human", "olá")]
