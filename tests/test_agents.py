"""Testes da etapa 6 (roteador + agentes) com retriever e LLM falsos: sem API, sem cota."""

import json

import pytest
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever

from src.agents.grader import Verdict, grade_choice, grade_open
from src.agents.json_call import AgentError
from src.agents.orchestrator import TutorAgent
from src.agents.quiz import generate_quiz
from src.agents.router import Intent, quiz_choice, route
from src.lc.chain import TutorAnswer
from src.memory.session import TutorSession
from src.memory.store import MemoryStore

ART5_XLII = Document(
    page_content=(
        "Art. 5º ... XLII - a prática do racismo constitui crime inafiançável e imprescritível"
    ),
    metadata={
        "source": "cf.txt",
        "subject": "direito-constitucional",
        "reference": "Art. 5º",
        "part": "incisos XXXII a XLII",
    },
)
REF = "Art. 5º, incisos XXXII a XLII"  # como o trecho aparece no prompt (display_reference)


class FakeRetriever(BaseRetriever):
    docs: list[Document] = []

    def _get_relevant_documents(self, query, *, run_manager):
        return self.docs


def replies(*objs):
    """generate_json falso: devolve as respostas em ordem e guarda os prompts recebidos."""
    queue = [o if isinstance(o, str) else json.dumps(o) for o in objs]
    prompts: list[str] = []

    def generate(prompt: str) -> str:
        prompts.append(prompt)
        return queue.pop(0)

    generate.prompts = prompts
    return generate


QUIZ = {
    "statement": "Sobre o racismo, segundo a Constituição, é correto afirmar que:",
    "options": {
        "A": "é crime afiançável",
        "B": "é crime inafiançável e imprescritível",
        "C": "prescreve em 20 anos",
        "D": "é contravenção penal",
        "E": "admite fiança e graça",
    },
    "correct": "B",
    "explanation": "O inciso XLII diz que é inafiançável e imprescritível.",
    "reference": REF,
}


# --- roteador ---------------------------------------------------------------------------


@pytest.mark.parametrize("text", ["B", "b)", "letra C", " (d) ", "resposta: e", "E."])
def test_letter_shortcut_recognizes_quiz_answers(text):
    assert quiz_choice(text) is not None


@pytest.mark.parametrize("text", ["Bom dia", "explica a letra B da lei", "AB"])
def test_letter_shortcut_ignores_normal_sentences(text):
    assert quiz_choice(text) is None


def test_shortcut_only_applies_with_pending_quiz_and_skips_the_llm():
    llm = replies()  # nenhuma resposta: se chamar o LLM, o teste quebra
    d = route("B", llm, pending_quiz=True)
    assert (d.intent, d.choice, d.via) == (Intent.GRADE, "B", "atalho")
    assert llm.prompts == []


def test_router_uses_llm_and_validates_json():
    llm = replies({"intent": "gerar_questao", "topic": "crase", "student_answer": None})
    d = route("me faz uma questão sobre crase", llm)
    assert (d.intent, d.topic, d.via) == (Intent.QUIZ, "crase", "llm")
    assert "<mensagem>\nme faz uma questão sobre crase\n</mensagem>" in llm.prompts[0]


def test_broken_router_falls_back_to_explain():
    llm = replies("não é json", {"intent": "dançar", "topic": "x"})  # 2 tentativas inválidas
    d = route("o que é habeas corpus?", llm)
    assert (d.intent, d.via) == (Intent.EXPLAIN, "padrão")


# --- gerador de questões -----------------------------------------------------------------


def test_quiz_is_built_from_retrieved_chunk_and_keeps_memory_reference():
    q = generate_quiz("racismo", FakeRetriever(docs=[ART5_XLII]), replies(QUIZ))
    assert q.correct == "B"
    assert (q.base_reference, q.subject) == ("Art. 5º", "direito-constitucional")
    assert q.render().splitlines()[2] == "A) é crime afiançável"


