"""Reescrita da pergunta com o histórico, antes da busca.

Problema: a busca usa só a pergunta atual. "E qual é a pena?" não tem nada de "racismo",
então a busca não acha o Art. 5º, XLII, mesmo que a conversa anterior fosse sobre isso.

Solução: quando há conversa, um LLM reescreve a pergunta para ela fazer sentido sozinha
("qual é a pena prevista para a prática do racismo?"), e é essa versão que vai para a busca.
É o mesmo padrão do create_history_aware_retriever do LangChain, montado com as peças do
núcleo (o pacote que tem essa função está em descontinuação).

Custo: 1 chamada de LLM a mais por pergunta, e só quando já existe conversa.
"""

import logging
from pathlib import Path

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage, HumanMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import Runnable

log = logging.getLogger(__name__)
PROMPT_PATH = Path(__file__).parent.parent.parent / "prompts" / "condense.md"


def format_history(history: list[BaseMessage]) -> str:
    return "\n".join(
        f"{'Aluno' if isinstance(m, HumanMessage) else 'Tutor'}: {str(m.content)[:300]}"
        for m in history
    )


def build_rewrite_chain(llm: BaseChatModel | Runnable) -> Runnable:
    prompt = ChatPromptTemplate.from_template(PROMPT_PATH.read_text(encoding="utf-8"))
    return prompt | llm | StrOutputParser()


def rewrite_question(
    question: str, history: list[BaseMessage], llm: BaseChatModel | Runnable
) -> str:
    """Devolve a pergunta independente. Sem histórico, não chama o LLM."""
    if not history:
        return question
    try:
        rewritten = build_rewrite_chain(llm).invoke(
            {"history": format_history(history), "question": question}
        )
    except Exception:
        # reescrever é uma melhoria, não um requisito: se falhar, busca com a pergunta original
        log.exception("falha ao reescrever a pergunta; usando a original")
        return question
    # o modelo às vezes devolve aspas ou uma explicação em outra linha: fica só a 1ª linha
    lines = rewritten.strip().splitlines()
    first = lines[0].strip().strip('"').strip() if lines else ""
    return first or question
