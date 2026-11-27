"""Indexação incremental: compara o que está no disco com o registro e só mexe no que mudou.

Para cada arquivo:
  id novo                  → gera embedding e insere   (inserted)
  id existe, hash mudou    → gera embedding e troca    (updated)
  id existe, hash igual    → não faz nada              (skipped)  ← economia de API
  id no registro, sumiu    → apaga do banco vetorial e do registro (removed)

Ordem de segurança: primeiro o banco vetorial, DEPOIS o registro. Se cair no meio, o registro
continua com o estado antigo e a próxima execução refaz o trabalho. Como o banco vetorial faz
upsert pelo id, refazer não duplica nada (idempotente).
"""

import logging
from dataclasses import dataclass
from pathlib import Path

from src.ingest.chunkers import Chunk
from src.ingest.hashing import content_hash
from src.ingest.loader import load_file, source_files
from src.ingest.registry import Registry
from src.llm_client import LLMClient
from src.retrieval.store import VectorStore

log = logging.getLogger(__name__)


@dataclass
class SyncReport:
    inserted: int = 0
    updated: int = 0
    skipped: int = 0
    removed: int = 0

    def __str__(self) -> str:
        return (
            f"{self.inserted} inseridos, {self.updated} atualizados, "
            f"{self.skipped} ignorados, {self.removed} removidos"
        )


def with_hash(chunk: Chunk) -> Chunk:
    # o hash também vai para os metadados do banco vetorial (requisito do projeto)
    return Chunk(chunk.text, {**chunk.metadata, "content_hash": content_hash(chunk.text)})


def sync_source(
    source: str, chunks: list[Chunk], llm: LLMClient, store: VectorStore, registry: Registry
) -> SyncReport:
    report = SyncReport()
    previous = registry.hashes_for(source)  # {chunk_id: hash} da última indexação
    current = {c.id: with_hash(c) for c in chunks}

    to_embed = []
    for chunk_id, chunk in current.items():
        old_hash = previous.get(chunk_id)
        if old_hash is None:
            report.inserted += 1
            to_embed.append(chunk)
        elif old_hash != chunk.metadata["content_hash"]:
            report.updated += 1
            to_embed.append(chunk)
        else:
            report.skipped += 1

    removed_ids = [i for i in previous if i not in current]
    report.removed = len(removed_ids)

    if to_embed:
        embeddings = llm.embed_documents([c.text for c in to_embed])
        store.upsert(to_embed, embeddings)  # 1º o banco vetorial...
        registry.save(  # ...2º o registro, só se o banco vetorial não deu erro
            [
                (c.id, source, c.metadata["content_hash"], c.metadata["version_date"])
                for c in to_embed
            ]
        )
    if removed_ids:
        store.delete(removed_ids)
        registry.delete(removed_ids)
    return report


def sync_directory(
    data_dir: Path, llm: LLMClient, store: VectorStore, registry: Registry
) -> SyncReport:
    total = SyncReport()
    seen = set()
    for path in source_files(data_dir):
        source = path.relative_to(data_dir).as_posix()
        seen.add(source)
        r = sync_source(source, load_file(path, data_dir), llm, store, registry)
        for field in ("inserted", "updated", "skipped", "removed"):
            setattr(total, field, getattr(total, field) + getattr(r, field))

    # arquivos que estavam no registro e foram apagados do disco
    for source in registry.sources() - seen:
        total.removed += sync_source(source, [], llm, store, registry).removed

    log.info("sync: %s", total)
    return total
