"""Registro no SQLite: o que já foi indexado, com qual conteúdo e com qual modelo.

É a "memória" da indexação. Sem ele, teríamos que gerar todos os embeddings de novo
a cada execução para saber o que mudou.
"""

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime

SCHEMA = """
CREATE TABLE IF NOT EXISTS chunks (
    chunk_id     TEXT PRIMARY KEY,
    source       TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    version_date TEXT NOT NULL,
    embed_model  TEXT NOT NULL DEFAULT '',
    indexed_at   TEXT NOT NULL
)
"""


@dataclass(frozen=True)
class IndexedState:
    """Tudo que, se mudar, exige gerar o embedding de novo."""

    content_hash: str
    version_date: str
    embed_model: str


class Registry:
    def __init__(self, path: str = "index_registry.db") -> None:
        self._conn = sqlite3.connect(path)
        self._conn.execute(SCHEMA)
        self._migrate()
        self._conn.commit()

    def _migrate(self) -> None:
        # Registros criados antes desta versão não tinham a coluna embed_model.
        # Adicionamos com valor vazio: como '' é diferente do modelo atual, todos os
        # chunks antigos são reindexados uma vez. Comportamento seguro.
        columns = {row[1] for row in self._conn.execute("PRAGMA table_info(chunks)")}
        if "embed_model" not in columns:
            self._conn.execute("ALTER TABLE chunks ADD COLUMN embed_model TEXT NOT NULL DEFAULT ''")

    def indexed_for(self, source: str) -> dict[str, IndexedState]:
        """{chunk_id: estado} de tudo que já foi indexado deste arquivo."""
        rows = self._conn.execute(
            "SELECT chunk_id, content_hash, version_date, embed_model FROM chunks WHERE source = ?",
            (source,),
        )
        return {chunk_id: IndexedState(h, v, m) for chunk_id, h, v, m in rows}

    def sources(self) -> set[str]:
        return {row[0] for row in self._conn.execute("SELECT DISTINCT source FROM chunks")}

    def save(self, source: str, items: list[tuple[str, IndexedState]]) -> None:
        """items = [(chunk_id, estado)]. Insere ou substitui."""
        now = datetime.now(UTC).isoformat(timespec="seconds")
        # "with" = transação: ou grava todas as linhas, ou nenhuma
        with self._conn:
            self._conn.executemany(
                "INSERT OR REPLACE INTO chunks "
                "(chunk_id, source, content_hash, version_date, embed_model, indexed_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                [
                    (cid, source, s.content_hash, s.version_date, s.embed_model, now)
                    for cid, s in items
                ],
            )

    def delete(self, chunk_ids: list[str]) -> None:
        with self._conn:
            self._conn.executemany(
                "DELETE FROM chunks WHERE chunk_id = ?", [(i,) for i in chunk_ids]
            )

    def count(self) -> int:
        return self._conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]

    def close(self) -> None:
        self._conn.close()
