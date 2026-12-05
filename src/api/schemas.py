"""Contratos da API: o que cada endpoint recebe e devolve.

Estes modelos Pydantic fazem três papéis ao mesmo tempo:
- validam a entrada (tamanho, campos obrigatórios) e o FastAPI devolve 422 com o motivo;
- garantem o formato da saída;
- viram a documentação automática em /docs (o "contrato de dados" da API).
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

MAX_QUESTION = 500  # uma pergunta objetiva não precisa de mais que isso
UserId = Field(
    default=None,
    max_length=64,
    pattern=r"^[a-zA-Z0-9_-]+$",
    description="Id do aluno para a memória (opcional). Use ids fictícios: nada de dado pessoal.",
    examples=["aluno-demo"],
)


class Citation(BaseModel):
    subject: str = Field(examples=["direito-constitucional"])
    reference: str = Field(examples=["Art. 5º"])
    source: str = Field(examples=["direito-constitucional/cf88-arts-1-6.txt"])
    label: str = Field(default="", examples=["Art. 5º, incisos XLII a LX"])
    excerpt: str = Field(
        default="",
        description="Trecho que o LLM recebeu (até 4.000 caracteres), para conferir a resposta.",
    )


# --- /ask --------------------------------------------------------------------------------


class AskRequest(BaseModel):
    # tira espaços antes de medir: "     " não passa mais no min_length (e não gasta LLM)
    model_config = ConfigDict(str_strip_whitespace=True)

    question: str = Field(min_length=3, max_length=MAX_QUESTION, examples=["O racismo prescreve?"])
    subject: str | None = Field(
        default=None,
        max_length=64,
        description="Filtra a busca por matéria (nome da pasta em assets/data/).",
        examples=["direito-constitucional"],
    )
    user_id: str | None = UserId


class AskResponse(BaseModel):
    answer: str
    citations: list[Citation]
    not_found: bool = Field(
        default=False, description="True quando o material não traz a resposta (nada inventado)."
    )
    agent: Literal["explicador", "catalogo"] = Field(
        default="explicador",
        description='"catalogo" = pergunta sobre o acervo ("quantos artigos?"), respondida com SQL',
    )
    understood_as: str | None = Field(
        default=None, description="A pergunta reescrita com o histórico, quando houver."
    )


# --- /quiz -------------------------------------------------------------------------------


class QuizRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    topic: str = Field(min_length=2, max_length=200, examples=["crase"])
    user_id: str | None = UserId


class QuizResponse(BaseModel):
    """Sem o gabarito: ele fica no servidor. Para corrigir, mande o quiz_id para /grade."""

    quiz_id: str
    statement: str
    options: dict[str, str]
    reference: str
    agent: Literal["gerador de questões"] = "gerador de questões"


# --- /grade ------------------------------------------------------------------------------


class GradeRequest(BaseModel):
    """Dois modos, exatamente um por vez:
    - quiz_id + choice: corrige a resposta de uma questão gerada em /quiz;
    - answer: corrige uma afirmação livre do aluno."""

    model_config = ConfigDict(str_strip_whitespace=True)

    quiz_id: str | None = Field(default=None, max_length=64)
    choice: Literal["A", "B", "C", "D", "E"] | None = None
    answer: str | None = Field(default=None, min_length=3, max_length=MAX_QUESTION)
    user_id: str | None = UserId

    @model_validator(mode="after")
    def exactly_one_mode(self) -> "GradeRequest":
        quiz_mode = self.quiz_id is not None or self.choice is not None
        if quiz_mode and self.answer is not None:
            raise ValueError("use quiz_id + choice OU answer, não os dois")
        if quiz_mode and (self.quiz_id is None or self.choice is None):
            raise ValueError("para corrigir uma questão, envie quiz_id e choice juntos")
        if not quiz_mode and self.answer is None:
            raise ValueError("envie quiz_id + choice, ou answer")
        return self


class GradeResponse(BaseModel):
    verdict: Literal["correto", "parcial", "errado", "sem_base"]
    explanation: str
    reference: str | None
    correct_choice: str | None = Field(
        default=None, description="Só no modo questão: a alternativa certa."
    )
    agent: Literal["corretor"] = "corretor"


# --- /health e erros ---------------------------------------------------------------------


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    indexed_chunks: int
    rag_model: str


class ErrorResponse(BaseModel):
    error: str = Field(description="Código curto e estável, para quem consome a API.")
    detail: str = Field(description="Explicação para pessoas.")


class ForgetResponse(BaseModel):
    user_id: str
    deleted: int = Field(description="Linhas apagadas (mensagens + histórico de estudo)")
