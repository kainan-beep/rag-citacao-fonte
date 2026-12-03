"""Uma sessão de estudo: junta a memória, o perfil e a resposta do tutor.

Fluxo de cada pergunta:
  pergunta de continuação → reescrita com o histórico (se houver conversa) →
  perfil + conversa recente → bloco <aluno> → tutor responde (RAG) →
  salva pergunta e resposta no histórico → registra as referências citadas como "estudadas"

Erros e acertos entram por record_result(). Na etapa 6, o agente corretor vai chamar isso
sozinho; por enquanto o aluno informa no chat (/errei, /acertei).
"""

from collections.abc import Callable

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

from src.lc.chain import TutorAnswer
from src.memory.history import SQLiteChatHistory
from src.memory.personalize import greeting, student_context
from src.memory.store import MemoryStore

# (pergunta, bloco <aluno>) → resposta do tutor
AnswerFn = Callable[[str, str], TutorAnswer]
# (pergunta, histórico) → pergunta que se entende sozinha (ver rewrite.py)
RewriteFn = Callable[[str, list[BaseMessage]], str]


class TutorSession:
    def __init__(
        self,
        store: MemoryStore,
        user_id: str,
        answer_fn: AnswerFn,
        rewrite_fn: RewriteFn | None = None,
    ) -> None:
        self.store = store
        self.user_id = user_id
        self.answer_fn = answer_fn
        self.rewrite_fn = rewrite_fn
        self.history = SQLiteChatHistory(store, user_id)
        self.last_citations: list[dict] = []
        self.last_standalone: str = ""  # como a última pergunta foi entendida (transparência)

    def start(self) -> str | None:
        return greeting(self.store.profile(self.user_id))

    def ask(self, question: str) -> TutorAnswer:
        history = self.history.messages
        context = student_context(self.store.profile(self.user_id), history)
        # "e qual é a pena?" → "qual é a pena prevista para o racismo?": é isso que vai à busca
        standalone = self.rewrite_fn(question, history) if self.rewrite_fn else question
        self.last_standalone = standalone
        result = self.answer_fn(standalone, context)
        self.history.add_messages([HumanMessage(question), AIMessage(result.answer)])
        for c in result.citations:
            self.store.log_study(self.user_id, c["subject"], c["reference"], "asked")
        self.last_citations = result.citations
        return result

    def record_result(self, reference: str, correct: bool) -> str:
        """Registra erro/acerto. A matéria vem da última resposta que citou essa referência."""
        subject = next(
            (c["subject"] for c in self.last_citations if c["reference"] == reference),
            "desconhecida",
        )
        self.store.log_study(self.user_id, subject, reference, "correct" if correct else "mistake")
        return f"Anotado: {'acerto' if correct else 'erro'} em {reference}."
