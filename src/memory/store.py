"""Memória do RAG por aluno, num arquivo SQLite (memory.db).

Guarda duas coisas diferentes:
- messages: a conversa (pergunta e resposta), para o RAG ter contexto do que foi dito;
- study_log: o que o aluno estudou e como foi (perguntou, errou, acertou), por referência.

Com isso, numa sessão nova, o RAG consegue dizer "você errou o Art. 5º ontem, quer revisar?".
Usuários de teste e demonstração são fictícios: nada de dado pessoal real no LLM.

Criptografia em repouso (opcional, RAG_MEMORY_KEY no .env):
- a conversa é cifrada com Fernet (AES-128-CBC + HMAC-SHA256, da biblioteca cryptography);
- o user_id vira pseudônimo: HMAC-SHA256 com uma chave derivada da mesma chave. A busca por
  aluno continua funcionando (mesmo id → mesmo pseudônimo), mas o arquivo não mostra quem é
  (LGPD, art. 13, § 4º: pseudonimização);
- PRAGMA user_version marca o banco: 0 = texto puro, 1 = cifrado. Banco antigo em texto puro
  é migrado na 1ª abertura com a chave, e as páginas antigas são sobrescritas (VACUUM).
Matéria e referência (Art. 5º) ficam em claro: são do material, não da pessoa.
"""

import hashlib
import hmac
import os
import sqlite3
from dataclasses import dataclass, field
from datetime import UTC, datetime

from cryptography.fernet import Fernet, InvalidToken

PLAIN, ENCRYPTED = 0, 1  # valores de PRAGMA user_version
KEY_CHECK = "rag-memory-key-check"  # valor conhecido, guardado cifrado, para conferir a chave


class MemoryKeyError(RuntimeError):
    """Chave da memória ausente, inválida ou diferente da usada para cifrar."""


