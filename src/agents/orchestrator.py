"""Orquestrador: roteador → agente certo → memória.

mensagem ─► roteador ─┬─► explicador (TutorSession.ask: RAG + memória da etapa 5)
                      ├─► gerador de questões ─► guarda a questão como "pendente"
                      └─► corretor ─┬─ "B" com questão pendente → compara com o gabarito
                                    └─ afirmação livre → RAG + veredito do LLM
                                    └─► registra acerto/erro na memória (sem /errei)
"""

from collections.abc import Callable
from dataclasses import dataclass, field

from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.retrievers import BaseRetriever

from src.agents.grader import GradeResult, Verdict, grade_choice, grade_open
from src.agents.json_call import AgentError
from src.agents.quiz import QuizQuestion, generate_quiz
from src.agents.router import Intent, quiz_choice, route
from src.memory.session import TutorSession

NO_PENDING_QUIZ = (
    "Não há questão pendente para essa letra. Peça uma, por exemplo: "
    '"me faz uma questão sobre crase".'
)

VERDICT_LABEL = {
    Verdict.CORRECT: "✅ Correto.",
    Verdict.PARTIAL: "🟡 Parcialmente correto.",
    Verdict.WRONG: "❌ Incorreto.",
    Verdict.NO_BASIS: "🤷 Não dá para corrigir com o material.",
}


@dataclass
class AgentReply:
    agent: str  # "explicador", "gerador de questões" ou "corretor"
    text: str
    citations: list[str] = field(default_factory=list)
    route_via: str = "llm"


class TutorAgent:
    def __init__(
        self,
        session: TutorSession,
        retriever: BaseRetriever,
        generate_json: Callable[[str], str],
    ) -> None:
        self.session = session
        self.retriever = retriever
        self.generate_json = generate_json
        self.pending_quiz: QuizQuestion | None = None
        self.last_topic: str | None = None  # para "faz outra" saber outra do quê
        self.asked_quizzes: list[str] = []  # enunciados já feitos: "outra" tem que ser outra

    def handle(self, message: str) -> AgentReply:
        if self.pending_quiz is None and quiz_choice(message):
            # "B" sem questão pendente: avisar é melhor do que explicar "alternativa B"
            return AgentReply("tutor", NO_PENDING_QUIZ, route_via="atalho")
        decision = route(
            message,
            self.generate_json,
            pending_quiz=self.pending_quiz.statement if self.pending_quiz else None,
            last_topic=self.last_topic,
        )
        if decision.intent == Intent.QUIZ:
            reply = self._quiz(message, decision.topic)
        elif decision.intent == Intent.GRADE:
            reply = self._grade(message, decision.choice, decision.student_answer)
        else:
            reply = self._explain(message, about_quiz=decision.about_quiz)
            self.last_topic = decision.topic
        reply.route_via = decision.via
        return reply

    def _explain(self, message: str, about_quiz: bool = False) -> AgentReply:
        question = message
        if about_quiz and self.pending_quiz:
            # "por que a B tá errada?" só faz sentido junto com a questão: ela vai na pergunta,
            # e a busca encontra o trecho certo (o gabarito NÃO vai: a questão ainda está aberta)
            question = f"{message}\n\nQuestão em discussão:\n{self.pending_quiz.render()}"
        result = self.session.ask(question)  # já salva histórico e registra o que foi estudado
        return AgentReply("explicador", result.answer, [c["reference"] for c in result.citations])

    def _quiz(self, message: str, topic: str) -> AgentReply:
        try:
            q = generate_quiz(topic, self.retriever, self.generate_json, avoid=self.asked_quizzes)
        except AgentError as e:
            return self._remember(message, AgentReply("gerador de questões", f"Não consegui: {e}."))
        self.pending_quiz = q
        self.last_topic = topic
        self.asked_quizzes = (self.asked_quizzes + [q.statement])[-5:]  # as 5 últimas bastam
        store, user = self.session.store, self.session.user_id
        store.log_study(user, q.subject, q.base_reference, "asked")
        text = q.render() + "\n\nResponda com a letra."
        return self._remember(message, AgentReply("gerador de questões", text, [q.reference]))

    def _grade(self, message: str, choice: str | None, answer: str | None) -> AgentReply:
        if choice and self.pending_quiz:
            g = grade_choice(self.pending_quiz, choice)
            self.pending_quiz = None
        else:
            try:
                g = grade_open(answer or message, self.retriever, self.generate_json)
            except AgentError as e:
                return self._remember(message, AgentReply("corretor", f"Não consegui: {e}."))
        self._record(g)
        text = f"{VERDICT_LABEL[g.verdict]} {g.explanation}"
        cites = [g.reference] if g.reference else []
        return self._remember(message, AgentReply("corretor", text, cites))

    def _record(self, g: GradeResult) -> None:
        # o que a etapa 5 fazia com /errei e /acertei, agora automático
        if g.outcome and g.base_reference:
            self.session.store.log_study(
                self.session.user_id, g.subject, g.base_reference, g.outcome
            )

    def _remember(self, message: str, reply: AgentReply) -> AgentReply:
        self.session.history.add_messages([HumanMessage(message), AIMessage(reply.text)])
        return reply
