"""Banco vetorial: guarda (id, vetor, texto, metadados) e busca por similaridade.

Usa sqlite-vec, uma extensão do SQLite: o banco é um arquivo local, sem servidor.
Trocamos o Chroma por ele porque o chromadb tinha vulnerabilidades sem correção
(ver docs/decisions/0003-chromadb-server-vulns.md). A interface pública desta
classe não mudou, então o resto do projeto nem percebeu a troca.
"""

import json
import sqlite3
from dataclasses import dataclass

import sqlite_vec

from src.ingest.chunkers import Chunk

TABLE = "study_material"


@dataclass
class SearchResult:
    text: str
    metadata: dict
    distance: float  # distância de cosseno: 0 = idêntico, quanto maior, menos parecido


class VectorStore:
    def __init__(self, path: str = "vectors.db") -> None:
        self._conn = sqlite3.connect(path)
        # extensões ficam desligadas por padrão no Python; ligamos só para carregar a nossa
        self._conn.enable_load_extension(True)
        sqlite_vec.load(self._conn)
        self._conn.enable_load_extension(False)

    @classmethod
    def persistent(cls, path: str = "vectors.db") -> "VectorStore":
        return cls(path)

    def _table_exists(self) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (TABLE,)
        ).fetchone()
        return row is not None

    def _create_table(self, dimensions: int) -> None:
        # vec0 = tabela vetorial do sqlite-vec. O tamanho do vetor é fixo na criação,
        # por isso a tabela nasce no primeiro upsert, quando já sabemos a dimensão.
        # Colunas com "+" são só guardadas (texto e metadados em JSON), não indexadas.
        dimensions = int(dimensions)  # só aceita número: nada de texto entrando no SQL
        self._conn.execute(
            "CREATE VIRTUAL TABLE study_material USING vec0("
            "chunk_id TEXT PRIMARY KEY, "
            "embedding FLOAT[" + str(dimensions) + "] distance_metric=cosine, "
            "+document TEXT, +metadata TEXT)"
        )

    def upsert(self, chunks: list[Chunk], embeddings: list[list[float]]) -> None:
        if not chunks:
            return
        if not self._table_exists():
            self._create_table(len(embeddings[0]))
        # vec0 não tem "INSERT OR REPLACE": apagamos e inserimos na mesma transação.
        # Rodar duas vezes não duplica nada (idempotente).
        with self._conn:
            self._conn.executemany(
                "DELETE FROM study_material WHERE chunk_id = ?",
                [(c.id,) for c in chunks],
            )
            self._conn.executemany(
                "INSERT INTO study_material(chunk_id, embedding, document, metadata) "
                "VALUES (?, ?, ?, ?)",
                [
                    (c.id, sqlite_vec.serialize_float32(e), c.text, json.dumps(c.metadata))
                    for c, e in zip(chunks, embeddings, strict=True)
                ],
            )

    def search(self, query_embedding: list[float], k: int = 3) -> list[SearchResult]:
        if not self._table_exists():
            return []
        rows = self._conn.execute(
            "SELECT document, metadata, distance FROM study_material "
            "WHERE embedding MATCH ? AND k = ? ORDER BY distance",
            (sqlite_vec.serialize_float32(query_embedding), k),
        ).fetchall()
        return [SearchResult(doc, json.loads(meta), dist) for doc, meta, dist in rows]

    def delete(self, ids: list[str]) -> None:
        if ids and self._table_exists():
            with self._conn:
                self._conn.executemany(
                    "DELETE FROM study_material WHERE chunk_id = ?",
                    [(i,) for i in ids],
                )

    def count(self) -> int:
        if not self._table_exists():
            return 0
        return self._conn.execute("SELECT COUNT(*) FROM study_material").fetchone()[0]

    def close(self) -> None:
        self._conn.close()
