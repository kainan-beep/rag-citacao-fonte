"""Transforma a memória em personalização: saudação da sessão e contexto para o prompt.

Tudo aqui é determinístico (sem LLM): barato, testável e sem gastar cota. Resumir um
histórico longo com um LLM seria o próximo passo quando a conversa crescer muito.
"""

from langchain_core.messages import BaseMessage, HumanMessage

from src.memory.store import StudentProfile


def mistake_label(reference: str, subject: str) -> str:
    """'Art. 5º' se explica sozinho; 'parágrafo 4' não, então ganha a matéria:
    'parágrafo 4 de informatica'."""
    if reference.startswith("Art.") or not subject or subject == "desconhecida":
        return reference
    return f"{reference} de {subject.replace('-', ' ')}"


def greeting(profile: StudentProfile) -> str | None:
    """Abre a sessão lembrando o que ficou pendente. None para aluno novo."""
    if profile.open_mistakes:
        refs = ", ".join(
            mistake_label(r, profile.subjects.get(r, "")) for r in profile.open_mistakes[:3]
        )
        return f"Da última vez você errou: {refs}. Quer revisar antes de seguir?"
    if profile.studied:
        ref, _ = profile.studied[0]
        return f"Bem-vindo de volta! O que você mais estudou até agora foi {ref}."
    return None


def student_context(profile: StudentProfile, history: list[BaseMessage]) -> str:
    """Bloco <aluno> do prompt: quem está perguntando e o que já aconteceu.

    Não é fonte de informação: o prompt manda adaptar a explicação, nunca citar daqui.
    """
    lines = []
    if profile.open_mistakes:
        lines.append(
            "Pontos que o aluno errou e ainda não revisou: " + ", ".join(profile.open_mistakes)
        )
    if profile.studied:
        lines.append("Mais estudados: " + ", ".join(f"{ref} ({n}x)" for ref, n in profile.studied))
    if history:
        lines.append("Conversa recente:")
        for m in history:
            who = "Aluno" if isinstance(m, HumanMessage) else "Tutor"
            text = str(m.content).replace("\n", " ")
            lines.append(f"- {who}: {text[:200]}")  # corta para não inflar o prompt
    return "\n".join(lines) if lines else "(aluno novo, sem histórico)"
