"""Memória do RAG por aluno, num arquivo SQLite (memory.db).

Guarda duas coisas diferentes:
- messages: a conversa (pergunta e resposta), para o RAG ter contexto do que foi dito;
- study_log: o que o aluno estudou e como foi (perguntou, errou, acertou), por referência.

Com isso, numa sessão nova, o RAG consegue dizer "você errou o Art. 5º ontem, quer revisar?".
Usuários de teste e demonstração são fictícios: nada de dado pessoal real no LLM.
"""

import sqlite3
from dataclasses import dataclass, field
from datetime import UTC, datetime

SCHEMA = """
CREATE TABLE IF NOT EXISTS messages (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    TEXT NOT NULL,
    role       TEXT NOT NULL CHECK (role IN ('human', 'ai')),
    content    TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS study_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    TEXT NOT NULL,
    subject    TEXT NOT NULL,
    reference  TEXT NOT NULL,
    outcome    TEXT NOT NULL CHECK (outcome IN ('asked', 'mistake', 'correct')),
    created_at TEXT NOT NULL
);
"""


@dataclass
class StudentProfile:
    user_id: str
    studied: list[tuple[str, int]] = field(default_factory=list)  # (referência, vezes)
    open_mistakes: list[str] = field(default_factory=list)  # errou e ainda não acertou depois
    subjects: dict[str, str] = field(default_factory=dict)  # referência → matéria

    def is_empty(self) -> bool:
        return not self.studied and not self.open_mistakes


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class MemoryStore:
    def __init__(self, path: str = "memory.db") -> None:
        self._conn = sqlite3.connect(path)
        self._conn.executescript(SCHEMA)

    # --- conversa ---------------------------------------------------------------------------

    def add_message(self, user_id: str, role: str, content: str) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT INTO messages (user_id, role, content, created_at) VALUES (?, ?, ?, ?)",
                (user_id, role, content, now()),
            )

    def recent_messages(self, user_id: str, limit: int = 6) -> list[tuple[str, str]]:
        """As últimas `limit` mensagens, da mais antiga para a mais nova: [(role, content)]."""
        rows = self._conn.execute(
            "SELECT role, content FROM messages WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
        return list(reversed(rows))

    def clear_messages(self, user_id: str) -> None:
        with self._conn:
            self._conn.execute("DELETE FROM messages WHERE user_id = ?", (user_id,))

    # --- o que estudou e como foi -----------------------------------------------------------

    def log_study(self, user_id: str, subject: str, reference: str, outcome: str) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT INTO study_log (user_id, subject, reference, outcome, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (user_id, subject, reference, outcome, now()),
            )

    def profile(self, user_id: str, top: int = 5) -> StudentProfile:
        studied = self._conn.execute(
            "SELECT reference, COUNT(*) AS n FROM study_log WHERE user_id = ? "
            "GROUP BY reference ORDER BY n DESC, reference LIMIT ?",
            (user_id, top),
        ).fetchall()
        # "erro em aberto": o último resultado (erro ou acerto) daquela referência foi erro.
        # Se o aluno errou e depois acertou, o erro sai da lista: ele já revisou.
        last_results = self._conn.execute(
            "SELECT reference, outcome, subject FROM study_log WHERE user_id = ? "
            "AND outcome IN ('mistake', 'correct') ORDER BY id",
            (user_id,),
        ).fetchall()
        latest: dict[str, str] = {}
        subjects: dict[str, str] = {}
        for reference, outcome, subject in last_results:
            latest[reference] = outcome
            subjects[reference] = subject
        mistakes = [ref for ref, outcome in latest.items() if outcome == "mistake"]
        return StudentProfile(user_id, [tuple(r) for r in studied], mistakes, subjects)

    def forget(self, user_id: str) -> int:
        """Apaga tudo deste usuário (conversa e histórico de estudo). Devolve quantas linhas.

        LGPD, art. 18, VI: o titular pode pedir a eliminação dos seus dados.
        """
        # secure_delete: o SQLite sobrescreve com zeros o que apaga. Sem isso, o DELETE só
        # marca a página como livre e o texto continua legível dentro do arquivo
        self._conn.execute("PRAGMA secure_delete = ON")
        with self._conn:
            deleted = self._conn.execute("DELETE FROM messages WHERE user_id = ?", (user_id,))
            logged = self._conn.execute("DELETE FROM study_log WHERE user_id = ?", (user_id,))
        return deleted.rowcount + logged.rowcount

    def close(self) -> None:
        self._conn.close()