@pytest.mark.parametrize(
    "bad",
    [
        {**QUIZ, "reference": "Art. 99º"},  # fonte inventada
        {**QUIZ, "options": {k: v for k, v in QUIZ["options"].items() if k != "E"}},  # só 4
        {**QUIZ, "correct": "F"},  # gabarito fora de A–E
    ],
)
def test_invalid_quiz_is_rejected_after_retry(bad):
    with pytest.raises(AgentError):
        generate_quiz("racismo", FakeRetriever(docs=[ART5_XLII]), replies(bad, bad))


def test_quiz_without_material_fails_clearly():
    with pytest.raises(AgentError, match="não encontrei material"):
        generate_quiz("física quântica", FakeRetriever(docs=[]), replies())


# --- corretor ----------------------------------------------------------------------------


def test_choice_grading_is_deterministic():
    q = generate_quiz("racismo", FakeRetriever(docs=[ART5_XLII]), replies(QUIZ))
    assert grade_choice(q, "b").verdict == Verdict.CORRECT
    wrong = grade_choice(q, "C")
    assert wrong.verdict == Verdict.WRONG and wrong.outcome == "mistake"
    assert wrong.explanation.startswith("A correta é B.")


def test_open_grading_validates_reference_and_maps_outcome():
    g = grade_open(
        "o racismo prescreve em 20 anos",
        FakeRetriever(docs=[ART5_XLII]),
        replies({"verdict": "errado", "explanation": "É imprescritível.", "reference": REF}),
    )
    assert (g.verdict, g.outcome, g.base_reference) == (Verdict.WRONG, "mistake", "Art. 5º")


def test_open_grading_without_material_says_so_and_records_nothing():
    g = grade_open("a lua é de queijo", FakeRetriever(docs=[]), replies())
    assert g.verdict == Verdict.NO_BASIS and g.outcome is None


# --- orquestrador ------------------------------------------------------------------------


def make_agent(tmp_path, llm):
    def tutor(question, student):
        return TutorAnswer("explicação", [{"reference": "Art. 5º", "subject": "d", "source": "s"}])

    session = TutorSession(MemoryStore(str(tmp_path / "m.db")), "aluno-demo", tutor)
    return TutorAgent(session, FakeRetriever(docs=[ART5_XLII]), llm)


def test_quiz_then_wrong_letter_records_mistake_without_errei(tmp_path):
    llm = replies({"intent": "gerar_questao", "topic": "racismo", "student_answer": None}, QUIZ)
    agent = make_agent(tmp_path, llm)

    quiz = agent.handle("me faz uma questão sobre racismo")
    assert quiz.agent == "gerador de questões" and "B) é crime inafiançável" in quiz.text

    graded = agent.handle("C")  # resposta errada: atalho, sem LLM
    assert (graded.agent, graded.route_via) == ("corretor", "atalho")
    assert graded.text.startswith("❌ Incorreto.")
    assert agent.pending_quiz is None

    # a memória registrou sozinha: a próxima sessão abre lembrando do erro
    profile = agent.session.store.profile("aluno-demo")
    assert profile.open_mistakes == ["Art. 5º"]
    assert agent.session.start().startswith("Da última vez você errou: Art. 5º")


def test_explain_route_uses_the_rag_session(tmp_path):
    llm = replies({"intent": "explicar", "topic": "habeas corpus", "student_answer": None})
    reply = make_agent(tmp_path, llm).handle("o que é habeas corpus?")
    assert (reply.agent, reply.text, reply.citations) == ("explicador", "explicação", ["Art. 5º"])


def test_greeting_names_the_subject_when_the_reference_alone_says_nothing(tmp_path):
    store = MemoryStore(str(tmp_path / "m.db"))
    store.log_study("ana", "informatica", "parágrafo 4", "mistake")
    store.log_study("ana", "direito-constitucional", "Art. 5º", "mistake")
    session = TutorSession(store, "ana", lambda q, s: TutorAnswer("x", []))
    assert session.start() == (
        "Da última vez você errou: parágrafo 4 de informatica, Art. 5º. "
        "Quer revisar antes de seguir?"
    )