SCHEMA = """
CREATE TABLE IF NOT EXISTS messages (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    TEXT NOT NULL,
    role       TEXT NOT NULL CHECK (role IN ('human', 'ai')),
    content    TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS meta (
    name  TEXT PRIMARY KEY,
    value TEXT NOT NULL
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
    def __init__(self, path: str = "memory.db", key: str | None = None) -> None:
        key = os.environ.get("RAG_MEMORY_KEY", "") if key is None else key
        self._fernet = _fernet(key) if key else None
        # pseudônimo: HMAC com chave DERIVADA (não a mesma da cifra; cada chave, um papel)
        self._id_key = hashlib.sha256(b"user-id:" + key.encode()).digest() if key else None
        self._conn = sqlite3.connect(path)
        self._conn.executescript(SCHEMA)
        self._conn.execute("PRAGMA secure_delete = ON")  # o que é apagado vira zeros no disco
        version = self._conn.execute("PRAGMA user_version").fetchone()[0]
        if version == ENCRYPTED and not self._fernet:
            self._conn.close()
            raise MemoryKeyError(
                "memory.db está criptografado: configure RAG_MEMORY_KEY no .env com a chave usada"
            )
        if version == PLAIN and self._fernet:
            self._encrypt_existing_rows()
        if self._fernet:  # depois da migração, nossa ou de outro processo: a chave confere?
            self._check_key()

    # --- criptografia --------------------------------------------------------------------

    def _uid(self, user_id: str) -> str:
        if not self._id_key:
            return user_id
        return hmac.new(self._id_key, user_id.encode(), hashlib.sha256).hexdigest()

    def _seal(self, text: str) -> str:
        return self._fernet.encrypt(text.encode()).decode() if self._fernet else text

    def _open(self, text: str) -> str:
        if not self._fernet:
            return text
        try:
            return self._fernet.decrypt(text.encode()).decode()
        except InvalidToken:
            raise MemoryKeyError(
                "não consegui decifrar a memória: a chave em RAG_MEMORY_KEY não é a que cifrou"
            ) from None

    def _check_key(self) -> None:
        """Chave errada muda o pseudônimo, e a busca voltaria vazia sem erro nenhum ("o aluno
        não tem histórico"). Por isso o banco guarda um valor conhecido, cifrado: se não
        decifra, a chave é outra, e o erro aparece na abertura."""
        row = self._conn.execute("SELECT value FROM meta WHERE name = 'key_check'").fetchone()
        try:
            ok = row is not None and self._open(row[0]) == KEY_CHECK
        except MemoryKeyError:
            ok = False
        if not ok:
            self._conn.close()
            raise MemoryKeyError("a chave em RAG_MEMORY_KEY não é a que cifrou o memory.db")

    def _encrypt_existing_rows(self) -> None:
        """Texto puro → cifrado, numa transação só; depois VACUUM reescreve o arquivo inteiro,
        para o texto antigo não sobrar em página livre.

        BEGIN IMMEDIATE trava a escrita, e a versão é conferida de novo lá dentro: se outro
        processo (API e chat ao mesmo tempo) migrou antes, não cifra pela 2ª vez."""
        with self._conn:
            self._conn.execute("BEGIN IMMEDIATE")
            version = self._conn.execute("PRAGMA user_version").fetchone()[0]
            if version == ENCRYPTED:
                return  # o "with" fecha a transação vazia
            rows = self._conn.execute("SELECT id, user_id, content FROM messages").fetchall()
            self._conn.executemany(
                "UPDATE messages SET user_id = ?, content = ? WHERE id = ?",
                [(self._uid(u), self._seal(c), i) for i, u, c in rows],
            )
            logs = self._conn.execute("SELECT id, user_id FROM study_log").fetchall()
            self._conn.executemany(
                "UPDATE study_log SET user_id = ? WHERE id = ?",
                [(self._uid(u), i) for i, u in logs],
            )
            self._conn.execute(
                "INSERT OR REPLACE INTO meta (name, value) VALUES ('key_check', ?)",
                (self._seal(KEY_CHECK),),
            )
            self._conn.execute(f"PRAGMA user_version = {ENCRYPTED}")
        self._conn.execute("VACUUM")

    # --- conversa ---------------------------------------------------------------------------

    def add_message(self, user_id: str, role: str, content: str) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT INTO messages (user_id, role, content, created_at) VALUES (?, ?, ?, ?)",
                (self._uid(user_id), role, self._seal(content), now()),
            )

    def recent_messages(self, user_id: str, limit: int = 6) -> list[tuple[str, str]]:
        """As últimas `limit` mensagens, da mais antiga para a mais nova: [(role, content)]."""
        rows = self._conn.execute(
            "SELECT role, content FROM messages WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (self._uid(user_id), limit),
        ).fetchall()
        return [(role, self._open(content)) for role, content in reversed(rows)]

    def clear_messages(self, user_id: str) -> None:
        with self._conn:
            self._conn.execute("DELETE FROM messages WHERE user_id = ?", (self._uid(user_id),))

    # --- o que estudou e como foi -----------------------------------------------------------

    def log_study(self, user_id: str, subject: str, reference: str, outcome: str) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT INTO study_log (user_id, subject, reference, outcome, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (self._uid(user_id), subject, reference, outcome, now()),
            )

    def profile(self, user_id: str, top: int = 5) -> StudentProfile:
        studied = self._conn.execute(
            "SELECT reference, COUNT(*) AS n FROM study_log WHERE user_id = ? "
            "GROUP BY reference ORDER BY n DESC, reference LIMIT ?",
            (self._uid(user_id), top),
        ).fetchall()
        # "erro em aberto": o último resultado (erro ou acerto) daquela referência foi erro.
        # Se o aluno errou e depois acertou, o erro sai da lista: ele já revisou.
        last_results = self._conn.execute(
            "SELECT reference, outcome, subject FROM study_log WHERE user_id = ? "
            "AND outcome IN ('mistake', 'correct') ORDER BY id",
            (self._uid(user_id),),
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
        # secure_delete (ligado no __init__): o SQLite sobrescreve com zeros o que apaga. Sem
        # isso, o DELETE só marca a página como livre e o texto continua legível no arquivo
        uid = self._uid(user_id)
        with self._conn:
            deleted = self._conn.execute("DELETE FROM messages WHERE user_id = ?", (uid,))
            logged = self._conn.execute("DELETE FROM study_log WHERE user_id = ?", (uid,))
        return deleted.rowcount + logged.rowcount

    def close(self) -> None:
        self._conn.close()


def _fernet(key: str) -> Fernet:
    try:
        return Fernet(key.encode())
    except ValueError:
        raise MemoryKeyError(
            "RAG_MEMORY_KEY inválida: gere com python -c "
            '"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"'
        ) from None
