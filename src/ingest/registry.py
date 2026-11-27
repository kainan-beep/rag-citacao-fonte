"""Registro de hashes no SQLite: o que já foi indexado, e com qual conteúdo.

É a "memória" da indexação. Sem ele, teríamos que gerar todos os embeddings de novo
a cada execução para saber o que mudou.
"""

import sqlite3
from datetime import UTC, datetime

SCHEMA = """
CREATE TABLE IF NOT EXISTS chunks (
    chunk_id     TEXT PRIMARY KEY,
    source       TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    version_date TEXT NOT NULL,
    indexed_at   TEXT NOT NULL
)
"""


class Registry:
    def __init__(self, path: str = "index_registry.db") -> None:
        self._conn = sqlite3.connect(path)
        self._conn.execute(SCHEMA)
        self._conn.commit()

    def hashes_for(self, source: str) -> dict[str, str]:
        """{chunk_id: content_hash} de tudo que já foi indexado deste arquivo."""
        rows = self._conn.execute(
            "SELECT chunk_id, content_hash FROM chunks WHERE source = ?", (source,)
        )
        return dict(rows.fetchall())

    def sources(self) -> set[str]:
        return {row[0] for row in self._conn.execute("SELECT DISTINCT source FROM chunks")}

    def save(self, rows: list[tuple[str, str, str, str]]) -> None:
        """rows = [(chunk_id, source, content_hash, version_date)]. Insere ou substitui."""
        now = datetime.now(UTC).isoformat(timespec="seconds")
        # "with" = transação: ou grava todas as linhas, ou nenhuma
        with self._conn:
            self._conn.executemany(
                "INSERT OR REPLACE INTO chunks VALUES (?, ?, ?, ?, ?)",
                [(*row, now) for row in rows],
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
