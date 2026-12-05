"""Banco vetorial: guarda (id, vetor, texto, metadados) e busca por similaridade.

Usa sqlite-vec, uma extensão do SQLite: o banco é um arquivo local, sem servidor.
Trocamos o Chroma por ele porque o chromadb tinha vulnerabilidades sem correção
(ver document/decisions/0003-chromadb-server-vulns.md). A interface pública desta
classe não mudou, então o resto do projeto nem percebeu a troca.
"""

import json
import re
import sqlite3
from dataclasses import dataclass

import sqlite_vec

from src.ingest.chunkers import Chunk

# v2: ganhou a coluna "subject" para filtrar por matéria dentro da busca (etapa 3).
# Tabela nova em vez de alterar a antiga: a sincronização percebe que os vetores sumiram
# e reindexa sozinha (ver existing_ids e incremental.sync_source).
TABLE = "study_material_v2"


@dataclass
class CatalogEntry:
    """Um documento do índice, resumido: base das perguntas sobre o acervo."""

    source: str
    subject: str
    doc_type: str
    chunks: int
    references: list[str]  # distintas, na ordem em que aparecem no documento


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
        # "subject" (sem +) é coluna de metadado: dá para filtrar DENTRO da busca KNN.
        # Colunas com "+" são só guardadas (texto e metadados em JSON), não filtráveis.
        dimensions = int(dimensions)  # só aceita número: nada de texto entrando no SQL
        self._conn.execute(
            "CREATE VIRTUAL TABLE study_material_v2 USING vec0("
            "chunk_id TEXT PRIMARY KEY, "
            "embedding FLOAT[" + str(dimensions) + "] distance_metric=cosine, "
            "subject TEXT, "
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
                "DELETE FROM study_material_v2 WHERE chunk_id = ?",
                [(c.id,) for c in chunks],
            )
            self._conn.executemany(
                "INSERT INTO study_material_v2"
                "(chunk_id, embedding, subject, document, metadata) VALUES (?, ?, ?, ?, ?)",
                [
                    (
                        c.id,
                        sqlite_vec.serialize_float32(e),
                        c.metadata["subject"],
                        c.text,
                        json.dumps(c.metadata),
                    )
                    for c, e in zip(chunks, embeddings, strict=True)
                ],
            )

    def search(
        self, query_embedding: list[float], k: int = 3, subject: str | None = None
    ) -> list[SearchResult]:
        """Os k trechos mais próximos. Com `subject`, só daquela matéria."""
        if not self._table_exists():
            return []
        query = sqlite_vec.serialize_float32(query_embedding)
        if subject is None:
            rows = self._conn.execute(
                "SELECT document, metadata, distance FROM study_material_v2 "
                "WHERE embedding MATCH ? AND k = ? ORDER BY distance",
                (query, k),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT document, metadata, distance FROM study_material_v2 "
                "WHERE embedding MATCH ? AND k = ? AND subject = ? ORDER BY distance",
                (query, k, subject),
            ).fetchall()
        return [SearchResult(doc, json.loads(meta), dist) for doc, meta, dist in rows]

    def catalog(self, subject: str | None = None) -> list[CatalogEntry]:
        """Inventário do índice com SQL nos metadados (sem embedding, sem LLM).

        Responde "quantos artigos/documentos/páginas tem?", que a busca por semelhança não
        resolve: ela só traz os 3 trechos mais parecidos, nunca o todo.
        """
        if not self._table_exists():
            return []
        # subject: NULL = todas as matérias. Artigo dividido em partes tem várias linhas com a
        # mesma referência; o GROUP BY conta uma vez. A tabela vec0 com chave de texto não
        # expõe rowid, então a ordem vem de um sort "natural" (Art. 2º antes de Art. 10).
        rows = self._conn.execute(
            """
            SELECT json_extract(metadata, '$.source') AS source,
                   subject,
                   json_extract(metadata, '$.doc_type') AS doc_type,
                   json_extract(metadata, '$.reference') AS reference,
                   COUNT(*) AS chunks
            FROM study_material_v2
            WHERE (? IS NULL OR subject = ?)
            GROUP BY source, reference
            ORDER BY source
            """,
            (subject, subject),
        ).fetchall()
        entries: dict[str, CatalogEntry] = {}
        for source, subj, doc_type, reference, chunks in rows:
            entry = entries.setdefault(source, CatalogEntry(source, subj, doc_type, 0, []))
            entry.chunks += chunks
            entry.references.append(reference)
        for entry in entries.values():
            entry.references.sort(key=_natural)
        return list(entries.values())

    def existing_ids(self, ids: list[str]) -> set[str]:
        """Quais destes ids estão de fato no banco (para conferir com o registro)."""
        if not ids or not self._table_exists():
            return set()
        found = set()
        for chunk_id in ids:
            row = self._conn.execute(
                "SELECT 1 FROM study_material_v2 WHERE chunk_id = ?", (chunk_id,)
            ).fetchone()
            if row:
                found.add(chunk_id)
        return found

    def delete(self, ids: list[str]) -> None:
        if ids and self._table_exists():
            with self._conn:
                self._conn.executemany(
                    "DELETE FROM study_material_v2 WHERE chunk_id = ?",
                    [(i,) for i in ids],
                )

    def count(self) -> int:
        if not self._table_exists():
            return 0
        return self._conn.execute("SELECT COUNT(*) FROM study_material_v2").fetchone()[0]

    def count_source_prefix(self, prefix: str) -> int:
        """Quantos trechos vêm de arquivos cujo caminho começa com `prefix`."""
        if not self._table_exists():
            return 0
        return self._conn.execute(
            "SELECT COUNT(*) FROM study_material_v2 "
            "WHERE json_extract(metadata, '$.source') LIKE ? || '%'",
            (prefix,),
        ).fetchone()[0]

    def close(self) -> None:
        self._conn.close()


def _natural(text: str) -> list:
    # "Art. 10" depois de "Art. 2º": números comparados como números, não como texto
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", text)]
