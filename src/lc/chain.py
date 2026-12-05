"""A resposta com LangChain: retriever → prompt → LLM → texto, mais a lista de citações.

O pedaço "prompt | llm | parser" é LCEL (LangChain Expression Language): o operador |
liga etapas como um cano, a saída de uma vira a entrada da próxima.
"""

import os
from collections.abc import Callable
from dataclasses import dataclass

from dotenv import load_dotenv
from langchain_core.documents import Document
from langchain_core.language_models import BaseChatModel
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.retrievers import BaseRetriever
from langchain_core.runnables import Runnable

from src.ingest.chunkers import display_reference
from src.paths import PROMPTS_DIR

NOT_FOUND = "Não sei com base no material."
PROMPT_PATH = PROMPTS_DIR / "answer.md"


@dataclass
class RagAnswer:
    answer: str
    citations: list[dict]  # [{subject, reference, source}], sem repetição
    context: str = ""  # os trechos que o LLM recebeu (o juiz da etapa 4 precisa vê-los)


def format_docs(docs: list[Document]) -> str:
    return "\n\n".join(
        f'<trecho referencia="{display_reference(d.metadata)}" '
        f'arquivo="{d.metadata["source"]}">\n'
        f"{d.page_content}\n</trecho>"
        for d in docs
    )


def citations_of(docs: list[Document]) -> list[dict]:
    """Uma citação por trecho distinto: (matéria, referência, arquivo, parte). A parte entra na
    chave porque artigo longo é dividido (Art. 5º, incisos I a XI / XII a XXIII...): juntar
    pela referência mostraria o texto da 1ª parte mesmo quando a resposta usou outra."""
    seen, result = set(), []
    for d in docs:
        meta = d.metadata
        key = (meta["subject"], meta["reference"], meta["source"], meta.get("part"))
        if key not in seen:
            seen.add(key)
            citation = dict(zip(("subject", "reference", "source"), key[:3], strict=True))
            citation |= {"label": display_reference(d.metadata), "excerpt": d.page_content}
            result.append(citation)
    return result


def build_answer_chain(llm: BaseChatModel | Runnable) -> Runnable:
    prompt = ChatPromptTemplate.from_template(PROMPT_PATH.read_text(encoding="utf-8"))
    return prompt | llm | StrOutputParser()


def ask(
    question: str,
    retriever: BaseRetriever,
    llm: BaseChatModel | Runnable,
    student: str = "(sem histórico)",
) -> RagAnswer:
    """`student` é o bloco <aluno> do prompt (memória da etapa 5); vazio no eval."""
    docs = retriever.invoke(question)
    if not docs:
        # nenhum trecho relevante: não chama o LLM (economia + não inventa resposta)
        return RagAnswer(NOT_FOUND, [])
    context = format_docs(docs)
    answer = build_answer_chain(llm).invoke(
        {"context": context, "question": question, "student": student}
    )
    return RagAnswer(answer, citations_of(docs), context)


def provider() -> str:
    """RAG_PROVIDER do .env; aceita o nome antigo (TUTOR_PROVIDER) para não quebrar .env antigos."""
    return os.environ.get("RAG_PROVIDER") or os.environ.get("TUTOR_PROVIDER") or "gemini"


def groq_default_model() -> str:
    # GROQ_TUTOR_MODEL é o nome antigo de GROQ_RAG_MODEL
    return os.environ.get("GROQ_TUTOR_MODEL", "qwen/qwen3.8-27b")


# provedores que falam o formato /chat/completions da OpenAI (src/openai_compat.py)
OPENAI_FORMAT = ("groq", "openai", "azure")


def _openai_format_client():
    name = provider()
    if name == "groq":
        from src.groq_client import GroqClient

        groq = GroqClient.from_env("GROQ_RAG_MODEL", groq_default_model())
        if groq is None:
            raise RuntimeError("RAG_PROVIDER=groq, mas GROQ_API_KEY não está no .env")
        return groq
    from src.openai_compat import client_from_env

    return client_from_env(name)


def rag_chat() -> tuple[BaseChatModel | Runnable, str]:
    """Escolhe o modelo do RAG pelo .env e devolve (modelo, nome para o relatório).

    RAG_PROVIDER=gemini (padrão): gemini-3.5-flash, o RAG descrito no README.
    RAG_PROVIDER=groq: modelo aberto na Groq (padrão qwen/qwen3.8-27b). Existe porque a cota
    grátis do Gemini (20 requisições/dia) não cobre o eval de 30 perguntas num dia só.
    RAG_PROVIDER=openai ou azure: OpenAI ou Azure OpenAI (modelo/deployment no .env).
    """
    load_dotenv()
    if provider() in OPENAI_FORMAT:
        client = _openai_format_client()
        return client.as_runnable(), client.name
    model = gemini_chat()
    return model, f"gemini:{model.model}"


def json_generator() -> tuple[Callable[[str], str], str]:
    """Função prompt → texto JSON, no mesmo provedor do RAG (usada pelos agentes da etapa 6).

    Groq e Gemini têm "modo JSON": o modelo é obrigado a devolver um JSON válido. Mesmo assim,
    quem chama valida o conteúdo com Pydantic, porque JSON válido não é JSON certo.
    """
    load_dotenv()
    if provider() in OPENAI_FORMAT:
        client = _openai_format_client()
        return client.generate_json, client.name
    from src.llm_client import GeminiClient

    gemini = GeminiClient()
    return gemini.generate_json, f"gemini:{gemini.chat_model}"


def gemini_chat() -> BaseChatModel:
    # import aqui dentro: os testes usam um LLM falso e não precisam deste pacote
    from langchain_google_genai import ChatGoogleGenerativeAI

    load_dotenv()
    return ChatGoogleGenerativeAI(
        model=os.environ.get("GEMINI_CHAT_MODEL", "gemini-3.5-flash"),
        api_key=os.environ["GEMINI_API_KEY"],
        temperature=0,
    )
