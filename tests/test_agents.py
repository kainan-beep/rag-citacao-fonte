"""Testes da etapa 6 (roteador + agentes) com retriever e LLM falsos: sem API, sem cota."""

import json

import pytest
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever

from src.agents.grader import Verdict, grade_choice, grade_open
from src.agents.json_call import AgentError
from src.agents.orchestrator import RagAgent
from src.agents.quiz import generate_quiz
from src.agents.router import Intent, quiz_choice, route
from src.lc.chain import RagAnswer
from src.memory.session import RagSession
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
    def rag(question, student):
        return RagAnswer("explicação", [{"reference": "Art. 5º", "subject": "d", "source": "s"}])

    session = RagSession(MemoryStore(str(tmp_path / "m.db")), "aluno-demo", rag)
    return RagAgent(session, FakeRetriever(docs=[ART5_XLII]), llm)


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
    session = RagSession(store, "ana", lambda q, s: RagAnswer("x", []))
    assert session.start() == (
        "Da última vez você errou: parágrafo 4 de informatica, Art. 5º. "
        "Quer revisar antes de seguir?"
    )


# --- revisão do roteador: os 3 bugs encontrados, um teste para cada --------------------------

ROUTE_QUIZ = {"intent": "gerar_questao", "topic": "racismo", "student_answer": None}


def capture_rag(questions: list):
    def rag(question, student):
        questions.append(question)
        return RagAnswer("explicação", [])

    return rag


def agent_with(tmp_path, llm, rag):
    session = RagSession(MemoryStore(str(tmp_path / "m.db")), "aluno-demo", rag)
    return RagAgent(session, FakeRetriever(docs=[ART5_XLII]), llm)


def test_bug1_letter_with_justification_is_graded_against_the_key(tmp_path):
    llm = replies(
        ROUTE_QUIZ,
        QUIZ,
        {"intent": "corrigir", "topic": "racismo", "choice": "C", "about_quiz": False},
    )
    agent = agent_with(tmp_path, llm, capture_rag([]))
    agent.handle("me faz uma questão sobre racismo")
    reply = agent.handle("acho que é a C, porque o racismo prescreve")

    assert reply.text.startswith("❌ Incorreto. A correta é B.")  # comparou com o gabarito
    assert agent.pending_quiz is None  # a questão foi encerrada
    assert "Questão pendente: Sobre o racismo" in llm.prompts[2]  # o roteador viu a questão


def test_bug2_another_quiz_uses_the_last_topic(tmp_path):
    llm = replies(ROUTE_QUIZ, QUIZ, ROUTE_QUIZ, QUIZ)
    agent = agent_with(tmp_path, llm, capture_rag([]))
    agent.handle("me faz uma questão sobre racismo")
    agent.handle("B")  # responde e encerra a primeira
    agent.handle("faz outra")
    assert "Último assunto: racismo" in llm.prompts[2]  # o roteador sabia "outra do quê"


def test_bug3_doubt_about_pending_quiz_carries_the_question_but_not_the_key(tmp_path):
    asked: list = []
    llm = replies(
        ROUTE_QUIZ,
        QUIZ,
        {"intent": "explicar", "topic": "alternativa B", "about_quiz": True},
    )
    agent = agent_with(tmp_path, llm, capture_rag(asked))
    agent.handle("me faz uma questão sobre racismo")
    agent.handle("não entendi por que a B tá errada")

    assert "Questão em discussão:" in asked[0] and "B) é crime inafiançável" in asked[0]
    assert "correta" not in asked[0].lower()  # o gabarito não vazou para o explicador
    assert agent.pending_quiz is not None  # a questão continua aberta


def test_letter_without_pending_quiz_gets_a_clear_message_without_llm(tmp_path):
    llm = replies()  # se chamar o LLM, quebra
    reply = agent_with(tmp_path, llm, capture_rag([])).handle("B")
    assert reply.text.startswith("Não há questão pendente")
    assert llm.prompts == []


def test_router_drops_choice_when_there_is_no_pending_quiz():
    llm = replies({"intent": "corrigir", "topic": "x", "choice": "C", "about_quiz": True})
    d = route("acho que é a C", llm, pending_quiz=None)
    assert (d.choice, d.about_quiz) == (None, False)


def test_another_quiz_tells_the_generator_which_questions_to_avoid(tmp_path):
    llm = replies(
        ROUTE_QUIZ, QUIZ, ROUTE_QUIZ, {**QUIZ, "statement": "Outra questão sobre racismo"}
    )
    agent = agent_with(tmp_path, llm, capture_rag([]))
    agent.handle("me faz uma questão sobre racismo")
    agent.handle("B")
    agent.handle("faz outra")
    quiz_prompt = llm.prompts[3]
    assert "<questoes_ja_feitas>\n- Sobre o racismo, segundo a Constituição" in quiz_prompt


# --- casos difíceis (auditoria 2026-12-04) ------------------------------------------------


@pytest.mark.parametrize(
    "wrap",
    [
        "```JSON\n{}\n```",
        "Aqui está a questão:\n{}",
        "```json\n{}\n```\nEspero ter ajudado!",
        "{}\n\nObs.: baseado no Art. 5º.",
    ],
)
def test_parse_json_tolerates_text_around_the_object(wrap):
    from src.agents.json_call import parse_json

    # antes: cada formato destes gastava uma retentativa e podia virar 502
    assert parse_json(wrap.replace("{}", '{"a": {"b": "}"}}')) == {"a": {"b": "}"}}


def test_parse_json_without_object_still_fails():
    import json

    from src.agents.json_call import parse_json

    with pytest.raises(json.JSONDecodeError):
        parse_json("não consegui gerar a questão")
